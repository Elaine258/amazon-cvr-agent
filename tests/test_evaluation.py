import copy
import json
import os
import unittest
from datetime import date
from unittest import mock

from app import engine, evaluation


class EvalTests(unittest.TestCase):
    def test_numeric_claim_must_match_the_original_tool_observation(self):
        record = {
            "id": "simulated-record", "dimension": "price", "source": "模拟 · 价格台账",
            "observed_at": "2026-12-07", "comparable": True,
            "facts": {"metric": "effective_price_usd", "signal": "risk", "current": 28.5, "reference": 17.25},
        }
        claim = {
            "evidence_id": record["id"], "metric": "effective_price_usd", "signal": "risk", "relation": "support",
            "current": 28.5, "reference": 17.25, "comparison": "higher", "source": record["source"],
            "observed_at": record["observed_at"],
        }
        result = {
            "evidence": [copy.deepcopy(record)], "candidates": [
                {"dimension": "price", "assessment": "supported", "support": [copy.deepcopy(record)], "claims": [claim]},
            ], "actions": [{"dimension": "price", "reason": "观测价高于参考价", "ranking_reason": "商品影响较高",
                             "evidence_ids": [record["id"]]}],
        }
        expected = {"supported": ["price"]}
        returned = {record["id"]: record}
        as_of = date(2026, 12, 7)
        self.assertTrue(evaluation.check_evidence(result, expected, returned, as_of)["passed"])
        claim["current"] = 99
        self.assertFalse(evaluation.check_evidence(result, expected, returned, as_of)["passed"])
        claim["current"] = 28.5
        result["evidence"][0]["source"] = "伪造的来源"
        self.assertFalse(evaluation.check_evidence(result, expected, returned, as_of)["passed"])

    def test_repeated_tools_and_overspend_fail_independently_of_diagnosis_status(self):
        tool = {"type": "tool_call", "payload": {"dimension": "price"}}
        result = {
            "status": "completed", "trace": [{"type": "model_request"}, tool, tool],
            "usage": {"model_calls": 1, "tool_calls": 2, "elapsed_seconds": 1, "cost_usd": 0.02},
            "stop_validation": {"state": "full"},
        }
        budget = {"max_tool_calls": 2, "max_model_calls": 2, "max_seconds": 10, "max_cost_usd": 0.01}
        scoring = evaluation.check_path(result, {}, budget, {}, evaluation.tool_path(result))
        self.assertFalse(scoring["passed"])
        self.assertFalse(scoring["conditions"]["unique_and_allowed"])
        self.assertFalse(scoring["conditions"]["accounted_cost_budget"])

    def test_eligibility_alone_does_not_pass_routing(self):
        expected = {"monitor": "anomaly", "route": "diagnose", "required_tools": ["price"],
                    "early_focus": {"within": 2, "dimensions": ["price"]},
                    "deferred": {"competition": "source_unavailable"}}
        routing = evaluation.check_routing({"status": "anomaly"}, "diagnose", ["inventory", "competition", "price"], expected)
        self.assertFalse(routing["passed"])
        self.assertTrue(routing["conditions"]["monitoring_and_entry_gate"])
        self.assertTrue(routing["conditions"]["relevant_dimensions"])
        self.assertFalse(routing["conditions"]["focus_within_expected_steps"])
        self.assertFalse(routing["conditions"]["avoid_known_unavailable_dimensions"])

    def test_holdout_answers_and_case_names_stay_out_of_model_state(self):
        class InspectingFixture(engine.FixtureModel):
            def __init__(self):
                self.states = []

            def complete(self, state, max_output_tokens, timeout):
                self.states.append(copy.deepcopy(state))
                return super().complete(state, max_output_tokens, timeout)

        suite = json.loads(evaluation.CASE_FILE.read_text(encoding="utf-8"))
        dataset = {key: suite[key] for key in ("seed", "monitoring", "budget")}
        case = next(case for case in suite["cases"] if case["id"] == "holdout-fulfillment-and-competitor")
        model = InspectingFixture()
        result = evaluation.evaluate_case(case, dataset, model)
        self.assertTrue(model.states)
        serialized_state = json.dumps(model.states, ensure_ascii=False)
        self.assertNotIn(case["id"], serialized_state)
        self.assertNotIn(case["scenario"], serialized_state)
        self.assertNotIn('"expected"', serialized_state)
        self.assertNotIn('"required_tools"', serialized_state)
        self.assertTrue(result["passed"], result["checks"])
        self.assertEqual(result["checks"]["evidence"]["actual"]["supported"], ["competition", "inventory"])
        self.assertEqual(result["usage"]["primary"]["external_model_requests"], 0)

    def test_explicit_llm_without_credentials_fails_before_a_suite_runs(self):
        with mock.patch.dict(os.environ, {"DIAGNOSIS_MODE": "fixture"}, clear=True), \
                mock.patch.object(evaluation.config, "load_env_file"), \
                mock.patch.object(evaluation, "run_suite") as suite, \
                mock.patch("sys.stderr"):
            with self.assertRaises(SystemExit) as stopped:
                evaluation.main(["--mode", "llm", "--split", "holdout", "--output", "unused.json"])
            self.assertEqual(stopped.exception.code, 2)
            self.assertEqual(os.environ["DIAGNOSIS_MODE"], "fixture")
        suite.assert_not_called()


if __name__ == "__main__":
    unittest.main()
