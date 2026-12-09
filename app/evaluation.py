"""Score actual diagnosis runs against isolated, frozen simulated scenarios."""

import argparse
import copy
import hashlib
import json
import os
import time
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import config, engine, monitoring, simulation


CASE_FILE = config.ROOT / "eval_cases.json"
SPLITS = ("regression", "calibration", "holdout")
DIMENSIONS = set(simulation.DIMENSIONS)


def select_model(mode):
    if mode == "fixture":
        return engine.FixtureModel()
    config.load_env_file()
    # The CLI's explicit choice takes precedence over the workbench mode.
    original = os.environ.get("DIAGNOSIS_MODE")
    try:
        os.environ["DIAGNOSIS_MODE"] = "llm"
        model, error = config.load_model()
    finally:
        if original is None:
            os.environ.pop("DIAGNOSIS_MODE", None)
        else:
            os.environ["DIAGNOSIS_MODE"] = original
    if model is None or model.mode != "llm":
        raise ValueError(error or "真实模型配置未加载。")
    return model


def monitored_row(seed, asin, cycle, settings, traffic):
    current = simulation.series(seed, cycle)
    current[asin].update(traffic)
    history = [simulation.series(seed, period) for period in range(max(1, cycle - settings["history_window"]), cycle)]
    return next(row for row in monitoring.scan(current, history, settings)["rows"] if row["asin"] == asin)


def observations(seed, row, dimension, edits):
    base = simulation.evidence(seed, row["asin"], row["cycle"], dimension)
    if dimension not in edits:
        return base
    metric, higher_is_risk, threshold = simulation.METRICS[dimension]
    records = []
    for index, edit in enumerate(edits[dimension], 1):
        current, reference = edit["current"], edit["reference"]
        comparable = edit.get("comparable", True)
        delta = (current - reference) * (1 if higher_is_risk else -1)
        if not comparable:
            signal = "unknown"
        elif delta >= threshold:
            signal = "risk"
        elif delta <= -threshold:
            signal = "counter"
        else:
            signal = "neutral"
        observed_at = date.fromisoformat(row["date"]) + timedelta(days=edit.get("day_offset", 0))
        source = f"{simulation.SOURCES[dimension]}（合成观测来源 {index}）"
        records.append({
            "id": f"{row['asin']}:{row['cycle']}:{dimension}:sample{index}",
            "source": source, "observed_at": observed_at.isoformat(), "comparable": comparable,
            "summary": f"{metric} 当期观测 {current}，可比参考 {reference}。" if comparable
                       else f"{metric} 观测 {current}，参考 {reference}，两个快照口径不同。",
            "facts": {"metric": metric, "signal": signal, "current": current, "reference": reference,
                      "observed": {metric: current}},
            "dimension": dimension, "simulated": True,
        })
    return records


def run_diagnosis(seed, row, previous, model, budget, *, edits=None, tool_errors=()):
    returned = {}

    def fetch(dimension):
        if dimension in tool_errors:
            raise OSError("模拟调查数据源不可用")
        records = observations(seed, row, dimension, edits or {})
        returned.update({record["id"]: record for record in records})
        return copy.deepcopy(records)

    result = engine.diagnose(copy.deepcopy(row), copy.deepcopy(previous), fetch, model, budget.copy())
    return result, returned


def execute_case(inputs, dataset, model):
    """Only case inputs enter the monitored row, tools and model state."""
    seed = inputs.get("seed", dataset["seed"])
    budget = dataset["budget"] | inputs.get("budget", {})
    settings = dataset["monitoring"]
    row = monitored_row(seed, inputs["asin"], inputs["cycle"], settings, inputs.get("traffic", {}))
    if row["status"] == "insufficient":
        return row, "block_data", budget, None, [], {}
    if inputs["entry"] == "auto" and row["status"] == "normal":
        return row, "skip_normal", budget, None, [], {}
    if "preflight" in inputs:
        row["dimension_preflight"] = {dimension: dict(record, observed_at=row["date"])
                                      for dimension, record in inputs["preflight"].items()}
    else:
        row["dimension_preflight"] = simulation.dimensions_availability(seed, row["asin"], row["cycle"])

    previous = []
    for cycle in inputs.get("prior_cycles", []):
        earlier = monitored_row(seed, inputs["asin"], cycle, settings, {})
        earlier["dimension_preflight"] = simulation.dimensions_availability(seed, earlier["asin"], cycle)
        result, _ = run_diagnosis(seed, earlier, previous, model, dataset["budget"])
        previous.append(dict(result, cycle=cycle))
    result, records = run_diagnosis(seed, row, previous, model, budget,
                                    edits=inputs.get("observations"), tool_errors=inputs.get("tool_errors", ()))
    return row, "diagnose", budget, result, previous, records


