import json
import time
import unittest
from decimal import Decimal
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

from app.engine import DIMENSIONS, CompatibleModel, FixtureModel, ModelReply, Quote, diagnose


def observation(dimension, signal, *, comparable=True, source="primary", cycle=12, current=10):
    return {"id": f"{cycle}-{dimension}-{source}", "source": source, "observed_at": f"2026-10-{cycle:02d}",
            "summary": f"{dimension} observation", "comparable": comparable,
            "facts": {"signal": signal, "metric": f"{dimension} metric", "current": current, "reference": 12}}


def fixture_run(records, *, previous=None, asin="SIM100", budget=None, model=None):
    return diagnose({"asin": asin, "cycle": 12}, previous or [], lambda dimension: records.get(dimension, []),
                    model or FixtureModel(), budget or {})


def investigation_order(result):
    return [event["payload"]["dimension"] for event in result["trace"] if event["type"] == "tool_call"]


class ScriptedLLM(FixtureModel):
    mode = "llm"

    def __init__(self, finish):
        self.finish = finish

    def complete(self, state, max_output_tokens, timeout):
        reply = super().complete(state, max_output_tokens, timeout)
        if reply.decision["decision"] == "finish":
            self.finish(reply.decision)
        return reply


def action_proposal(dimension, intent, refs, rank=1, **changes):
    proposal = {"dimension": dimension, "intent": intent, "evidence_ids": refs, "rank": rank,
                "reason": "reconcile_sources" if intent == "verify_conflict" else "confirm_observation",
                "ranking_factors": {"business_impact": 2, "evidence_reliability": 3, "intervenability": 2,
                                    "urgency": 2, "execution_cost": 1, "risk": 1},
                "decisive_factors": ["urgency", "evidence_reliability"], "tradeoff": "act_soon"}
    proposal.update(changes)
    return proposal


