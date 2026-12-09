import unittest

from app.engine import DIMENSIONS, FixtureModel, ModelReply, diagnose
from test_engine import ScriptedLLM, observation


DATE = "2026-10-12"


def proof(dimension, status="unavailable", *, proof_id=None, observed_at=DATE):
    return {"id": proof_id or f"coverage-{dimension}", "status": status,
            "source": "当期数据源目录", "observed_at": observed_at}


def records_with(*supported):
    return {dimension: [observation(dimension, "risk" if dimension in supported else "neutral")]
            for dimension in DIMENSIONS}


def run_diagnosis(records, *, model=None, preflight=None, previous=None, source_failures=()):
    row = {"asin": "SIM200", "cycle": 12, "date": DATE, "status": "anomaly"}
    if preflight is not None:
        row["dimension_preflight"] = preflight
    visited = []

    def fetch(dimension):
        visited.append(dimension)
        if dimension in source_failures:
            raise OSError("source unavailable at fetch time")
        return records.get(dimension, [])

    result = diagnose(row, previous or [], fetch, model or FixtureModel(), {})
    return result, visited


def event_payload(result, name):
    return next(event["payload"] for event in result["trace"] if event["type"] == name)


class PreflightDispatchTest(unittest.TestCase):
    def test_all_sources_verified_unavailable_stop_without_model_or_tools(self):
        class UnexpectedModel(FixtureModel):
            def complete(self, state, max_output_tokens, timeout):
                raise AssertionError("Unexpected model invocation")

        preflight = {dimension: proof(dimension) for dimension in DIMENSIONS}
        result, visited = run_diagnosis({}, preflight=preflight, model=UnexpectedModel())
        self.assertEqual([], visited)
        self.assertEqual((0, 0), (result["usage"]["model_calls"], result["usage"]["tool_calls"]))
        self.assertEqual("insufficient", result["status"])
        self.assertEqual([], result["evidence"])
        self.assertEqual([], result["candidates"])
        stop = result["stop_validation"]
        self.assertEqual("justified_early", stop["state"])
        self.assertEqual([], stop["required"])
        self.assertEqual(set(DIMENSIONS), {entry["dimension"] for entry in stop["deferred"]})
        self.assertEqual(stop["deferred"], event_payload(result, "preflight")["deferred"])
        for entry in stop["deferred"]:
            original = preflight[entry["dimension"]]
            self.assertEqual(("source_unavailable", original["id"], original["source"], DATE),
                             (entry["reason"], entry["proof_id"], entry["source"], entry["observed_at"]))

    def test_blocked_tool_cannot_dispatch_and_deferral_uses_original_proof(self):
        class RequestsBlockedTool(FixtureModel):
            def __init__(self):
                self.offered = []

            def complete(self, state, max_output_tokens, timeout):
                self.offered.append(state["available_dimensions"])
                if len(self.offered) == 1:
                    return ModelReply({"decision": "investigate", "dimension": "reputation"}, 0, 0)
                result = super().complete(state, max_output_tokens, timeout)
                if result.decision["decision"] == "finish":
                    result.decision.pop("stop")
                return result

        model = RequestsBlockedTool()
        result, visited = run_diagnosis(records_with("price"), model=model,
                                        preflight={"reputation": proof("reputation")})
        self.assertTrue(all("reputation" not in offered for offered in model.offered))
        self.assertCountEqual(set(DIMENSIONS) - {"reputation"}, visited)
        self.assertTrue(any(event["type"] == "warning" for event in result["trace"]))
        self.assertEqual("partial", result["status"])
        self.assertEqual("justified_early", result["stop_validation"]["state"])
        self.assertEqual("coverage-reputation", result["stop_validation"]["deferred"][0]["proof_id"])

    def test_ambiguous_stale_future_and_incomplete_proofs_do_not_block_dispatch(self):
        preflight = {"price": proof("price", proof_id="shared"),
                     "content": proof("content", proof_id="shared"),
                     "reputation": proof("reputation", observed_at="2026-10-11"),
                     "inventory": proof("inventory", observed_at="2026-10-13"),
                     "competition": {**proof("competition"), "source": ""}}
        result, visited = run_diagnosis(records_with("content"), preflight=preflight)
        self.assertCountEqual(DIMENSIONS, visited)
        self.assertEqual("completed", result["status"])
        self.assertEqual([], result["stop_validation"]["deferred"])

    def test_historical_hypothesis_cannot_be_hidden_by_out_of_scope_proof(self):
        previous = [{"candidates": [{"dimension": "competition", "label": "竞品风险", "assessment": "supported",
                                      "support": [observation("competition", "risk", cycle=11)]}]}]
        result, visited = run_diagnosis(records_with("content"), previous=previous,
                                        preflight={"competition": proof("competition", "out_of_scope")})
        self.assertCountEqual(DIMENSIONS, visited)
        self.assertEqual([], result["stop_validation"]["deferred"])
        self.assertFalse(event_payload(result, "preflight")["records"][0]["deferral_allowed"])
        self.assertIn(("competition", "overturned"), [(entry["dimension"], entry["change"])
                                                       for entry in result["revisions"]])

    def test_unexpected_source_failures_are_not_preemptively_skipped(self):
        result, visited = run_diagnosis({}, source_failures=DIMENSIONS)
        self.assertCountEqual(DIMENSIONS, visited)
        self.assertEqual("failed", result["status"])
        self.assertEqual("interrupted", result["stop_validation"]["state"])
        self.assertCountEqual(DIMENSIONS, result["stop_validation"]["failed"])


