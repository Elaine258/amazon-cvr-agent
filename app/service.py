import json
import logging
import threading
import time
from functools import lru_cache
from uuid import uuid4

from . import engine, monitoring, simulation, vision as imaging
from .config import DEFAULTS, ROOT, update_settings
from .llm_debug import DebugCapture, DebugFiles
from .storage import Store, encode, now


class Conflict(ValueError):
    pass


class Workbench:
    def __init__(self, path, model, model_error=None, *, seed=None, initial_cycle=None, llm_debug=False, debug_dir=None,
                 vision=None):
        self.store = Store(path)
        self.model = model
        self.model_mode = model.mode if model is not None else "unconfigured"
        self.model_error = model_error
        self.vision = vision
        self.vision_compare_lock = threading.Lock()
        self.debug_files = (DebugFiles(debug_dir or ROOT / "data" / "debug", path, ROOT)
                            if llm_debug and (vision or isinstance(model, engine.CompatibleModel)) else None)
        with self.store.connect(write=True) as db:
            stored_seed = self.store.meta(db, "seed")
            if stored_seed is None:
                self.store.set_meta(db, "seed", 42 if seed is None else seed)
                self.store.set_meta(db, "cycle", 12 if initial_cycle is None else initial_cycle)
            elif seed is not None and seed != stored_seed:
                raise ValueError("此数据库已绑定其他模拟种子，请使用新的 --db 路径。")
            self.seed = self.store.meta(db, "seed")
            self._recover_interrupted(db)
            current = self.store.meta(db, "cycle")
            last_saved = db.execute("SELECT MAX(cycle) FROM monitoring_periods").fetchone()[0] or 0
            self._backfill_latest_anomalies(db, last_saved)
            settings = self._settings(db)
            for cycle in range(last_saved + 1, current + 1):
                source = "live" if stored_seed is None and cycle == current else "reconstructed"
                self.store.save_period(db, cycle, self._calculate_scan(db, cycle, settings), settings, source)
        self.catalog = simulation.catalog(self.seed)

    def _backfill_latest_anomalies(self, db, current):
        # Intermediate lifecycle databases already have the frozen policy and observations.
        pending = {row["asin"]: row["opened_cycle"] for row in db.execute(
            "SELECT asin,opened_cycle FROM anomaly_episodes WHERE recovered_cycle IS NULL AND last_anomaly_cycle IS NULL"
        )}
        if not pending:
            return
        for cycle in range(current, min(pending.values()) - 1, -1):
            rows = self._scan_at(db, cycle)["rows"]
            for row in rows:
                asin = row["asin"]
                if (asin in pending and row["status"] == "anomaly"
                        and row["episode"]["opened_cycle"] == pending[asin]):
                    db.execute(
                        "UPDATE anomaly_episodes SET last_anomaly_cycle=? WHERE asin=? AND opened_cycle=?",
                        (cycle, asin, pending.pop(asin)),
                    )
            if not pending:
                break

    def _recover_interrupted(self, db):
        interrupted = db.execute("SELECT * FROM diagnoses WHERE result IS NULL").fetchall()
        for row in interrupted:
            reserved = json.loads(row["reservation"])
            message = "上次服务退出时诊断仍在运行，已保留本次预算预留。"
            result = self._failure(reserved["anomaly"], message, reserved)
            result["model_mode"] = reserved["model_mode"]
            db.execute("UPDATE diagnoses SET result=? WHERE id=?", (encode(result), row["id"]))
        for row in db.execute("SELECT id FROM jobs WHERE status IN ('queued','running')").fetchall():
            self.store.event(db, row["id"], self._event("job_failed", "上次执行中断，任务已结束。"))
        db.execute("UPDATE jobs SET status='failed', ended_at=?, error=? WHERE status IN ('queued','running')",
                   (now(), "服务中断"))

    @lru_cache(maxsize=64)
    def _series(self, cycle):
        return simulation.series(self.seed, cycle)

    def _calculate_scan(self, db, cycle, settings):
        policy = {key: settings[key] for key in ("history_window", "min_history", "min_sessions")}
        history = [self._series(i) for i in range(max(1, cycle - policy["history_window"]), cycle)]
        report = monitoring.scan(
            self._series(cycle), history, policy, episodes=self.store.episodes_entering(db, cycle),
        )
        return {**report, "monitoring_settings": policy}

    def _scan_at(self, db, cycle):
        period = db.execute("SELECT * FROM monitoring_periods WHERE cycle=?", (cycle,)).fetchone()
        return {**self._calculate_scan(db, cycle, period), "lifecycle_source": period["source"]}

    def _settings(self, db):
        return DEFAULTS | self.store.meta(db, "settings", {})

    @staticmethod
    def _event(event_type, message, **extra):
        return {"type": event_type, "message": message, "at": now(), **extra}

    def _emit(self, job_id, event):
        with self.store.connect(write=True) as db:
            self.store.event(db, job_id, event)

    def _remaining(self, settings, spent):
        return {
            "max_tool_calls": min(settings["max_tool_calls"], max(0, settings["cycle_tool_limit"] - spent["tool_calls"])),
            "max_model_calls": min(settings["max_model_calls"], max(0, settings["cycle_model_limit"] - spent["model_calls"])),
            "max_cost_usd": min(settings["max_cost_usd"], max(0.0, settings["cycle_cost_limit"] - spent["cost_usd"])),
            "max_seconds": settings["max_seconds"],
            "max_output_tokens": settings["max_output_tokens"],
        }

    def _skip_reason(self, row, settings, spent):
        if row["sessions"] < settings["min_impact_sessions"] or row["contribution"] < settings["min_contribution"]:
            return "未达到自动诊断的业务影响门槛"
        if self.model is None:
            return "模型配置缺失"
        if spent["auto_count"] >= settings["auto_limit"]:
            return "本周期自动诊断名额已用完"
        remaining = self._remaining(settings, spent)
        if not remaining["max_model_calls"] or not remaining["max_tool_calls"]:
            return "本周期调用预算不足"
        if self.model_mode == "llm" and remaining["max_cost_usd"] <= 0:
            return "本周期模型成本预算不足"
        return None

    def cvr_trend_details(self):
        with self.store.connect() as db:
            db.execute("BEGIN")
            cycle = self.store.meta(db, "cycle")
            saved_periods = db.execute(
                """SELECT * FROM monitoring_periods
                   WHERE cycle BETWEEN ? AND ? ORDER BY cycle""", (max(1, cycle - 11), cycle),
            )
            periods = []
            for period in saved_periods:
                scan = self._calculate_scan(db, period["cycle"], period)
                summary = scan["summary"]
                periods.append({
                    "cycle": period["cycle"],
                    "date": period["date"],
                    "comparable_products": sum(row["cvr"] is not None for row in scan["rows"]),
                    "comparable_sessions": summary["comparable_sessions"],
                    "units": summary["units"],
                })
        return {"cycle": cycle, "periods": periods}

    def state(self):
        with self.store.connect() as db:
            db.execute("BEGIN")
            cycle = self.store.meta(db, "cycle")
            settings = self._settings(db)
            usage = self.store.usage(db, cycle)
            jobs = self.store.jobs(db)
            history = self.store.history(db)
            recovery = self.store.recoveries(db)
            running = {row["asin"] for row in db.execute("SELECT asin FROM diagnoses WHERE result IS NULL")}
            scan = self._scan_at(db, cycle)
            trend = [dict(row) for row in db.execute(
                """SELECT cycle,date,cvr,total_sessions AS sessions FROM monitoring_periods
                   WHERE cycle BETWEEN ? AND ? ORDER BY cycle""", (max(1, cycle - 17), cycle),
            )]
        active = next((job for job in jobs if job["status"] in {"queued", "running"}), None)
        latest = {}
        for item in history:
            if self.debug_files is not None and item.get("model_mode") == "llm":
                item["debug_available"] = self.debug_files.path(item["id"]).is_file()
            if item["cycle"] == cycle:
                latest.setdefault(item["asin"], item)
        for row in scan["rows"]:
            asin = row["asin"]
            if self.vision:
                images = self.vision.pair(asin, cycle).public()
                if images["historical"] or images["current"]:
                    row["main_images"] = images
            if asin in running or (active and active["asin"] == asin):
                status = "working"
            elif row["status"] != "anomaly":
                status = row["status"]
            elif asin in latest and latest[asin]["status"] not in {"failed", "limited"}:
                status = "diagnosed"
            else:
                status = "pending"
            row["diagnostic_status"] = status
            row["diagnosis_id"] = latest[asin]["id"] if asin in latest else None
            if status == "pending":
                row["auto_skip_reason"] = ("本周期已有诊断尝试，可手动重试" if asin in latest
                                           else self._skip_reason(row, settings, usage) or "等待批量调度")
        summary = scan["summary"]
        summary.update(total_asins=len(scan["rows"]), normal_count=summary["normal"],
                       anomaly_count=summary["anomaly"], insufficient_count=summary["insufficient"],
                       diagnosed_count=sum(row["diagnostic_status"] == "diagnosed" for row in scan["ranked"]),
                       pending_count=sum(row["diagnostic_status"] == "pending" for row in scan["ranked"]))
        return {"cycle": cycle, "date": scan["rows"][0]["date"], "catalog": self.catalog,
                "scan": scan, "trend": trend, "settings": settings, "cycle_usage": usage,
                "history": history, "recovery": recovery, "active_job": active, "jobs": jobs,
                "model_mode": self.model_mode, "model_error": self.model_error, "seed": self.seed,
                "data_mode": "simulation", "llm_debug_enabled": self.debug_files is not None,
                "vision_enabled": self.vision is not None, "vision_model": self.vision.name if self.vision else None}

    def read_debug(self, diagnosis_id):
        if self.debug_files is None:
            raise LookupError("当前未启用 LLM 调试。")
        with self.store.connect() as db:
            row = db.execute(
                "SELECT id AS diagnosis_id, asin, cycle, created_at FROM diagnoses WHERE id=? AND result IS NOT NULL",
                (diagnosis_id,),
            ).fetchone()
        if row is not None:
            try:
                return self.debug_files.read(diagnosis_id, dict(row))
            except (OSError, ValueError, LookupError):
                pass
        raise LookupError("该诊断没有可读取的本地调试记录。")

    def read_vision_debug(self, debug_id, slot=None):
        if self.debug_files is not None and self.vision:
            try:
                if slot is not None:
                    return self.debug_files.read_image(debug_id, slot)
                return self.debug_files.read(debug_id, {"debug_id": debug_id, "kind": "standalone_vision"})
            except (OSError, ValueError, LookupError):
                pass
        raise LookupError("该独立对比没有可读取的本地调试记录。")

    def compare_main_images(self, historical, current):
        tool = self.vision
        if tool is None:
            raise LookupError("未启用视觉模型。")
        if not self.vision_compare_lock.acquire(blocking=False):
            raise Conflict("已有独立图片对比正在执行。")
        try:
            pair = imaging.upload_pair(historical, current)
            provenance = pair.public()
            images = {name: provenance[name] for name in ("historical", "current")}
            result = {"status": "unavailable", "reason": provenance["reason"], "reason_code": provenance["status"],
                      "model": tool.name, "images": images, "observation": None, "review": None}
            usage = engine.model_totals(tool)
            capture = DebugCapture(tool, self.model) if self.debug_files is not None else None
            debug_id = f"vision-{uuid4().hex}" if capture is not None else None
            events = []
            started = time.monotonic()

            def emit(kind, message, **payload):
                events.append({"type": kind, "message": message, "at": now(),
                               "elapsed_seconds": round(time.monotonic() - started, 4), "payload": payload})

            if provenance["status"] == "available":
                limit = min(tool.max_output_tokens, DEFAULTS["max_output_tokens"])
                quote = tool.quote(pair, limit)
                if quote.total <= engine.nonnegative_decimal(DEFAULTS["max_cost_usd"]):
                    if capture is not None:
                        for slot in images:
                            image = getattr(pair, slot)
                            if not any(secret.encode() in image.data for secret in capture.private):
                                images[slot]["preview_url"] = f"/api/vision/comparisons/{debug_id}/images/{slot}"
                    result, meter, charged = engine.perform_vision(
                        tool, pair, quote, started + min(tool.timeout, DEFAULTS["max_seconds"]), 1, emit, limit,
                        debug=capture, images=list(images.values()),
                    )
                    result["images"] = images
                    engine.add_model_usage(usage, meter, charged)
                else:
                    result.update(reason_code="budget", reason="独立对比的费用预留超出预算。")
            if not events:
                emit("vision_unavailable", result["reason"], reason_code=result["reason_code"])
            public = {"visual": result, "usage": usage}
            if capture is not None:
                try:
                    for slot, image in images.items():
                        if image and image["preview_url"]:
                            source = getattr(pair, slot)
                            self.debug_files.save_image(debug_id, slot, source.data, source.mime)
                    self.debug_files.save(capture.record(
                        {"debug_id": debug_id, "kind": "standalone_vision", "created_at": now()},
                        {**public, "trace": events},
                    ))
                    public["debug_id"] = debug_id
                except (OSError, ValueError, TypeError, LookupError) as exc:
                    logging.warning("Standalone visual debug record could not be saved: %s", type(exc).__name__)
                    for image in images.values():
                        if image is not None:
                            image["preview_url"] = None
            return public
        finally:
            self.vision_compare_lock.release()

    def change_settings(self, patch):
        with self.store.connect(write=True) as db:
            if db.execute("SELECT id FROM jobs WHERE status IN ('queued','running')").fetchone():
                raise Conflict("当前有执行中的任务，请在任务结束后更新预算。")
            settings = update_settings(self._settings(db), patch)
            self.store.set_meta(db, "settings", settings)
            return settings

    def decide(self, diagnosis_id, choice, note):
        if type(diagnosis_id) is not int or choice not in ("accept", "defer", "reject"):
            raise ValueError("请选择有效的诊断记录和处理决定。")
        if not isinstance(note, str) or len(note) > 2000:
            raise ValueError("决策备注最多 2000 字符。")
        with self.store.connect(write=True) as db:
            if not db.execute("SELECT 1 FROM diagnoses WHERE id=? AND result IS NOT NULL", (diagnosis_id,)).fetchone():
                raise LookupError("未找到诊断记录。")
            db.execute("INSERT INTO decisions(diagnosis_id,choice,note,saved_at) VALUES (?,?,?,?)",
                       (diagnosis_id, choice, note.strip(), now()))

    def submit(self, kind, asin=None):
        with self.store.connect(write=True) as db:
            if db.execute("SELECT id FROM jobs WHERE status IN ('queued','running')").fetchone():
                raise Conflict("已有任务执行中，请等待本次完成。")
            cycle = self.store.meta(db, "cycle")
            settings = self._settings(db)
            if kind == "manual":
                if not isinstance(asin, str) or asin not in self.catalog:
                    raise LookupError("未找到该 ASIN。")
                row = next(row for row in self._scan_at(db, cycle)["rows"] if row["asin"] == asin)
                if row["status"] == "insufficient":
                    raise ValueError("数据质量检查未通过：" + row["quality"])
                if self.model is None:
                    raise Conflict(self.model_error or "诊断模型未配置。")
            created = now()
            job = db.execute("INSERT INTO jobs(kind,status,asin,cycle,created_at) VALUES (?,'queued',?,?,?)",
                             (kind, asin, cycle, created))
            job_id = job.lastrowid
        worker = threading.Thread(target=self._run, args=(job_id, kind, asin, cycle, settings), daemon=True)
        worker.start()
        return {"id": job_id, "kind": kind, "status": "queued", "asin": asin, "cycle": cycle,
                "created_at": created, "events": []}

    def _run(self, job_id, kind, asin, cycle, settings):
        error = None
        try:
            with self.store.connect(write=True) as db:
                db.execute("UPDATE jobs SET status='running' WHERE id=?", (job_id,))
                self.store.event(db, job_id, self._event("job_start", "开始执行监控任务。" if kind != "manual" else "开始人工诊断。"))
            if kind == "advance":
                cycle, scan = self._advance(job_id, cycle, settings)
            else:
                with self.store.connect() as db:
                    db.execute("BEGIN")
                    scan = self._scan_at(db, cycle)
            self._emit(job_id, self._event("monitor_scan", f"周期 {cycle} 已扫描 {len(scan['rows'])} 个 ASIN，发现 {len(scan['ranked'])} 个异常。"))
            if kind == "manual":
                row = next(item for item in scan["rows"] if item["asin"] == asin)
                self._diagnose(job_id, row, settings, "manual")
            else:
                self._auto_diagnose(job_id, scan, cycle, settings)
        except Exception as exc:
            logging.error("Job %s failed with %s", job_id, type(exc).__name__)
            error = "执行任务发生内部错误。"
        with self.store.connect(write=True) as db:
            status = "failed" if error else "complete"
            self.store.event(db, job_id, self._event("job_failed" if error else "job_finish", error or "任务已完成。"))
            db.execute("UPDATE jobs SET status=?,ended_at=?,error=? WHERE id=?", (status, now(), error, job_id))

    def _advance(self, job_id, cycle, settings):
        following = cycle + 1
        with self.store.connect(write=True) as db:
            scan = self._calculate_scan(db, following, settings)
            recovery = self.store.save_period(db, following, scan, settings, "live")
            self.store.set_meta(db, "cycle", following)
            db.execute("UPDATE jobs SET cycle=? WHERE id=?", (following, job_id))
            self.store.event(db, job_id, self._event("cycle_advanced", f"已生成第 {following} 期模拟经营数据。"))
            for row in recovery:
                self.store.event(db, job_id, self._event(
                    "recovery", "本期可比 CVR 达到异常发生前锁定的恢复阈值。",
                    asin=row["asin"], payload=row["episode"],
                ))
        return following, scan

    def _auto_diagnose(self, job_id, scan, cycle, settings):
        with self.store.connect() as db:
            attempted = {row["asin"] for row in db.execute(
                "SELECT asin FROM diagnoses WHERE cycle=? AND (trigger='auto' OR json_extract(result,'$.status') NOT IN ('failed','limited'))",
                (cycle,))}
        for row in scan["ranked"]:
            if row["asin"] in attempted:
                continue
            with self.store.connect() as db:
                spent = self.store.usage(db, cycle)
            reason = self._skip_reason(row, settings, spent)
            if reason:
                self._emit(job_id, self._event("queued_anomaly", reason, asin=row["asin"]))
            else:
                self._diagnose(job_id, row, settings, "auto")

    def _diagnose(self, job_id, row, settings, trigger):
        asin, cycle = row["asin"], row["cycle"]
        with self.store.connect(write=True) as db:
            previous = list(reversed(self.store.history(db, asin=asin, before=cycle, limit=3)))
            limits = self._remaining(settings, self.store.usage(db, cycle))
            reserved = {"tool_calls": limits["max_tool_calls"], "model_calls": limits["max_model_calls"],
                        "cost_usd": limits["max_cost_usd"] if self.model_mode == "llm" else 0,
                        "anomaly": row, "model_mode": self.model_mode}
            created_at = now()
            entry = db.execute("INSERT INTO diagnoses(job_id,asin,cycle,trigger,created_at,reservation) VALUES (?,?,?,?,?,?)",
                               (job_id, asin, cycle, trigger, created_at, encode(reserved)))
            diagnosis_id = entry.lastrowid
        self._emit(job_id, self._event("diagnosis_start", "已载入对应商品的历史诊断。", asin=asin,
                                      payload={"diagnosis_id": diagnosis_id, "previous_cycles": [item["cycle"] for item in previous]}))

        def on_event(event):
            self._emit(job_id, {"at": now(), **event, "asin": asin, "diagnosis_id": diagnosis_id})

        debug = DebugCapture(self.model, self.vision) if self.debug_files is not None and self.model_mode == "llm" else None
        try:
            context = {**row, "dimension_preflight": simulation.dimensions_availability(self.seed, asin, cycle)}
            result = engine.diagnose(context, previous, lambda dimension: simulation.evidence(self.seed, asin, cycle, dimension),
                                     self.model, limits, on_event=on_event, debug=debug,
                                     vision=self.vision if self.model_mode == "llm" else None)
            serialized = encode(result)
        except Exception as exc:
            logging.error("Diagnosis %s failed with %s", diagnosis_id, type(exc).__name__)
            result = self._failure(row, "诊断引擎执行失败，已保留本次预算预留。", reserved)
            serialized = encode(result)
        if debug is not None:
            identity = {"diagnosis_id": diagnosis_id, "asin": asin, "cycle": cycle, "created_at": created_at}
            try:
                self.debug_files.save(debug.record(identity, result))
            except (OSError, ValueError, TypeError, RecursionError) as exc:
                logging.warning("Diagnosis %s debug record could not be saved: %s", diagnosis_id, type(exc).__name__)
        with self.store.connect(write=True) as db:
            db.execute("UPDATE diagnoses SET result=? WHERE id=?", (serialized, diagnosis_id))
            self.store.event(db, job_id, self._event("diagnosis_saved", "诊断结果已保存。", asin=asin,
                                                   payload={"diagnosis_id": diagnosis_id, "status": result["status"]}))

    def _failure(self, row, message, reserved):
        return {"status": "failed", "anomaly": row, "candidates": [], "evidence": [], "open_questions": [],
                "evidence_sufficiency": "insufficient",
                "actions": [], "revisions": [], "stop_reason": message, "limitations": [message],
                "trace": [self._event("warning", message)], "model_mode": self.model_mode,
                "usage": {key: reserved[key] for key in ("tool_calls", "model_calls", "cost_usd")}}
