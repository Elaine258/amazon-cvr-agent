import json
import unittest
from copy import deepcopy
from decimal import Decimal
from io import BytesIO
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError

from app.engine import DIMENSIONS, CompatibleModel, DeadlineExceeded, ModelError, ModelReply, Quote, diagnose


SECRET = "sk-" + "protocol-test-secret-69af0e70a21b"
BASE_URL = "https://private-provider.example/v1"
MODEL = "qwen4-max"
MESSAGES = [{"role": "user", "content": "Return a JSON object."}]
FINISH = {"decision": "finish", "candidates": [], "open_questions": [], "actions": [],
          "stop": {"deferred": []}, "partial": False}


def envelope(content, finish_reason="stop"):
    return {
        "model": MODEL,
        "choices": [{"message": {"content": content}, "finish_reason": finish_reason}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13},
    }


class ModelProtocolTest(unittest.TestCase):
    def setUp(self):
        self.model = CompatibleModel(MODEL, SECRET, BASE_URL, input_usd_per_million=1,
                                     output_usd_per_million=2, enable_thinking=False)
        self.transport = self.enterContext(patch("app.engine.build_opener")).return_value.open
        self.response = MagicMock()
        self.response.__enter__.return_value = self.response
        self.response.status = 200
        self.response.getcode.return_value = 200
        self.transport.return_value = self.response

    def answer(self, value):
        self.response.read.return_value = json.dumps(value).encode("utf-8")

    def require_error(self, kind, *, agent=False):
        with self.assertRaises(ModelError) as observed:
            if agent:
                self.model.complete({"available_dimensions": ["price"]}, 64, 1)
            else:
                self.model.complete_messages(MESSAGES, 64, 1)
        error = observed.exception
        self.assertEqual(kind, error.kind)
        rendered = json.dumps(error.metadata, ensure_ascii=False) + str(error)
        self.assertNotIn(SECRET, rendered)
        self.assertNotIn("private-provider.example", rendered)
        return error

    def test_generic_json_and_agent_decision_have_distinct_contracts(self):
        self.answer(envelope('{"ok":true}'))
        reply = self.model.complete_messages(MESSAGES, 64, 1)
        self.assertEqual({"ok": True}, reply.decision)
        self.require_error("json_schema", agent=True)
        self.answer(envelope(json.dumps(FINISH)))
        self.assertEqual(FINISH, self.model.complete({}, 64, 1).decision)

    def test_only_qwen4_max_agent_requests_strict_object_schema(self):
        self.answer(envelope(json.dumps(FINISH)))
        reply = self.model.complete({}, 64, 1)
        self.assertEqual(FINISH, reply.decision)
        self.assertIs(reply.metadata["compact_output"], True)
        payload = json.loads(self.transport.call_args.args[0].data)
        self.assertEqual(64, payload["max_completion_tokens"])
        self.assertIs(payload["enable_thinking"], False)
        self.assertIn("紧凑", payload["messages"][0]["content"])
        self.assertGreater(self.model.quote({}, 64).input_bound, self.model.quote_messages(payload["messages"], 64).input_bound)
        response_format = payload["response_format"]
        self.assertEqual("json_schema", response_format["type"])
        self.assertIs(response_format["json_schema"]["strict"], True)
        schema = response_format["json_schema"]["schema"]
        self.assertEqual("object", schema["type"])
        self.assertIn("decision", schema["required"])
        self.assertIn("dimension", schema["then"]["required"])
        self.assertEqual({"candidates", "open_questions"}, set(schema["else"]["required"]))

        other = CompatibleModel("another-model", SECRET, BASE_URL, input_usd_per_million=1,
                                output_usd_per_million=2, enable_thinking=False)
        for name, call in (("generic probe", lambda: self.model.complete_messages(MESSAGES, 64, 1)),
                           ("another model's agent", lambda: other.complete({}, 64, 1))):
            with self.subTest(name=name):
                self.assertEqual(FINISH, call().decision)
                payload = json.loads(self.transport.call_args.args[0].data)
                self.assertEqual({"type": "json_object"}, payload["response_format"])
                self.assertEqual(64, payload["max_completion_tokens"])
                self.assertIs(payload["enable_thinking"], False)

        self.answer(envelope(json.dumps([FINISH])))
        error = self.require_error("json_schema", agent=True)
        self.assertEqual("$", error.metadata["schema_path"])

    def test_empty_response_content_and_missing_provider_fields_are_distinguished(self):
        for content in (None, "", " \r\n\t"):
            with self.subTest(content=content):
                self.answer(envelope(content))
                self.require_error("empty_content")
        for response in ({}, {"choices": []}, {"choices": [{"message": {}}]}):
            with self.subTest(response=response):
                self.answer(response)
                self.require_error("response_structure")
        self.response.read.return_value = b"not an API JSON envelope"
        self.require_error("response_structure")

    def test_invalid_json_is_not_classified_as_truncation_without_provider_evidence(self):
        self.answer(envelope('{"decision":', finish_reason="stop"))
        error = self.require_error("json_syntax", agent=True)
        self.assertIsInstance(error.metadata["json_error_position"], int)
        self.assertEqual("stop", error.metadata["finish_reason"])

        self.answer(envelope('{"decision":', finish_reason="length"))
        error = self.require_error("output_truncated", agent=True)
        self.assertEqual("length", error.metadata["finish_reason"])

    def test_duplicate_json_keys_and_nonfinite_numbers_are_rejected(self):
        for content in ('{"ok":true,"ok":false}', '{"n":NaN}', '{"n":Infinity}', '{"n":1e9999}'):
            with self.subTest(content=content):
                self.answer(envelope(content))
                self.require_error("json_syntax")

    def test_required_decision_fields_and_claim_structure_are_checked(self):
        for decision in (
            {"decision": "investigate"},
            {"decision": "investigate", "dimension": ["price"]},
            {"decision": "finish", "candidates": []},
            {**FINISH, "candidates": [{"dimension": "price", "claims": [{"evidence_id": "price-current"}]}]},
        ):
            with self.subTest(decision=decision):
                self.answer(envelope(json.dumps(decision)))
                self.require_error("json_schema", agent=True)

    def test_http_network_and_timeout_failures_keep_distinct_categories(self):
        response_body = BytesIO(json.dumps({"message": f"{SECRET} {BASE_URL}"}).encode())
        self.transport.side_effect = HTTPError(BASE_URL, 403, SECRET, {}, response_body)
        error = self.require_error("http_error")
        self.assertEqual(403, error.http_status)
        self.assertFalse(error.retryable)

        self.transport.side_effect = URLError(f"cannot reach {BASE_URL}")
        self.require_error("connection_error")
        self.transport.side_effect = URLError(TimeoutError(SECRET))
        self.require_error("request_timeout")

        self.transport.side_effect = None
        self.response.read.side_effect = TimeoutError(SECRET)
        self.require_error("request_timeout")

    def test_response_error_telemetry_is_bounded_and_redacted(self):
        unrelated_token = "sk-" + "unknown-provider-credential-a1b2c3d4"
        arbitrary_content = f'{{"detail":"{unrelated_token} person@example.invalid {"x" * 3000}" INVALID}}'
        self.answer(envelope(arbitrary_content))
        error = self.require_error("json_syntax")
        metadata = error.metadata
        self.assertEqual(
            (MODEL, MODEL, "stop", len(arbitrary_content), 64, 10, 3, 13),
            tuple(metadata[field] for field in ("request_model", "response_model", "finish_reason", "content_length",
                                                "max_completion_tokens", "input_tokens", "output_tokens", "total_tokens")),
        )
        self.assertGreaterEqual(metadata["elapsed_seconds"], 0)
        self.assertIsInstance(metadata["json_error_position"], int)
        preview = metadata["response_preview"]
        self.assertIsInstance(preview, str)
        self.assertTrue(preview)
        self.assertLessEqual(len(preview), 512)
        self.assertNotIn(unrelated_token, preview)
        self.assertNotIn("person@example.invalid", preview)

    def test_echoed_credential_is_not_returned_as_a_valid_decision(self):
        self.answer(envelope(json.dumps({"detail": SECRET})))
        self.require_error("model_protocol")

    def test_noncompletion_finish_reason_is_a_protocol_error(self):
        self.answer(envelope('{"ok":true}', finish_reason="content_filter"))
        error = self.require_error("model_protocol")
        self.assertEqual("content_filter", error.metadata["finish_reason"])

    def test_transport_error_telemetry_reaches_diagnosis_trace(self):
        bad_json = '{"detail":"someone@example.invalid" INVALID}'
        self.answer(envelope(bad_json))
        result = diagnose({"asin": "SIM100"}, [], lambda dimension: [], self.model, {"max_model_calls": 1})
        error = next(event["payload"] for event in result["trace"] if event["type"] == "model_error")
        self.assertEqual("json_syntax", error["error_type"])
        self.assertEqual("initial_plan", error["stage"])
        self.assertEqual((MODEL, MODEL, "stop", len(bad_json)),
                         tuple(error[field] for field in ("request_model", "response_model", "finish_reason",
                                                           "content_length")))
        self.assertNotIn("someone@example.invalid", json.dumps(result, ensure_ascii=False))


