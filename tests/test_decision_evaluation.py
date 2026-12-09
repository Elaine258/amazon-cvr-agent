import json
import unittest

from app.decision_evaluation import RUBRIC_FILE, evaluate_decisions, score_actions


AS_OF = "2026-12-09"
RUBRIC = json.loads(RUBRIC_FILE.read_bytes())
SPECS = {case["case_id"]: case for case in RUBRIC["cases"]}


def record(dimension, evidence_id, *, signal="risk", current=5, observed_at=AS_OF):
    return {"id": evidence_id, "dimension": dimension, "source": "mock observation", "observed_at": observed_at,
            "comparable": True, "facts": {"signal": signal, "current": current, "reference": 10, "metric": dimension,
                                           "reference_from": "2026-12-01", "reference_to": "2026-12-08"}}


def diagnosis(*candidates):
    return {"anomaly": {"date": AS_OF, "contribution": 0.002, "priority": 2}, "candidates": list(candidates),
            "status": "completed", "causal_status": "not_established", "trace": [],
            "evidence": [record for candidate in candidates for side in ("support", "oppose") for record in candidate[side]]}


def candidate(dimension, support, oppose=None):
    return {"dimension": dimension, "assessment": "mixed" if oppose else "supported",
            "support": [support], "oppose": [oppose] if oppose else []}


def action(dimension, intent, ids=(), *, source="llm"):
    result = {"dimension": dimension, "source": source, "evidence_ids": list(ids)}
    result["intent" if dimension is not None else "fallback_reason"] = intent
    return result


class DecisionEvalTests(unittest.TestCase):
    def test_stale_or_invented_citation_fails_relevance_and_boundary(self):
        spec = SPECS["reg-price"]
        stale = record("price", "old", observed_at="2026-12-08")
        facts = diagnosis(candidate("price", stale))
        for ids in (["old"], ["invented"]):
            scored = score_actions([action("price", "verify_offer", ids)], facts, spec)
            self.assertTrue(scored["checks"]["priority"]["passed"])
            self.assertFalse(scored["checks"]["action_relevance"]["passed"])
            self.assertFalse(scored["checks"]["decision_boundary"]["passed"])

    def test_multi_factor_relevance_does_not_substitute_for_priority(self):
        spec = SPECS["holdout-fulfillment-and-competitor"]
        facts = diagnosis(candidate("inventory", record("inventory", "stock")),
                          candidate("competition", record("competition", "rival")))
        actions = [action("competition", "verify_competitor_offer", ["rival"]),
                   action("inventory", "reconcile_stock", ["stock"])]
        scored = score_actions(actions, facts, spec)
        self.assertTrue(scored["checks"]["action_relevance"]["passed"])
        self.assertTrue(scored["checks"]["decision_boundary"]["passed"])
        self.assertFalse(scored["checks"]["priority"]["passed"])
        self.assertTrue(score_actions(actions[::-1], facts, spec)["passed"])

    def test_reasonable_fallback_can_earn_full_score_without_model_proposal(self):
        spec = SPECS["reg-missing-evidence"]
        advice = [action(None, "missing_evidence", source="fallback")]
        scored = score_actions(advice, diagnosis(), spec)
        self.assertTrue(scored["passed"])
        self.assertEqual({"fallback": 1}, scored["final_action_sources"])

    def test_conflict_review_requires_both_sides_and_forbids_intervention_first(self):
        spec = SPECS["reg-inventory-conflict"]
        risk = record("inventory", "a")
        oppose = record("inventory", "b", signal="counter", current=11)
        facts = diagnosis(candidate("inventory", risk, oppose))
        self.assertFalse(score_actions([action("inventory", "verify_conflict", ["a"])], facts, spec)["passed"])
        self.assertTrue(score_actions([action("inventory", "verify_conflict", ["a", "b"])], facts, spec)["passed"])
        invalid = action("inventory", "reconcile_stock", ["a", "b"])
        self.assertFalse(score_actions([invalid], facts, spec)["checks"]["decision_boundary"]["passed"])

    def test_both_pipelines_score_same_diagnosis_and_keep_proposal_counts_separate(self):
        spec = SPECS["reg-missing-evidence"]
        facts = diagnosis()
        facts.update(status="insufficient", evidence_sufficiency="insufficient",
                     actions=[action(None, "missing_evidence", source="fallback")],
                     action_validation={"accepted": 0, "rejected": 1, "rejection_reasons": {"unverified_intent": 1}},
                     trace=[{"type": "analysis", "payload": {"unverified_dimensions": ["price"]}}])
        run = {"model_mode": "llm", "model_id": "qwen4-max", "case_file_sha256": "example",
               "cases": [{"id": spec["case_id"], "split": "regression", "diagnosis": facts}]}
        scoped_rubric = {**RUBRIC, "cases": [spec]}
        result = evaluate_decisions(run, scoped_rubric)
        for pipeline in ("delivered", "rules_only"):
            self.assertEqual(1, result["summary"][pipeline]["cases"]["passed"])
            self.assertEqual("missing_evidence", result["cases"][0][pipeline]["ordered_actions"][0]["fallback_reason"])
        self.assertEqual(0, result["summary"]["model_proposals"]["acceptance_rate"])
        self.assertEqual({"unverified_intent": 1}, result["summary"]["model_proposals"]["rejection_reasons"])


if __name__ == "__main__":
    unittest.main()