class EngineTest(unittest.TestCase):
    def test_multi_factor_and_replanning_after_first_observation(self):
        # Same ASIN, same first tool. Changing its result changes the next selected tool.
        baseline = fixture_run({})
        first = investigation_order(baseline)[0]
        other = "inventory" if first != "inventory" else "price"
        records = {dimension: [observation(dimension, "risk" if dimension in {first, other} else "neutral")]
                   for dimension in DIMENSIONS}
        result = fixture_run(records)
        self.assertEqual("completed", result["status"])
        self.assertEqual(investigation_order(result)[0], first)
        self.assertNotEqual(investigation_order(baseline), investigation_order(result))
        self.assertEqual({first, other}, {c["dimension"] for c in result["candidates"]
                                         if c["assessment"] == "supported"})
        self.assertEqual(5, result["usage"]["tool_calls"])

    def test_no_causal_attribution_from_noncomparable_or_invalid_evidence(self):
        def invent(decision):
            decision["candidates"] = [{"dimension": "price", "claims": [
                {"evidence_id": key, "metric": "price metric", "current": 10, "reference": 12,
                 "comparison": "lower", "signal": "risk"} for key in ("invented", "12-price-primary")]}]

        result = fixture_run({"price": [observation("price", "risk", comparable=False)]}, model=ScriptedLLM(invent))
        self.assertEqual("insufficient", result["status"])
        self.assertEqual([], result["candidates"][0]["support"])
        self.assertEqual("insufficient", result["evidence_sufficiency"])

    def test_contradictory_observations_are_visible_together(self):
        evidence = [observation("inventory", "risk"), observation("inventory", "counter", source="secondary", current=13)]
        result = fixture_run({"inventory": evidence})
        self.assertEqual("conflict", result["status"])
        candidate = result["candidates"][0]
        self.assertEqual("mixed", candidate["assessment"])
        self.assertEqual(evidence[0]["id"], candidate["support"][0]["id"])
        self.assertEqual(evidence[1]["id"], candidate["oppose"][0]["id"])

    def test_valid_same_dimension_reference_cannot_support_false_numbers_or_mechanism(self):
        price = observation("price", "risk", current=34)
        price["facts"].update(metric="effective_price_usd", reference=26)

        def invent(decision):
            decision["candidates"][0]["claims"][0]["current"] = 66
            decision["candidates"][0]["hypothesis"] = "价格翻倍说明广告停投导致转化率下跌。"
            decision["open_questions"] = ["为什么价格翻倍已经造成销售下跌？"]

        result = fixture_run({"price": [price]}, model=ScriptedLLM(invent))
        self.assertEqual("partial", result["status"])
        self.assertEqual([], result["candidates"][0]["claims"])
        self.assertEqual([], result["candidates"][0]["support"])
        self.assertNotIn("价格翻倍", str(result))
        self.assertNotIn("广告停投", str(result))

        def append_false_prose(decision):
            decision["candidates"][0]["claims"][0]["statement"] = "价格翻倍由广告停投导致。"
            decision["candidates"][0]["hypothesis"] = "价格翻倍由广告停投导致。"

        result = fixture_run({"price": [price]}, model=ScriptedLLM(append_false_prose))
        claim = result["candidates"][0]["claims"][0]
        self.assertEqual((price["id"], 34, 26, "higher"), (claim["evidence_id"], claim["value"], claim["reference"], claim["comparison"]))
        self.assertIn("34 USD", claim["statement"])
        self.assertNotIn("广告停投", str(result))

    def test_known_competition_metric_cannot_be_attributed_to_content(self):
        wrong_tool_record = observation("content", "risk")
        wrong_tool_record["facts"]["metric"] = "competitor_offer_usd"
        result = fixture_run({"content": [wrong_tool_record]})
        self.assertFalse(any(candidate["assessment"] == "supported" for candidate in result["candidates"]))

        content = observation("content", "risk", current=2)
        content["facts"].update(metric="customer_visible_media_count", reference=6)

        def fabricate_offer(decision):
            decision["candidates"] = [{"dimension": "competition", "hypothesis": "竞品降价90%",
                                       "claims": [{"evidence_id": content["id"], "metric": "competitor_offer_usd",
                                                   "current": 10, "reference": 100, "comparison": "lower", "signal": "risk"}]}]

        result = fixture_run({"content": [content]}, model=ScriptedLLM(fabricate_offer))
        candidate = next(item for item in result["candidates"] if item["dimension"] == "competition")
        self.assertEqual(("insufficient", [], []), (candidate["assessment"], candidate["support"], candidate["claims"]))
        self.assertEqual("not_established", result["causal_status"])
        self.assertNotIn("竞品降价90%", str(result))

    def test_invalid_early_stop_replans_and_preserves_second_factor(self):
        class TryShortcut(FixtureModel):
            def complete(self, state, max_output_tokens, timeout):
                if not state["queried"]:
                    return ModelReply({"decision": "investigate", "dimension": "price"}, 0, 0)
                if len(state["queried"]) == 1 and not state["stop_feedback"]:
                    return ModelReply({"decision": "finish", "candidates": [], "open_questions": [], "stop": {"deferred": [
                        {"dimension": "competition", "reason": "out_of_scope", "proof_id": "made-up"}]}}, 0, 0)
                return super().complete(state, max_output_tokens, timeout)

        records = {dimension: [observation(dimension, "risk" if dimension in {"competition", "price"} else "neutral")]
                   for dimension in DIMENSIONS}
        result = fixture_run(records, model=TryShortcut())
        self.assertEqual("completed", result["status"])
        self.assertEqual("full", result["stop_validation"]["state"])
        self.assertEqual(1, result["stop_validation"]["rejected_attempts"])
        self.assertIn("competition", next(e for e in result["trace"] if e["type"] == "stop_rejected")["payload"]["required"])
        self.assertEqual({"price", "competition"}, {item["dimension"] for item in result["candidates"]})

    def test_fresh_preflight_allows_meaningful_early_stop(self):
        anomaly = {"asin": "SIM100", "cycle": 12, "date": "2026-10-12", "dimension_preflight": {"competition": {
            "id": "scope-1", "status": "out_of_scope", "source": "适用范围清单", "observed_at": "2026-10-12"}}}

        def fetch(dimension):
            return [observation(dimension, "risk" if dimension == "price" else "neutral")]

        result = diagnose(anomaly, [], fetch, FixtureModel(), {})
        self.assertEqual(("completed", 4), (result["status"], result["usage"]["tool_calls"]))
        self.assertEqual("justified_early", result["stop_validation"]["state"])
        self.assertEqual("scope-1", result["stop_validation"]["deferred"][0]["proof_id"])
        self.assertNotIn("competition", investigation_order(result))
        anomaly["dimension_preflight"]["competition"]["observed_at"] = "2026-10-11"
        result = diagnose(anomaly, [], fetch, FixtureModel(), {})
        self.assertEqual("full", result["stop_validation"]["state"])
        self.assertIn("competition", investigation_order(result))

    def test_llm_ranked_actions_ground_and_preserve_model_order(self):
        price, competitor = observation("price", "risk"), observation("competition", "risk")

        def finish(decision):
            decision["actions"] = [
                action_proposal("price", "verify_offer", [price["id"]], 2),
                action_proposal("competition", "review_response_plan", [competitor["id"]], 1,
                                title="立刻修改实际售价", detail="实施效果已验证"),
                action_proposal("competition", "verify_competitor_offer", [price["id"]], 3),
            ]

        records = {dimension: [observation(dimension, "neutral")] for dimension in DIMENSIONS}
        records.update(price=[price], competition=[competitor])
        result = fixture_run(records, model=ScriptedLLM(finish))
        self.assertEqual({"accepted": 2, "rejected": 1, "fallback": 0,
                          "rejection_reasons": {"unverified_evidence": 1}}, result["action_validation"])
        self.assertEqual(["competition", "price"], [item["dimension"] for item in result["actions"]])
        action = result["actions"][0]
        self.assertEqual("llm", action["source"])
        self.assertEqual([competitor["id"]], action["evidence_ids"])
        self.assertEqual("act_soon", action["tradeoff"])
        self.assertIn("10", action["reason"])
        self.assertNotIn("实施效果已验证", str(result))

    def test_missing_llm_rank_factors_and_one_sided_conflict_fall_back(self):
        first = observation("inventory", "risk")
        second = observation("inventory", "counter", source="secondary", current=13)

        def finish(decision):
            decision["actions"] = [action_proposal("inventory", "verify_conflict", [first["id"]]),
                                   action_proposal("inventory", "verify_conflict", [first["id"], second["id"]],
                                                   ranking_factors={"urgency": 3})]

        result = fixture_run({"inventory": [first, second]}, model=ScriptedLLM(finish))
        self.assertEqual("conflict", result["status"])
        self.assertEqual(2, result["action_validation"]["rejected"])
        self.assertEqual({"unverified_evidence": 1, "invalid_ranking": 1}, result["action_validation"]["rejection_reasons"])
        self.assertEqual("fallback", result["actions"][0]["source"])
        self.assertEqual([first["id"], second["id"]], result["actions"][0]["evidence_ids"])

    def test_current_negative_evidence_overturns_prior_hypothesis(self):
        old = fixture_run({"price": [observation("price", "risk")]})
        records = {"price": [observation("price", "counter", cycle=13)],
                   "inventory": [observation("inventory", "risk", cycle=13)]}
        result = fixture_run(records, previous=[old])
        self.assertEqual("price", investigation_order(result)[0])
        self.assertEqual({"price": "overturned", "inventory": "new"},
                         {item["dimension"]: item["change"] for item in result["revisions"]})
        self.assertNotIn("12-price-primary", {item["id"] for item in result["evidence"]})

    def test_previous_support_cannot_replace_missing_current_observation(self):
        old = fixture_run({"price": [observation("price", "risk")]})
        result = fixture_run({}, previous=[old])
        self.assertEqual("insufficient", result["status"])
        self.assertEqual("insufficient", result["revisions"][0]["change"])
        self.assertEqual([], result["candidates"][0]["support"])

    def test_incomplete_previous_run_keeps_hypothesis_until_fresh_coverage(self):
        original = fixture_run({"price": [observation("price", "risk")]})
        incomplete = fixture_run({}, previous=[original], budget={"max_model_calls": 0})
        next_result = fixture_run({"price": [observation("price", "counter", cycle=13)]},
                                  previous=[{"result": original}, {"result": incomplete}])
        self.assertEqual("price", investigation_order(next_result)[0])
        self.assertEqual("overturned", next_result["revisions"][0]["change"])

    def test_unrelated_measurement_in_same_dimension_cannot_overturn_history(self):
        old = fixture_run({"price": [observation("price", "risk")]})
        current = observation("price", "counter", cycle=13)
        current["facts"]["metric"] = "different price metric"
        result = fixture_run({"price": [current]}, previous=[old])
        self.assertEqual("insufficient", result["revisions"][0]["change"])

    def test_manual_review_of_normal_row_does_not_call_it_abnormal(self):
        result = diagnose({"asin": "SIM100", "status": "normal"}, [], lambda dimension: [
            observation(dimension, "neutral")], FixtureModel(), {})
        self.assertEqual("exploratory", result["diagnosis_scope"])
        self.assertEqual("insufficient", result["status"])
        self.assertNotIn("异常", str(result))

    def test_future_observation_is_rejected_before_evidence_assessment(self):
        result = diagnose({"asin": "SIM100", "date": "2026-10-12"}, [], lambda dimension: [
            observation(dimension, "risk", cycle=13)], FixtureModel(), {})
        self.assertEqual("failed", result["status"])
        self.assertEqual([], result["evidence"])

    def test_malformed_dimension_never_dispatches_a_tool(self):
        class MalformedModel(FixtureModel):
            def complete(self, state, max_output_tokens, timeout):
                return ModelReply({"decision": "investigate", "dimension": ["price"]}, 0, 0)

        result = fixture_run({}, budget={"max_model_calls": 2}, model=MalformedModel())
        self.assertEqual("failed", result["status"])
        self.assertEqual(0, result["usage"]["tool_calls"])

    def test_hard_tool_and_model_limits_and_duplicate_protection(self):
        class RepeatedModel(FixtureModel):
            def complete(self, state, max_output_tokens, timeout):
                return ModelReply({"decision": "investigate", "dimension": "price"}, 0, 0)

        capped = fixture_run({}, budget={"max_tool_calls": 12, "max_model_calls": 12})
        self.assertEqual(5, len(set(investigation_order(capped))))
        self.assertEqual(5, capped["usage"]["tool_calls"])
        restricted = fixture_run({}, budget={"max_tool_calls": 2})
        self.assertEqual("limited", restricted["status"])
        self.assertEqual(2, restricted["usage"]["tool_calls"])
        repeated = fixture_run({}, budget={"max_model_calls": 3}, model=RepeatedModel())
        self.assertEqual(3, repeated["usage"]["model_calls"])
        self.assertEqual(["price"], investigation_order(repeated))
        self.assertEqual("limited", repeated["status"])

    def test_cost_preflight_rejects_call_before_every_request(self):
        class PaidModel(FixtureModel):
            def quote(self, state, max_output_tokens):
                return Quote(2, 3, Decimal(1000), Decimal(1000))

            def complete(self, state, max_output_tokens, timeout):
                return ModelReply({"decision": "investigate", "dimension": "price"}, 1, 2)

        low = fixture_run({}, budget={"max_cost_usd": 0.004}, model=PaidModel())
        self.assertEqual("limited", low["status"])
        self.assertEqual(0, low["usage"]["model_calls"])
        partial = fixture_run({}, budget={"max_cost_usd": 0.007}, model=PaidModel())
        self.assertEqual(1, partial["usage"]["model_calls"])
        self.assertEqual(Decimal("0.003"), Decimal(str(partial["usage"]["cost_usd"])))

    def test_unknown_usage_is_charged_at_reserved_amount(self):
        class UnmeteredModel(FixtureModel):
            def quote(self, state, max_output_tokens):
                return Quote(2, 3, Decimal(1000), Decimal(1000))

            def complete(self, state, max_output_tokens, timeout):
                return ModelReply({"decision": "investigate", "dimension": "price"})

        result = fixture_run({}, budget={"max_cost_usd": 0.007}, model=UnmeteredModel())
        self.assertEqual(1, result["usage"]["model_calls"])
        self.assertEqual(0.005, result["usage"]["cost_usd"])
        self.assertTrue(result["usage"]["missing_provider_usage"])

    def test_wall_time_limits_a_blocking_tool_and_model(self):
        class SlowModel(FixtureModel):
            def complete(self, state, max_output_tokens, timeout):
                time.sleep(0.5)
                return super().complete(state, max_output_tokens, timeout)

        def slow_tool(dimension):
            time.sleep(0.5)
            return []

        start = time.monotonic()
        model_result = fixture_run({}, model=SlowModel(), budget={"max_seconds": 0.04})
        tool_result = diagnose({"asin": "SIM100"}, [], slow_tool, FixtureModel(), {"max_seconds": 0.04})
        self.assertLess(time.monotonic() - start, 0.4)
        self.assertEqual(("limited", 0), (model_result["status"], model_result["usage"]["tool_calls"]))
        self.assertEqual(("limited", 1), (tool_result["status"], tool_result["usage"]["tool_calls"]))

    def test_preserves_partial_evidence_when_tool_fails(self):
        def fetch(dimension):
            if dimension == "price":
                return [observation("price", "risk")]
            if dimension == "inventory":
                raise RuntimeError("private tool implementation error")
            return [observation(dimension, "neutral")]

        events = []
        result = diagnose({"asin": "SIM100"}, [], fetch, FixtureModel(), {}, on_event=events.append)
        self.assertEqual("partial", result["status"])
        self.assertEqual(events, result["trace"])
        self.assertNotIn("private tool implementation error", json.dumps(result))