class CompletionTest(unittest.TestCase):
    def test_complete_coverage_with_valid_support_outweighs_model_partial_hint(self):
        result, visited = run_diagnosis(records_with("price", "content"),
                                        model=ScriptedLLM(lambda decision: decision.update(partial=True)))
        self.assertCountEqual(DIMENSIONS, visited)
        self.assertEqual(("completed", "supporting", "not_established"),
                         (result["status"], result["evidence_sufficiency"], result["causal_status"]))
        analysis = event_payload(result, "analysis")
        self.assertEqual(("full", [], True), (analysis["investigation_state"], analysis["unverified_dimensions"],
                                              analysis["model_partial_hint"]))

    def test_observation_and_analysis_gaps_keep_status_partial(self):
        for gap in ("unknown_source_failure", "noncomparable", "unclaimed_risk"):
            with self.subTest(gap=gap):
                records = records_with("price", "inventory")
                if gap == "noncomparable":
                    records["inventory"][0]["comparable"] = False

                def finish(decision):
                    decision["partial"] = False
                    if gap == "unclaimed_risk":
                        decision["candidates"] = [item for item in decision["candidates"]
                                                  if item["dimension"] != "inventory"]

                failures = ["inventory"] if gap == "unknown_source_failure" else []
                result, _ = run_diagnosis(records, model=ScriptedLLM(finish), source_failures=failures)
                self.assertEqual("partial", result["status"])
                self.assertEqual(["inventory"], event_payload(result, "analysis")["unverified_dimensions"])

    def test_wrong_metric_does_not_close_a_gap_in_an_earlier_hypothesis(self):
        earlier = observation("inventory", "risk", cycle=11)
        records = records_with("price")
        records["inventory"][0]["facts"]["metric"] = "unrelated inventory metric"
        previous = [{"candidates": [{"dimension": "inventory", "label": "库存风险", "assessment": "supported",
                                      "support": [earlier]}]}]
        result, _ = run_diagnosis(records, previous=previous)
        self.assertEqual("partial", result["status"])
        self.assertEqual(["inventory"], event_payload(result, "analysis")["unverified_dimensions"])
        self.assertIn(("inventory", "insufficient"), [(entry["dimension"], entry["change"])
                                                        for entry in result["revisions"]])

    def test_full_investigation_can_end_in_conflict_or_insufficient_evidence(self):
        neutral = records_with()
        conflict = records_with("inventory")
        conflict["inventory"].append(observation("inventory", "counter", source="secondary", current=13))
        for records, status in ((neutral, "insufficient"), (conflict, "conflict")):
            with self.subTest(status=status):
                model = ScriptedLLM(lambda decision: decision.update(partial=False))
                result, visited = run_diagnosis(records, model=model)
                self.assertCountEqual(DIMENSIONS, visited)
                self.assertEqual(status, result["status"])
                self.assertEqual("not_established", result["causal_status"])


if __name__ == "__main__":
    unittest.main()