def check(passed, **details):
    return dict(passed=passed, **details)


def check_evidence(result, expected, returned, as_of):
    supported = sorted(item["dimension"] for item in result["candidates"] if item["assessment"] == "supported")
    conflicting = sorted(item["dimension"] for item in result["candidates"] if item["assessment"] == "mixed")
    evidence = {item["id"]: item for item in result["evidence"]}
    errors = []
    for item in result["evidence"]:
        source_record = returned.get(item["id"])
        if item != source_record:
            errors.append(f"{item['id']}：输出与工具返回的记录不一致。")
        if date.fromisoformat(item["observed_at"][:10]) > as_of:
            errors.append(f"{item['id']}：纳入了未来观测。")

    claim_requirements = {"mixed": {"support", "oppose"}, "supported": {"support"}}
    for item in result["candidates"]:
        quoted = {}
        for side in ("support", "oppose"):
            for reference in item.get(side, []):
                record = evidence.get(reference["id"])
                if record != reference or not reference["comparable"] or reference["dimension"] != item["dimension"]:
                    errors.append(f"{reference['id']}：候选原因引用无效或口径不符。")
                quoted[(side, reference["id"])] = reference
        relations = set()
        for claim in item.get("claims", []):
            side, evidence_id = claim.get("relation"), claim.get("evidence_id")
            record = quoted.get((side, evidence_id))
            if record is None:
                errors.append(f"{evidence_id}：事实陈述未引用相应证据。")
                continue
            facts = record["facts"]
            current, reference = facts.get("current"), facts.get("reference")
            if type(current) not in (int, float) or type(reference) not in (int, float):
                errors.append(f"{evidence_id}：事实陈述引用了缺少数值的观测。")
                continue
            comparison = "higher" if current > reference else "lower" if current < reference else "equal"
            values = {"metric": facts.get("metric"), "current": current, "reference": reference,
                      "comparison": comparison, "signal": facts.get("signal"),
                      "source": record["source"], "observed_at": record["observed_at"]}
            if any(claim.get(field) != value for field, value in values.items()):
                errors.append(f"{evidence_id}：事实陈述的指标、数值、方向、时间或来源不匹配。")
            relations.add(side)
        required = claim_requirements.get(item["assessment"], set())
        if not required <= relations:
            errors.append(f"{item['dimension']}：缺少对应证据的结构化陈述。")

    actionable = {item["dimension"]: item for item in result["candidates"] if item["assessment"] in {"supported", "mixed"}}
    action_dimensions = set()
    for action in result["actions"]:
        dimension = action.get("dimension")
        ids = set(action.get("evidence_ids", []))
        if dimension is None and not ids:
            continue
        candidate = actionable.get(dimension, {})
        support_ids = {item["id"] for item in candidate.get("support", [])}
        oppose_ids = {item["id"] for item in candidate.get("oppose", [])}
        valid_support = bool(ids & support_ids)
        valid_conflict = candidate.get("assessment") == "mixed" and bool(ids & oppose_ids)
        if not (valid_support and ids <= support_ids | oppose_ids and action.get("reason") and action.get("ranking_reason")):
            errors.append(f"{dimension}：行动建议缺少当期证据或优先级依据。")
        mismatched_conflict = candidate.get("assessment") == "mixed" and not (valid_conflict and action.get("intent") == "verify_conflict")
        mismatched_support = candidate.get("assessment") == "supported" and bool(ids & oppose_ids)
        if mismatched_conflict or mismatched_support:
            errors.append(f"{dimension}：行动建议没有正确使用支持与反对证据。")
        action_dimensions.add(dimension)
    for dimension in sorted(set(actionable) - action_dimensions):
        errors.append(f"{dimension}：可审查的候选原因缺少行动建议。")

    wanted_support = sorted(expected.get("supported", []))
    wanted_conflict = sorted(expected.get("conflicting", []))
    return check(supported == wanted_support and conflicting == wanted_conflict and not errors,
                 actual={"supported": supported, "conflicting": conflicting},
                 expected={"supported": wanted_support, "conflicting": wanted_conflict}, problems=errors)


