import json
import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from app.engine import CompatibleModel
from app.llm_debug import sanitize
from app.server import WorkbenchServer
from app.service import Workbench


class DebugTests(unittest.TestCase):
    def test_debug_does_not_add_requests_and_records_protocol_and_business_results(self):
        raw = [
            '{"decision":"investigate"}',
            '{ "decision": "investigate", "dimension": "price" }',
            '{"decision":"finish","candidates":[],"open_questions":[]}',
        ]
        model = CompatibleModel("qwen4-max", "debug-test-credential", "https://provider.invalid/v1",
                                input_usd_per_million=1, output_usd_per_million=2, enable_thinking=False)
        with TemporaryDirectory(dir=Path.cwd()) as folder:
            root = Path(folder)
            counts = []
            for enabled in (False, True):
                workbench = Workbench(root / f"{enabled}.sqlite3", model, llm_debug=enabled,
                                      debug_dir=root / "debug")
                workbench.change_settings({"auto_limit": 0, "max_tool_calls": 1})

                def reply(content):
                    response = MagicMock()
                    response.__enter__.return_value = response
                    response.read.return_value = json.dumps({
                        "model": model.name, "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
                        "usage": {"prompt_tokens": 12, "completion_tokens": 5, "total_tokens": 17},
                    }).encode()
                    return response

                with patch("app.engine.build_opener") as opener:
                    transport = opener.return_value.open
                    transport.side_effect = [reply(content) for content in raw]
                    workbench.submit("manual", "SIM0000001")
                    deadline = time.monotonic() + 4
                    while (state := workbench.state())["active_job"] and time.monotonic() < deadline:
                        time.sleep(0.01)
                    self.assertIsNone(state["active_job"])
                    counts.append(transport.call_count)
                    report = state["history"][0]
                    self.assertEqual(enabled, state["llm_debug_enabled"])
                    self.assertEqual(enabled, report.get("debug_available", False))
                    self.assertNotIn("raw_response", json.dumps(state))
                    if not enabled:
                        self.assertFalse((root / "debug").exists())
                        with self.assertRaises(LookupError):
                            workbench.read_debug(report["id"])
                        continue
                    database = workbench.store.path
                    record = json.loads(workbench.read_debug(report["id"]))
                    rounds = record["rounds"]
                    self.assertEqual(raw, [entry["raw_response"] for entry in rounds])
                    self.assertEqual("$.dimension", rounds[0]["validation"]["schema"]["schema_path"])
                    self.assertEqual({"decision": "investigate"}, rounds[0]["parsed_response"])
                    self.assertEqual(1, rounds[1]["retry_of"])
                    self.assertEqual("price", rounds[1]["executed_decision"]["dimension"])
                    self.assertTrue(rounds[1]["tool_evidence"]["records"])
                    self.assertEqual("finish", rounds[2]["executed_decision"]["decision"])
                    self.assertEqual("stop", rounds[2]["usage"]["finish_reason"])
                    self.assertEqual(17, rounds[2]["usage"]["total_tokens"])
                    self.assertAlmostEqual(0.000022, rounds[2]["usage"]["accounted_cost_usd"])
                    for entry, call in zip(rounds, transport.call_args_list, strict=True):
                        self.assertEqual(json.loads(call.args[0].data)["messages"], entry["messages"])
                    self.assertEqual(report["status"], record["final_report"]["status"])
            self.assertEqual([3, 3], counts)
            reopened = Workbench(database, model, llm_debug=False, debug_dir=root / "debug")
            self.assertEqual(report["status"], reopened.state()["history"][0]["status"])
            with self.assertRaises(LookupError):
                reopened.read_debug(report["id"])

    def test_debug_download_is_local_and_returns_attachment(self):
        workbench = MagicMock()
        workbench.read_debug.return_value = b'{"rounds":[]}'
        with WorkbenchServer(0, workbench) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/api/diagnoses/2/debug"
                opener = build_opener(ProxyHandler({}))
                with opener.open(url, timeout=3) as response:
                    self.assertEqual({"rounds": []}, json.load(response))
                    self.assertEqual("no-store", response.headers["Cache-Control"])
                    self.assertNotIn("Content-Disposition", response.headers)
                with opener.open(url + "?download=1", timeout=3) as response:
                    self.assertIn('attachment; filename="diagnosis-2-llm-debug.json"', response.headers["Content-Disposition"])
                with self.assertRaises(HTTPError) as ctx:
                    opener.open(Request(url, headers={"Sec-Fetch-Site": "cross-site"}), timeout=3)
                self.assertEqual(403, ctx.exception.code)
                workbench.read_debug.side_effect = LookupError("当前未启用 LLM 调试。")
                with self.assertRaises(HTTPError) as ctx:
                    opener.open(url, timeout=3)
                self.assertEqual(404, ctx.exception.code)
            finally:
                server.shutdown()
                worker.join(timeout=3)

    def test_credentials_and_authorization_values_are_redacted_in_all_layers(self):
        private = ("debug-local-credential", "private.example")
        raw = '{"Authorization":"Bearer embedded-secret-value","api_key":"debug-local-credential","context":"ok"}'
        value = sanitize({"raw": raw, "parsed": json.loads(raw), "source": "private.example",
                          "escaped": r"debug\u002dlocal-credential"}, private)
        text = json.dumps(value)
        for secret in ("embedded-secret-value", *private):
            self.assertNotIn(secret, text)
        self.assertEqual("[REDACTED]", value["escaped"])
        self.assertEqual("ok", json.loads(value["raw"])["context"])


if __name__ == "__main__":
    unittest.main()