def recoverable_error(kind="json_syntax", metadata=None):
    return ModelError("响应存在协议错误。", kind=kind, retryable=True, metadata=metadata)


def investigate(dimension):
    return ModelReply({"decision": "investigate", "dimension": dimension}, 1, 1)


class ScriptedModel:
    mode = "llm"
    name = MODEL

    def __init__(self, *steps):
        self.steps = iter(steps)
        self.states = []

    def quote(self, state, max_output_tokens):
        return Quote(10, 2, Decimal(1000), Decimal(1000))

    def complete(self, state, max_output_tokens, timeout):
        self.states.append(deepcopy(state))
        next_step = next(self.steps)
        if isinstance(next_step, Exception):
            raise next_step
        return next_step


class ModelRetryTest(unittest.TestCase):
    def run_diagnosis(self, model, **budget):
        tools = []

        def fetch(dimension):
            tools.append(dimension)
            if dimension == "price":
                return [{"id": "price-current", "source": "fixture", "observed_at": "2026-10-12",
                         "summary": "Comparable price", "comparable": True,
                         "facts": {"signal": "risk", "metric": "effective_price_usd", "current": 34,
                                   "reference": 26}}]
            return [{"id": f"{dimension}-current", "source": "fixture", "observed_at": "2026-10-12",
                     "summary": "Comparable neutral observation", "comparable": True,
                     "facts": {"signal": "neutral", "metric": f"{dimension}_neutral", "current": 10,
                               "reference": 10}}]

        result = diagnose({"asin": "SIM100", "cycle": 12, "date": "2026-10-12"}, [], fetch, model, budget)
        return result, tools

    def events(self, result, name):
        return [event for event in result["trace"] if event["type"] == name]

    def test_recovery_uses_existing_evidence_and_does_not_repeat_tools(self):
        claim = {"evidence_id": "price-current", "metric": "effective_price_usd", "current": 34,
                 "reference": 26, "comparison": "higher", "signal": "risk"}
        finish = ModelReply({**FINISH, "candidates": [{"dimension": "price", "claims": [claim]}]}, 1, 1)
        model = ScriptedModel(investigate("price"), recoverable_error(),
                             *(investigate(dimension) for dimension in DIMENSIONS if dimension != "price"), finish)

        result, tools = self.run_diagnosis(model, max_model_calls=7, max_tool_calls=5, max_cost_usd=0.10)

        self.assertEqual("completed", result["status"])
        self.assertEqual(list(DIMENSIONS), tools)
        self.assertEqual(7, result["usage"]["model_calls"])
        self.assertEqual(7, len(self.events(result, "model_request")))
        self.assertEqual(1, len(self.events(result, "model_retry")))
        self.assertEqual("json_syntax", self.events(result, "model_error")[0]["payload"]["error_type"])
        for field in ("queried", "available_dimensions", "evidence"):
            self.assertEqual(model.states[1][field], model.states[2][field])
        self.assertEqual(["price"], model.states[2]["queried"])
        self.assertEqual("price-current", result["candidates"][0]["support"][0]["id"])
        self.assertEqual(5, result["usage"]["tool_calls"])
        self.assertLessEqual(result["usage"]["cost_usd"], 0.10)

    def test_second_error_ends_the_attempt_and_keeps_partial_evidence(self):
        model = ScriptedModel(investigate("price"), recoverable_error(), recoverable_error("empty_content"),
                             investigate("inventory"))

        result, tools = self.run_diagnosis(model)

        self.assertIn(result["status"], ("failed", "partial"))
        self.assertEqual("llm", result["model_mode"])
        self.assertEqual(["price"], tools)
        self.assertEqual(["price-current"], [item["id"] for item in result["evidence"]])
        self.assertEqual(3, len(model.states))
        self.assertEqual(1, len(self.events(result, "model_retry")))
        self.assertEqual(["json_syntax", "empty_content"],
                         [event["payload"]["error_type"] for event in self.events(result, "model_error")])

    def test_retry_cannot_run_a_previously_dispatched_dimension(self):
        model = ScriptedModel(recoverable_error(), investigate("price"), recoverable_error("empty_content"),
                             investigate("price"), investigate("inventory"), ModelReply(FINISH, 1, 1))
        result, tools = self.run_diagnosis(model, max_tool_calls=2, max_model_calls=6)

        self.assertEqual(["price", "inventory"], tools)
        self.assertEqual(2, result["usage"]["tool_calls"])
        self.assertEqual(6, result["usage"]["model_calls"])
        self.assertEqual(2, len(self.events(result, "model_retry")))

    def test_authentication_failure_does_not_retry(self):
        model = ScriptedModel(ModelError("HTTP 403", kind="http_error", http_status=403, retryable=False),
                             investigate("price"))
        result, tools = self.run_diagnosis(model)
        self.assertEqual("failed", result["status"])
        self.assertEqual([], tools)
        self.assertEqual(1, len(model.states))
        self.assertEqual([], self.events(result, "model_retry"))

    def test_retry_respects_call_and_cost_limits(self):
        for budget in ({"max_model_calls": 1}, {"max_cost_usd": 0.02}):
            with self.subTest(budget=budget):
                model = ScriptedModel(recoverable_error(), investigate("price"))
                result, tools = self.run_diagnosis(model, **budget)
                self.assertIn(result["status"], ("failed", "limited"))
                self.assertEqual([], tools)
                self.assertEqual(1, len(model.states))
                self.assertEqual(1, result["usage"]["model_calls"])
                self.assertAlmostEqual(0.012, result["usage"]["cost_usd"])

    def test_retry_can_use_reported_usage_from_the_rejected_response(self):
        model = ScriptedModel(recoverable_error(metadata={"input_tokens": 1, "output_tokens": 1, "total_tokens": 2}),
                             ModelReply(FINISH, 1, 1))
        result, _ = self.run_diagnosis(model, max_model_calls=2, max_cost_usd=0.015)
        self.assertEqual(2, result["usage"]["model_calls"])
        self.assertEqual(2, result["usage"]["input_tokens"])
        self.assertEqual(2, result["usage"]["output_tokens"])
        self.assertAlmostEqual(0.004, result["usage"]["cost_usd"])

    def test_hard_deadline_expiration_cannot_dispatch_a_retry(self):
        model = ScriptedModel(recoverable_error("request_timeout"), investigate("price"))
        now = [0]

        def hit_deadline(deadline, operation):
            now[0] = deadline
            raise DeadlineExceeded

        with patch("app.engine.time.monotonic", side_effect=lambda: now[0]), \
                patch("app.engine.run_before", side_effect=hit_deadline) as dispatch:
            result, tools = self.run_diagnosis(model, max_seconds=30)

        self.assertEqual(1, dispatch.call_count)
        self.assertEqual("limited", result["status"])
        self.assertEqual([], tools)
        self.assertEqual(1, result["usage"]["model_calls"])
        self.assertEqual("request_timeout", self.events(result, "model_error")[0]["payload"]["error_type"])


if __name__ == "__main__":
    unittest.main()