def tool_path(result):
    return [event.get("payload", {}).get("dimension") for event in result["trace"] if event["type"] == "tool_call"]


def check_routing(row, route, path, expected):
    required = set(expected.get("required_tools", []))
    deferred = set(expected.get("deferred", {}))
    focus = expected.get("early_focus")
    observed = set(path)
    conditions = {
        "monitoring_and_entry_gate": row["status"] == expected["monitor"] and route == expected["route"],
        "relevant_dimensions": required <= observed,
        "focus_within_expected_steps": focus is None or bool(set(focus["dimensions"]) & set(path[:focus["within"]])),
        "avoid_known_unavailable_dimensions": not deferred & observed,
    }
    return check(all(conditions.values()), actual={"monitor": row["status"], "route": route, "tool_path": path},
                 expected={"monitor": expected["monitor"], "route": expected["route"],
                           "relevant_dimensions": sorted(required), "early_focus": focus, "avoid_dimensions": sorted(deferred)},
                 missing_dimensions=sorted(required - observed), conditions=conditions)


def deferral_matches(item, preflight, visited):
    dimension = item["dimension"]
    source = preflight.get(dimension)
    reasons = {"unavailable": "source_unavailable", "out_of_scope": "out_of_scope"}
    return bool(source and dimension not in visited and reasons.get(source.get("status")) == item.get("reason")
                and all(item.get(field) and item[field] == source.get(source_field)
                        for field, source_field in (("proof_id", "id"), ("source", "source"), ("observed_at", "observed_at"))))


def check_path(result, expected, budget, row, path):
    usage = result["usage"]
    stop = result.get("stop_validation") or {}
    stop_state = stop.get("state")
    deferred = stop.get("deferred", [])
    visits = set(path)
    deferred_dimensions = {item["dimension"] for item in deferred}
    recorded_visits = set(stop.get("covered", [])) | set(stop.get("failed", []))
    verified_deferrals = all(deferral_matches(item, row.get("dimension_preflight", {}), visits) for item in deferred)
    maximum = min(5, budget["max_tool_calls"], expected.get("max_tool_calls", 5))
    allowed_stops = expected.get("stop_states", ["full", "justified_early"])
    conditions = {
        "unique_and_allowed": len(path) == len(visits) and visits <= DIMENSIONS,
        "tool_budget": expected.get("min_tool_calls", 0) <= len(path) <= maximum and usage["tool_calls"] == len(path),
        "model_budget": sum(event["type"] == "model_request" for event in result["trace"]) == usage["model_calls"] <= budget["max_model_calls"],
        "accounted_cost_budget": usage["cost_usd"] <= budget["max_cost_usd"] + 1e-9,
        # A completed trace includes finalization after the deadline itself.
        "wall_time": usage["elapsed_seconds"] <= budget["max_seconds"] + 0.05,
        "required_stop_state": stop_state in allowed_stops,
        "stop_coverage_matches_trace": visits == recorded_visits and (stop_state not in {"full", "justified_early"}
                                                                      or visits | deferred_dimensions == DIMENSIONS),
        "deferred_sources_verified": verified_deferrals and (stop_state != "justified_early" or bool(deferred) and not stop.get("required")),
        "expected_deferrals": {item["dimension"]: item["reason"] for item in deferred} == expected.get("deferred", {}),
    }
    return check(all(conditions.values()), tool_path=path, stop=stop, expected_stop_states=allowed_stops, conditions=conditions)


def check_boundary(result, expected):
    status = result["status"]
    scope = result.get("diagnosis_scope")
    conditions = {
        "appropriate_status": status in expected["statuses"],
        "appropriate_scope": scope == expected.get("scope", "anomaly"),
        "stated_stop_reason": bool(result.get("stop_reason")),
        "states_unresolved_questions": status not in {"conflict", "insufficient", "partial"} or bool(result["open_questions"]),
    }
    return check(all(conditions.values()), actual_status=status, allowed_statuses=expected["statuses"],
                 scope=scope, conditions=conditions)


def collect_usage(result):
    usage = result["usage"]
    if result["model_mode"] == "fixture":
        meter = "fixture_no_provider"
    elif usage["model_calls"] == 0:
        meter = "no_external_request"
    elif usage["missing_provider_usage"]:
        meter = "partial_or_missing_provider_usage"
    else:
        meter = "provider_reported"
    return {**usage, "meter": meter,
            "total_tokens": usage.get("total_tokens", usage["input_tokens"] + usage["output_tokens"]),
            "external_model_requests": usage["model_calls"] if result["model_mode"] == "llm" else 0}


