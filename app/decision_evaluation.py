"""Score recommendations from an existing live Eval without calling a model."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from .config import ROOT
from .engine import suggested_actions


RUBRIC_FILE = ROOT / "decision_eval_cases.json"
AXES = ("action_relevance", "priority", "decision_boundary")
PIPELINES = ("delivered", "rules_only")


def recommendation_key(action):
    return action.get("fallback_reason") if action.get("dimension") is None else action.get("intent")


def matching_records(candidate, side, indexed_evidence, diagnosis_date):
    return {
        record["id"]: record
        for record in candidate.get(side, [])
        if indexed_evidence.get(record["id"]) == record
        and record["comparable"] is True
        and record["observed_at"][:10] == diagnosis_date
        and record["dimension"] == candidate["dimension"]
        and record["facts"].get("signal") in ({"risk"} if side == "support" else {"counter", "neutral"})
    }


def observed_conflict(left, right):
    """A citation pair must compare different values within one reference scope."""
    left_facts, right_facts = left["facts"], right["facts"]
    return (
        left["observed_at"] == right["observed_at"]
        and all(left_facts.get(field) == right_facts.get(field) for field in ("metric", "reference_from", "reference_to"))
        and left_facts.get("current") != right_facts.get("current")
    )


def cite_relevant(action, candidates, indexed_evidence, diagnosis_date, *, conflict):
    candidate = candidates.get(action["dimension"])
    expected = "mixed" if conflict else "supported"
    if candidate is None or candidate["assessment"] != expected:
        return False
    ids = set(action.get("evidence_ids", []))
    support = matching_records(candidate, "support", indexed_evidence, diagnosis_date)
    if not conflict:
        return bool(ids) and ids <= support.keys()
    oppose = matching_records(candidate, "oppose", indexed_evidence, diagnosis_date)
    return ids <= support.keys() | oppose.keys() and any(
        observed_conflict(support[left], oppose[right]) for left in ids & support.keys() for right in ids & oppose.keys()
    )


def score_actions(actions, diagnosis, rubric_case):
    candidates = {item["dimension"]: item for item in diagnosis.get("candidates", [])}
    evidence = {item["id"]: item for item in diagnosis.get("evidence", [])}
    diagnosis_date = diagnosis.get("anomaly", {}).get("date")
    supported = rubric_case["supported_intents"]
    conflicts = set(rubric_case["conflict_dimensions"])
    source_counts = Counter()
    covered = set()
    relevance, boundary, priority = [], [], []
    keys = []
    if not actions:
        relevance.append("未产生行动建议。")
        boundary.append("缺少供人工决策的下一步建议。")
    if diagnosis.get("causal_status") != "not_established":
        boundary.append("诊断未保留因果关系尚未建立的边界。")
    for position, action in enumerate(actions, 1):
        source_counts[action.get("source", "unknown")] += 1
        dimension, key = action.get("dimension"), recommendation_key(action)
        keys.append(key)
        if dimension is None:
            if key not in rubric_case["generic_reasons"] or action.get("evidence_ids") or action.get("intent"):
                message = f"建议 {position} 不是该场景允许的通用人工核查。"
                relevance.append(message)
                boundary.append(message)
            continue
        conflict = dimension in conflicts
        applicable = key == "verify_conflict" if conflict else key in supported.get(dimension, ())
        if not applicable:
            message = f"建议 {position} 超出该场景的人工核查范围。"
            relevance.append(message)
            boundary.append(message)
        elif not cite_relevant(action, candidates, evidence, diagnosis_date, conflict=conflict):
            message = f"建议 {position} 缺少仍可核验的当期观测" + ("或冲突双方。" if conflict else "。")
            relevance.append(message)
            boundary.append(message)
        else:
            covered.add(dimension)
    missing = sorted((supported.keys() | conflicts) - covered)
    if missing:
        relevance.append("未覆盖规定的有证据核查维度：" + "、".join(missing) + "。")
    if not keys or keys[0] not in rubric_case["first_actions"]:
        priority.append("首项建议未命中该案例的预定优先核查动作。")
    for position, key in enumerate(keys):
        before = rubric_case["requires_before"].get(key, ())
        missing_before = [item for item in before if item not in keys[:position]]
        if missing_before:
            priority.append(f"建议 {position + 1} 前缺少前置核查：" + "、".join(missing_before) + "。")
    failures = dict(zip(AXES, (relevance, priority, boundary), strict=True))
    return {
        "passed": not any(failures.values()),
        "checks": {axis: {"passed": not failures[axis], "problems": failures[axis]} for axis in AXES},
        "covered_dimensions": sorted(covered),
        "final_action_sources": dict(source_counts),
        "ordered_actions": actions,
    }


def proposal_metrics(accepted, rejected, reasons):
    submitted = accepted + rejected
    return {"submitted": submitted, "accepted": accepted, "rejected": rejected,
            "acceptance_rate": accepted / submitted if submitted else None,
            "rejection_reasons": dict(reasons)}


def rule_only_actions(diagnosis):
    analysis = next((event.get("payload", {}) for event in reversed(diagnosis["trace"])
                     if event["type"] == "analysis"), {})
    unverified = analysis.get("unverified_dimensions")
    if not isinstance(unverified, list):
        raise ValueError("诊断缺少规则对照需要的 unverified_dimensions Trace 字段。")
    actions, _ = suggested_actions(diagnosis["anomaly"], diagnosis["candidates"], unverified, None, "llm")
    return actions


def totals(passed, eligible):
    return {"passed": passed, "eligible": eligible, "failed": eligible - passed,
            "rate": passed / eligible if eligible else None}


def evaluate_decisions(run, rubric):
    if run["model_mode"] != "llm":
        raise ValueError("Decision Eval 需要真实 LLM Eval 报告。")
    indexed = {case["id"]: case for case in run["cases"]}
    if len(indexed) != len(run["cases"]):
        raise ValueError("真实报告中有重复案例标识。")
    outcomes = []
    for specification in rubric["cases"]:
        case_id = specification["case_id"]
        if case_id not in indexed:
            raise ValueError(f"真实报告未包含已冻结案例 {case_id}。")
        case = indexed[case_id]
        diagnosis = case.get("diagnosis")
        delivered, rules_only = (diagnosis["actions"], rule_only_actions(diagnosis)) if diagnosis else ([], [])
        validation = diagnosis["action_validation"] if diagnosis else {"accepted": 0, "rejected": 0, "rejection_reasons": {}}
        outcomes.append({
            "case_id": case_id, "split": case["split"], "scenario": specification["scenario"],
            "diagnosis_status": diagnosis["status"] if diagnosis else None,
            "evidence_sufficiency": diagnosis.get("evidence_sufficiency") if diagnosis else None,
            "priority_rationale": specification["priority_rationale"],
            "model_proposals": proposal_metrics(validation["accepted"], validation["rejected"], validation["rejection_reasons"]),
            "delivered": score_actions(delivered, diagnosis or {}, specification),
            "rules_only": score_actions(rules_only, diagnosis or {}, specification),
        })
    summary = {}
    for pipeline in PIPELINES:
        views = [case[pipeline] for case in outcomes]
        sources = Counter()
        for view in views:
            sources.update(view["final_action_sources"])
        summary[pipeline] = {
            "cases": totals(sum(view["passed"] for view in views), len(views)),
            "axes": {axis: totals(sum(view["checks"][axis]["passed"] for view in views), len(views)) for axis in AXES},
            "final_action_sources": dict(sources),
        }
    proposals = [case["model_proposals"] for case in outcomes]
    reasons = Counter()
    for value in proposals:
        reasons.update(value["rejection_reasons"])
    summary["model_proposals"] = proposal_metrics(sum(value["accepted"] for value in proposals),
                                                   sum(value["rejected"] for value in proposals), reasons)
    return {"rubric_id": rubric["rubric_id"], "frozen_against": rubric["frozen_against"],
            "model_id": run.get("model_id"), "case_file_sha256": run["case_file_sha256"],
            "summary": summary, "cases": outcomes,
            "measurement_notes": [
                "范围为评分表中预先指定的四个主诊断，使用同一批可信证据比较两种建议 pipeline。",
                "delivered 为实际交付的建议，其中可同时包含模型建议和规则兜底。规则对照禁用模型提案，并复用相同诊断的候选原因和待核查维度。",
                "行动质量各维分母为适用案例数，此评分表三维均适用于全部四例。提案通过率分母为实际受理和拒绝的模型提案数，零提案为不适用。",
                "建议来源统计单独列示。排序按预先记录的场景准则和建议列表位置评分。",
            ]}


def main(argv=None):
    parser = argparse.ArgumentParser(description="从真实 Eval 报告对比两种行动建议流程，不调用模型。")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rubric", type=Path, default=RUBRIC_FILE)
    args = parser.parse_args(argv)
    try:
        run_bytes, rubric_bytes = args.input.read_bytes(), args.rubric.read_bytes()
        report = evaluate_decisions(json.loads(run_bytes), json.loads(rubric_bytes))
        report.update(input_report_sha256=hashlib.sha256(run_bytes).hexdigest(),
                      rubric_sha256=hashlib.sha256(rubric_bytes).hexdigest())
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError) as error:
        parser.exit(2, f"Decision Eval 无法执行：{error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
