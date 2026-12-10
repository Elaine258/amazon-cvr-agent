import json
import unittest
from unittest.mock import patch

from app.engine import CompatibleModel, ModelError, claim_for_evidence, diagnose
from test_engine import observation


FINISH = {"decision": "finish", "candidates": [], "open_questions": []}


def reply(decision):
    return json.dumps({
        "model": "qwen4-max",
        "choices": [{
            "message": {"content": json.dumps(decision)},
            "finish_reason": "stop",
        }],
        "usage": {"prompt_tokens": 40, "completion_tokens": 20, "total_tokens": 60},
    }).encode()


class StopContractTest(unittest.TestCase):
    def setUp(self):
        self.model = CompatibleModel("qwen4-max", "mock-stop-contract-credential", "https://provider.invalid/v1",
                                     input_usd_per_million=1, output_usd_per_million=2, enable_thinking=False)
        opener = self.enterContext(patch("app.engine.build_opener"))
        self.transport = opener.return_value.open
        self.read = self.transport.return_value.__enter__.return_value.read

    def test_prompt_and_strict_schema_do_not_request_proofs(self):
        self.read.return_value = reply(FINISH)
        for state in ({}, {"vision": {"status": "unavailable"}}):
            with self.subTest(state=state):
                self.assertEqual(FINISH, self.model.complete(state, 256, 1).decision)
                payload = json.loads(self.transport.call_args.args[0].data)
                schema = payload["response_format"]["json_schema"]
                self.assertTrue(schema["strict"])
                self.assertNotIn("stop", schema["schema"]["else"]["required"])
                self.assertNotIn("proof_id", json.dumps(schema))
                system = payload["messages"][0]["content"]
                self.assertIn("结束时省略 stop", system)
                self.assertNotIn('"proof_id"', system)
                self.assertNotIn('"deferred"', system)

    def test_legacy_stop_object_has_no_proof_shape_requirement(self):
        for item in ({}, {"proof_id": ""}, {"proof_id": 17}):
            with self.subTest(item=item):
                decision = FINISH | {"stop": {"deferred": [{"dimension": "reputation", **item}]}}
                self.read.return_value = reply(decision)
                self.assertEqual(decision, self.model.complete({}, 256, 1).decision)
        for decision, path in (
            (FINISH | {"stop": []}, "$.stop"),
            (FINISH | {"candidates": [{"dimension": "inventory", "claims": [{}]}]}, "$.candidates[0].claims[0].evidence_id"),
        ):
            with self.subTest(path=path):
                self.read.return_value = reply(decision)
                with self.assertRaises(ModelError) as observed:
                    self.model.complete({}, 256, 1)
                self.assertEqual("json_schema", observed.exception.kind)
                self.assertEqual(path, observed.exception.metadata["schema_path"])

    def test_synthesis_keeps_evidence_and_only_system_issues_proofs(self):
        verified = {"id": "verified-scope", "status": "out_of_scope",
                    "source": "当期源目录", "observed_at": "2026-10-12"}
        records = {
            "price": observation("price", "neutral"),
            "content": observation("content", "risk"),
            "inventory": observation("inventory", "risk"),
        }
        candidates = [{"dimension": dimension, "claims": [claim_for_evidence(records[dimension])]}
                      for dimension in ("content", "inventory")]
        legacy_stop = {"deferred": [
            {"dimension": "reputation", "reason": "source_unavailable"},
            {"dimension": "competition", "reason": "out_of_scope", "proof_id": "fabricated"},
        ]}
        investigated = ["price", "content", "reputation", "inventory"]
        decisions = [{"decision": "investigate", "dimension": dimension} for dimension in investigated]
        decisions.append(FINISH | {"candidates": candidates, "stop": legacy_stop})
        self.read.side_effect = [reply(decision) for decision in decisions]

        def fetch(dimension):
            if dimension == "reputation":
                raise OSError("source outage during investigation")
            return [records[dimension]]

        result = diagnose({"asin": "SIM123", "cycle": 12, "date": "2026-10-12",
                           "dimension_preflight": {"competition": verified}}, [], fetch, self.model, {})
        self.assertEqual("partial", result["status"])
        self.assertEqual({"content", "inventory"}, {
            candidate["dimension"] for candidate in result["candidates"] if candidate["assessment"] == "supported"
        })
        self.assertEqual(5, result["usage"]["model_calls"])
        self.assertEqual(len(investigated), result["usage"]["tool_calls"])
        self.assertEqual("justified_early", result["stop_validation"]["state"])
        self.assertEqual(["reputation"], result["stop_validation"]["failed"])
        self.assertEqual([{"dimension": "competition", "reason": "out_of_scope", "proof_id": verified["id"],
                           "source": verified["source"], "observed_at": verified["observed_at"]}],
                         result["stop_validation"]["deferred"])
        self.assertFalse(any(event["type"] in {"model_retry", "model_error"} for event in result["trace"]))


if __name__ == "__main__":
    unittest.main()