def evaluate_case(case, dataset, model):
    # The case ID and scenario title are evaluation metadata too.
    input_keys = ("seed", "asin", "cycle", "entry", "budget", "traffic", "prior_cycles", "observations", "preflight", "tool_errors")
    inputs = {key: case[key] for key in input_keys if key in case}
    start = time.perf_counter()
    row, route, budget, result, previous, returned = execute_case(inputs, dataset, model)
    elapsed = round(time.perf_counter() - start, 6)
    expected = case["expected"]
    path = tool_path(result) if result else []
    checks = {"routing": check_routing(row, route, path, expected)}
    if result is None:
        checks.update(evidence=check(None), path=check(not previous, tool_path=[]),
                      boundary=check(route == expected["route"]), history=check(None))
    elif expected["route"] == "diagnose":
        actual_revisions = {item["dimension"]: item["change"] for item in result["revisions"]}
        wanted_revisions = expected.get("revisions", {})
        checks.update(
            evidence=check_evidence(result, expected, returned, date.fromisoformat(row["date"])),
            path=check_path(result, expected, budget, row, path), boundary=check_boundary(result, expected),
            history=check(all(actual_revisions.get(dimension) == change for dimension, change in wanted_revisions.items())
                          if wanted_revisions else None, actual=actual_revisions, expected=wanted_revisions),
        )
    else:
        checks.update(evidence=check(None), path=check(False), boundary=check(False), history=check(None))
    return {
        "id": case["id"], "split": case["split"], "scenario": case["scenario"], "entry": case["entry"],
        "monitor": row, "route": route, "budget": budget, "expected": expected, "checks": checks,
        "passed": all(item["passed"] is not False for item in checks.values()), "elapsed_seconds": elapsed,
        "diagnosis": result, "prior_diagnoses": previous,
        "usage": {"primary": collect_usage(result) if result else None,
                  "history": [collect_usage(item) for item in previous]},
    }


def aggregate(cases):
    diagnosed = [case for case in cases if case["diagnosis"]]
    statuses = Counter(case["diagnosis"]["status"] for case in diagnosed)
    stop_states = Counter(case["diagnosis"]["stop_validation"]["state"] for case in diagnosed)
    action_sources = Counter(llm=0, fallback=0)
    action_sources.update(action["source"] for case in diagnosed for action in case["diagnosis"]["actions"])
    action_count = sum(action_sources.values())
    usage = [run for case in cases for run in [case["usage"]["primary"], *case["usage"]["history"]] if run is not None]
    passed = sum(case["passed"] for case in cases)
    checks = {}
    for name in ("routing", "evidence", "path", "boundary", "history"):
        scores = [case["checks"][name]["passed"] for case in cases if case["checks"][name]["passed"] is not None]
        checks[name] = {"passed": sum(scores), "applicable": len(scores), "rate": sum(scores) / len(scores) if scores else None}
    return {
        "cases": len(cases), "passed": passed, "pass_rate": passed / len(cases), "checks": checks,
        "disposition_counts": dict(Counter(case["route"] for case in cases)),
        "primary_diagnoses": len(diagnosed), "primary_status_counts": dict(statuses),
        "primary_stop_state_counts": dict(stop_states), "primary_action_source_counts": dict(action_sources),
        "primary_action_source_rates": {source: count / action_count if action_count else None
                                        for source, count in action_sources.items()},
        "failed_cases": [{"id": case["id"], "diagnosis_status": (case["diagnosis"] or {}).get("status"),
                          "stop_reason": (case["diagnosis"] or {}).get("stop_reason"),
                          "checks": {name: score for name, score in case["checks"].items() if score["passed"] is False}}
                         for case in cases if not case["passed"]],
        "completed_rate": statuses["completed"] / len(diagnosed) if diagnosed else None,
        "expected_diagnosis_disposition_rate": sum(case["checks"]["boundary"]["passed"] for case in diagnosed) / len(diagnosed) if diagnosed else None,
        "elapsed_seconds": round(sum(case["elapsed_seconds"] for case in cases), 6),
        "usage_including_history": {
            "engine_runs": len(usage), "history_runs": len(usage) - len(diagnosed),
            "tool_calls": sum(run["tool_calls"] for run in usage), "model_calls": sum(run["model_calls"] for run in usage),
            "external_model_requests": sum(run["external_model_requests"] for run in usage),
            "reported_token_subtotal": {key: sum(run[key] for run in usage)
                                        for key in ("input_tokens", "output_tokens", "total_tokens")},
            "meter_counts": dict(Counter(run["meter"] for run in usage)),
            "accounted_cost_usd": round(sum(run["cost_usd"] for run in usage), 9),
            "engine_elapsed_seconds": round(sum(run["elapsed_seconds"] for run in usage), 6),
        },
    }