class TransportTest(unittest.TestCase):
    def test_real_http_adapter_serialization_with_mocked_transport(self):
        model = CompatibleModel("configured-model", "sample-key", "https://provider.example/v1",
                                input_usd_per_million=1, output_usd_per_million=2)
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = json.dumps({"choices": [{"message": {"content": json.dumps({
            "decision": "finish", "candidates": [], "open_questions": []})}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 12}}).encode()
        with patch("app.engine.build_opener") as make_opener:
            make_opener.return_value.open.return_value = response
            result = fixture_run({}, model=model, budget={"max_model_calls": 1})
        request = make_opener.return_value.open.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual("https://provider.example/v1/chat/completions", request.full_url)
        self.assertEqual("Bearer sample-key", request.get_header("Authorization"))
        self.assertEqual("configured-model", payload["model"])
        self.assertEqual(700, payload["max_completion_tokens"])
        self.assertEqual("llm", result["model_mode"])
        self.assertEqual(0.000124, result["usage"]["cost_usd"])
        self.assertNotIn("sample-key", json.dumps(result))

    def test_http_failure_has_no_implicit_fixture_and_does_not_log_body(self):
        model = CompatibleModel("configured-model", "sample-key", "https://provider.example/v1",
                                input_usd_per_million=1, output_usd_per_million=2)
        with patch("app.engine.build_opener") as make_opener:
            make_opener.return_value.open.side_effect = HTTPError("https://provider.example/v1", 403,
                                                                 "sample-key", {}, None)
            result = fixture_run({}, model=model)
        self.assertEqual(("llm", "failed"), (result["model_mode"], result["status"]))
        self.assertIn("403", result["stop_reason"])
        self.assertNotIn("sample-key", json.dumps(result))


if __name__ == "__main__":
    unittest.main()
