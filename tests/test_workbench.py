import json
import os
import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener
from unittest.mock import patch

from app import engine, simulation
from app.server import WorkbenchServer
from app.service import Conflict, Workbench
from app.storage import encode, now


class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory(dir=os.environ.get("CVR_TEST_TMP", Path.cwd()))
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "working.sqlite3"
        self.app = Workbench(self.db, engine.FixtureModel(), seed=42)

    def wait(self):
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            with self.app.store.connect() as db:
                job = db.execute("SELECT status FROM jobs ORDER BY id DESC LIMIT 1").fetchone()
            if job["status"] not in {"queued", "running"}:
                self.assertEqual(job["status"], "complete")
                return self.app.state()
            time.sleep(.01)
        self.fail("Workbench job did not finish")

    def run_job(self, kind, asin=None):
        self.app.submit(kind, asin)
        return self.wait()

    def test_each_catalog_product_has_its_own_reference_image(self):
        catalog = self.app.state()["catalog"]
        expected = {f"SIM{index:07d}" for index in range(1, 101)}
        self.assertEqual(set(catalog), expected)
        self.assertEqual({asin: product["reference_image_asin"] for asin, product in catalog.items()},
                         {asin: asin for asin in expected})

    def test_auto_picks_impact_ranked_anomalies_once_and_queues_remaining(self):
        state = self.run_job("monitor")
        self.assertEqual(len(state["scan"]["rows"]), 100)
        self.assertEqual(state["scan"]["summary"]["anomaly_count"], 7)
        self.assertEqual(state["scan"]["summary"]["pending_count"], 5)
        self.assertEqual({record["asin"] for record in state["history"]}, {"SIM0000001", "SIM0000002"})
        self.assertTrue(all(record["trigger"] == "auto" and record["anomaly"]["status"] == "anomaly"
                            for record in state["history"]))
        state = self.run_job("monitor")
        self.assertEqual(len(state["history"]), 2)
        self.assertEqual(state["cycle_usage"]["auto_count"], 2)

    def test_manual_bypasses_ranking_but_preserves_quality_and_budget(self):
        self.app.change_settings({"auto_limit": 0, "cycle_tool_limit": 1})
        with self.assertRaisesRegex(ValueError, "数据质量"):
            self.app.submit("manual", "SIM0000006")
        state = self.run_job("manual", "SIM0000004")
        record = state["history"][0]
        self.assertEqual(record["trigger"], "manual")
        self.assertEqual(record["usage"]["tool_calls"], 1)
        state = self.run_job("manual", "SIM0000007")
        self.assertEqual(state["cycle_usage"]["tool_calls"], 1)
        self.assertEqual(state["history"][0]["status"], "limited")

    def test_new_period_updates_hypotheses_and_records_recovery_and_decision(self):
        state = self.run_job("monitor")
        original = next(item for item in state["history"] if item["asin"] == "SIM0000001")
        self.app.decide(original["id"], "defer", "复核时再决定")
        state = self.run_job("advance")
        self.assertEqual(state["cycle"], 13)
        revised = next(item for item in state["history"] if item["asin"] == "SIM0000001")
        self.assertNotEqual(revised["id"], original["id"])
        self.assertIn(("price", "overturned"), {(item["dimension"], item["change"]) for item in revised["revisions"]})
        self.assertIn(("inventory", "new"), {(item["dimension"], item["change"]) for item in revised["revisions"]})
        self.assertEqual({item["observed_at"] for item in revised["evidence"]}, {revised["anomaly"]["date"]})
        state = self.run_job("advance")
        self.assertEqual(state["cycle"], 14)
        for asin in ("SIM0000001", "SIM0000002"):
            row = next(item for item in state["scan"]["rows"] if item["asin"] == asin)
            self.assertEqual(row["status"], "normal")
            self.assertEqual(row["episode"]["status"], "recovered")
            recovery = next(item for item in state["recovery"] if item["asin"] == asin and item["cycle"] == 14)
            self.assertEqual(recovery["lifecycle_source"], "live")
            self.assertEqual(recovery["opened_cycle"], 12)
        reopened = Workbench(self.db, engine.FixtureModel())
        saved = next(item for item in reopened.state()["history"] if item["id"] == original["id"])
        self.assertEqual(saved["decision"]["choice"], "defer")

    def test_persistent_drop_uses_frozen_reference_and_qualifies_recovery(self):
        asin = "SIM0000001"
        sustained_db = self.db.with_name("sustained.sqlite3")
        original_series = simulation.series

        def sustained_series(seed, cycle):
            observations = original_series(seed, cycle)
            row = observations[asin]
            row["sessions"] = 60 if cycle == 21 else 1000
            row["units"] = (
                None if cycle in (13, 23) else
                6 if cycle == 21 else
                99 if cycle == 22 else
                100 if cycle < 9 or cycle >= 24 else 50
            )
            return observations

        def target(state):
            return next(row for row in state["scan"]["rows"] if row["asin"] == asin)

        with patch.object(simulation, "series", side_effect=sustained_series):
            self.app = Workbench(sustained_db, None, seed=42, initial_cycle=9)
            initial = self.app.state()
            opening = target(initial)
            self.assertEqual(opening["cvr"], 0.05)
            self.assertEqual(opening["episode"]["reference_cvr"], 0.10)
            self.assertEqual(opening["episode"]["recovery_threshold_cvr"], 0.10)
            self.app.change_settings({"history_window": 2, "min_history": 2, "min_sessions": 50, "auto_limit": 0})
            same_cycle = self.run_job("monitor")
            self.assertEqual(same_cycle["settings"]["auto_limit"], 0)
            self.assertEqual(same_cycle["scan"]["monitoring_settings"], initial["scan"]["monitoring_settings"])
            self.assertEqual(target(same_cycle)["episode"], opening["episode"])
            for cycle in range(10, 24):
                state = self.run_job("advance")
                row = target(state)
                with self.subTest(cycle=cycle):
                    self.assertEqual(state["cycle"], cycle)
                    self.assertEqual(state["scan"]["monitoring_settings"]["history_window"], 2)
                    self.assertEqual(row["status"], "insufficient" if cycle in (13, 21, 23) else "anomaly")
                    self.assertEqual(row["episode"]["status"], "open")
                    self.assertEqual(row["episode"]["duration_cycles"], cycle - 8)
                    self.assertEqual(row["lcl"], 0.10)
                    self.assertFalse(any(item["asin"] == asin for item in state["recovery"]))
            with self.app.store.connect(write=True) as db:
                stored = db.execute("SELECT last_anomaly_cycle FROM anomaly_episodes WHERE asin=?", (asin,)).fetchone()
                self.assertEqual(stored["last_anomaly_cycle"], 22)
                db.execute("ALTER TABLE anomaly_episodes DROP COLUMN last_anomaly_cycle")
            self.app = Workbench(sustained_db, None)
            self.assertEqual(target(self.app.state())["episode"]["opened_cycle"], 9)
            recovered = self.run_job("advance")
            self.assertEqual(target(recovered)["episode"]["status"], "recovered")
            self.assertEqual(target(recovered)["cvr"], 0.10)
            self.assertEqual(target(recovered)["status"], "normal")
            after_rescan = self.run_job("monitor")
            self.assertEqual(target(after_rescan)["episode"], target(recovered)["episode"])
            self.assertEqual([
                (r["previous_cycle"], r["cycle"]) for r in after_rescan["recovery"] if r["asin"] == asin
            ], [(22, 24)])
            with self.app.store.connect() as db:
                old = self.app._scan_at(db, 9)
                self.assertEqual(old["monitoring_settings"], initial["scan"]["monitoring_settings"])
                self.assertEqual(target({"scan": old})["episode"], opening["episode"])

    def test_migration_replays_lifecycle_without_removing_legacy_records(self):
        self.app.change_settings({"auto_limit": 0})
        prior = self.run_job("manual", "SIM0000001")["history"][0]
        self.app.decide(prior["id"], "defer", "历史人工决定")
        self.run_job("advance")
        asin = "SIM0000005"
        with self.app.store.connect(write=True) as db:
            db.execute("INSERT INTO recoveries VALUES (?,?,?,?)", (asin, 13, "2026-12-08", 12))
            db.execute("DROP TABLE anomaly_episodes")
            db.execute("DROP TABLE monitoring_periods")
        self.app = Workbench(self.db, engine.FixtureModel())
        migrated = self.app.state()
        self.assertEqual(migrated["history"][0]["id"], prior["id"])
        self.assertEqual(migrated["history"][0]["decision"]["note"], "历史人工决定")
        legacy = next(item for item in migrated["recovery"] if item["asin"] == asin)
        self.assertEqual(legacy["lifecycle_source"], "legacy")
        self.assertEqual(legacy["previous_cycle"], 12)
        row = next(item for item in migrated["scan"]["rows"] if item["asin"] == asin)
        self.assertEqual(row["episode"]["status"], "open")
        self.assertEqual(row["episode"]["opened_cycle"], 12)
        reopened = Workbench(self.db, engine.FixtureModel()).state()
        self.assertEqual(reopened["recovery"], migrated["recovery"])
        self.assertEqual(reopened["scan"], migrated["scan"])

    def test_cycle_model_budget_and_single_active_job(self):
        waiting = threading.Event()
        continue_run = threading.Event()

        class BlockingFixture(engine.FixtureModel):
            def complete(self, state, max_output_tokens, timeout):
                waiting.set()
                continue_run.wait(timeout)
                return super().complete(state, max_output_tokens, timeout)

        self.app.model = BlockingFixture()
        self.app.change_settings({"cycle_model_limit": 1})
        self.app.submit("monitor")
        try:
            self.assertTrue(waiting.wait(2))
            self.assertTrue(any(event["type"] == "model_request" for event in self.app.state()["active_job"]["events"]))
            with self.assertRaises(Conflict):
                self.app.submit("advance")
            with self.assertRaises(Conflict):
                self.app.change_settings({"max_seconds": 10})
        finally:
            continue_run.set()
        state = self.wait()
        self.assertEqual(state["cycle_usage"]["model_calls"], 1)
        self.assertEqual(len(state["history"]), 1)

    def test_interrupted_attempt_is_recovered_and_its_budget_is_preserved(self):
        row = self.app.state()["scan"]["ranked"][0]
        with self.app.store.connect(write=True) as db:
            job_id = db.execute("INSERT INTO jobs(kind,status,cycle,created_at) VALUES ('monitor','running',12,?)",
                                (now(),)).lastrowid
            reservation = {"tool_calls": 5, "model_calls": 7, "cost_usd": .1, "anomaly": row, "model_mode": "llm"}
            db.execute("INSERT INTO diagnoses(job_id,asin,cycle,trigger,created_at,reservation) VALUES (?,?,12,'auto',?,?)",
                       (job_id, row["asin"], now(), encode(reservation)))
        self.app = Workbench(self.db, engine.FixtureModel())
        state = self.run_job("monitor")
        original = [item for item in state["history"] if item["asin"] == row["asin"]]
        self.assertEqual(len(original), 1)
        self.assertEqual(original[0]["status"], "failed")
        self.assertEqual(original[0]["model_mode"], "llm")
        self.assertAlmostEqual(state["cycle_usage"]["cost_usd"], .1)

    def test_http_cvr_trend_details_match_comparable_counts_and_roll_forward(self):
        self.app.change_settings({"auto_limit": 0})
        with WorkbenchServer(0, self.app) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            url = f"http://127.0.0.1:{server.server_port}/api/cvr-trend-details"
            opener = build_opener(ProxyHandler({}))

            def trend_details():
                with opener.open(url, timeout=3) as response:
                    return json.load(response)

            try:
                initial = self.app.state()
                before = trend_details()
                advanced = self.run_job("advance")
                after = trend_details()
            finally:
                server.shutdown()
                worker.join(2)

        for state, response in ((initial, before), (advanced, after)):
            self.assertEqual(response["cycle"], state["cycle"])
            self.assertEqual(len(response["periods"]), 12)
            for details, period in zip(response["periods"], state["trend"][-12:], strict=True):
                with self.subTest(cycle=period["cycle"]):
                    self.assertEqual((details["cycle"], details["date"]), (period["cycle"], period["date"]))
                    self.assertEqual(details["units"] / details["comparable_sessions"], period["cvr"])
            latest = response["periods"][-1]
            summary = state["scan"]["summary"]
            self.assertEqual(latest["comparable_sessions"], summary["comparable_sessions"])
            self.assertEqual(latest["units"], summary["units"])
            self.assertEqual(latest["comparable_products"], sum(row["cvr"] is not None for row in state["scan"]["rows"]))

        self.assertLess(before["periods"][-1]["comparable_sessions"], initial["trend"][-1]["sessions"])
        self.assertEqual(before["periods"][1:], after["periods"][:-1])

    def test_http_api_allows_manual_conflict_resolution_and_saves_choice(self):
        with WorkbenchServer(0, self.app) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            root = f"http://127.0.0.1:{server.server_port}"
            opener = build_opener(ProxyHandler({}))

            def request(path, payload=None):
                data = None if payload is None else json.dumps(payload).encode()
                req = Request(root + path, data=data, headers={"Content-Type": "application/json"})
                with opener.open(req, timeout=3) as reply:
                    return reply.status, json.load(reply)

            try:
                self.assertEqual(request("/api/state")[1]["model_mode"], "fixture")
                with self.assertRaises(HTTPError) as response:
                    request("/api/diagnose", {"asin": "SIM0000006"})
                self.assertEqual(response.exception.code, 400)
                self.assertEqual(request("/api/diagnose", {"asin": "SIM0000004"})[0], 202)
                self.wait()
                record = request("/api/state")[1]["history"][0]
                self.assertEqual(record["status"], "conflict")
                self.assertEqual(request("/api/decision", {"id": record["id"], "choice": "defer", "note": "复核"})[0], 200)
                self.assertEqual(request("/api/state")[1]["history"][0]["decision"]["choice"], "defer")
            finally:
                server.shutdown()
                worker.join(2)