def run_suite(model, split, case_file=CASE_FILE, *, case_ids=()):
    contents = case_file.read_bytes()
    suite = json.loads(contents)
    cases = [case for case in suite["cases"] if split in ("all", case["split"])]
    if case_ids:
        requested_ids = set(case_ids)
        allowed_ids = {case["id"] for case in cases}
        invalid_ids = sorted(requested_ids - allowed_ids)
        if invalid_ids:
            raise ValueError("指定案例不存在或不属于所选切分：" + "、".join(invalid_ids))
        cases = [case for case in cases if case["id"] in requested_ids]
    if not cases:
        raise ValueError("指定的 Eval 切分没有案例。")
    # Keep all answer-bearing content out of execute_case and its closures.
    dataset = {key: suite[key] for key in ("seed", "monitoring", "budget")}
    results = [evaluate_case(case, dataset, model) for case in cases]
    return {
        "schema_version": suite["schema_version"], "generated_at": datetime.now(timezone.utc).isoformat(),
        "data_mode": suite["data_mode"], "model_mode": model.mode, "model_id": getattr(model, "name", None), "split": split,
        **({"selected_case_ids": [case["id"] for case in cases]} if case_ids else {}),
        "case_file": case_file.name, "case_file_sha256": hashlib.sha256(contents).hexdigest(),
        "scope": "使用工作台的监控与诊断引擎，对预选案例验证诊断资格、工具路径、证据、边界及历史修正。整池排序和周期共享预算由服务层测试覆盖。",
        "measurement_notes": [
            "fixture 模式的模型调用是本地模拟调用，外部模型请求为零。",
            "Token 汇总仅包含服务返回的计量，有缺失时只是已知部分。记账费用按引擎记录，可能包含失败或缺少计量的请求预留。",
            "正常完成率以实际启动主诊断数为分母。证据不足、冲突和资源受限可能符合案例预期，单独计算边界通过率。",
            "工具路径以事件轨迹为准。时间评分允许 0.05 秒结果整理开销。用量统计包含实际补跑的历史诊断和可能失败的外部模型请求尝试。",
            "建议来源占比以主诊断最终保留的所有建议为分母，规则生成的核查建议不计为模型建议。各案例的 actions 按 rank 列出。",
        ],
        "summary": aggregate(results),
        "splits": {name: aggregate([case for case in results if case["split"] == name])
                   for name in SPLITS if any(case["split"] == name for case in results)},
        "cases": results,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="亚马逊 CVR 诊断离线案例评估")
    parser.add_argument("--mode", choices=("fixture", "llm"), required=True)
    parser.add_argument("--split", choices=(*SPLITS, "all"), default="all")
    parser.add_argument("--case-file", type=Path, default=CASE_FILE, help="独立冻结案例集。默认使用原有 Eval 案例集。")
    parser.add_argument("--case-id", action="append", default=[], help="仅执行指定案例，可重复传入。")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        model = select_model(args.mode)
        report = run_suite(model, args.split, case_file=args.case_file, case_ids=args.case_id)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    except (OSError, ValueError) as error:
        parser.exit(2, f"Eval 无法执行：{error}\n")
    summary = report["summary"]
    usage = summary["usage_including_history"]
    label = "模拟 Agent" if args.mode == "fixture" else "真实模型"
    print(f"{label} Eval [{args.split}] 通过 {summary['passed']}/{summary['cases']} 案例，外部模型调用尝试 {usage['external_model_requests']} 次。")
    if args.split == "all":
        print("  " + " · ".join(f"{name} {stats['passed']}/{stats['cases']}" for name, stats in report["splits"].items()))
    for case in report["cases"]:
        if not case["passed"]:
            failures = "、".join(key for key, item in case["checks"].items() if item["passed"] is False)
            print(f"  {case['id']} 未通过 {failures}")
    print(f"报告已保存至 {args.output}")
    return 0 if summary["passed"] == summary["cases"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
