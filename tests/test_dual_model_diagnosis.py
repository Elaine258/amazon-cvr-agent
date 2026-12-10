import unittest
from unittest.mock import Mock

from app import engine, simulation
from app.config import DEFAULTS
from app.vision import VisionModel


ASIN = "SIM0000002"
VISION_REQUEST = {"decision": "investigate", "dimension": "content", "basis": "compare_main_images"}
FINISH = {"decision": "finish", "candidates": [], "open_questions": [], "visual_review": "review_main_image"}


class MainModel:
    name = "qwen4-max"
    mode = "llm"

    def __init__(self, decisions):
        self.decisions = iter(decisions)
        self.context = []

    def quote(self, state, limit):
        return engine.Quote(1000, limit)

    def complete(self, state, output_limit, timeout):
        self.context.append(state)
        return engine.ModelReply(next(self.decisions), 50, 10, model=self.name, total_tokens=60)


class DualModelTest(unittest.TestCase):
    def configure(self, decisions, *, settings=None, asin=ASIN, missing=False, observation=None, error=None):
        model = MainModel(decisions)
        tool = VisionModel("qwen3.8-flash", "fixture-key", "https://provider.invalid/v1", timeout=8,
                           max_output_tokens=320, input_usd_per_million=.12, output_usd_per_million=.39)
        observation = observation or {"visual_changes": "放大裁切", "visual_issues": "主体不完整", "suggestions": "复核构图"}
        tool.compare = Mock(side_effect=error, return_value=engine.ModelReply(
            observation, 600, 60, model=tool.name, finish_reason="stop", total_tokens=660))
        if missing:
            tool.pair = Mock(return_value=tool.pair("SIM0000007", 12))
        anomaly = {**simulation.series(42, 12)[asin], "status": "anomaly"}
        result = engine.diagnose(
            anomaly, [], lambda dimension: simulation.evidence(42, asin, 12, dimension), model,
            DEFAULTS | (settings or {}), vision=tool,
        )
        return result, model, tool

    @staticmethod
    def investigate(dimension):
        return {"decision": "investigate", "dimension": dimension}

    def test_vision_is_opt_in_nested_single_call_and_counts_toward_both_limits(self):
        result, main, tool = self.configure([
            self.investigate("content"), VISION_REQUEST, self.investigate("price"), self.investigate("inventory"),
            self.investigate("reputation"), FINISH,
        ])
        tool.compare.assert_called_once()
        self.assertEqual([False, True, False], [call["vision"]["available"] for call in main.context[:3]])
        self.assertEqual("主体不完整", main.context[2]["vision"]["observation"]["visual_issues"])
        self.assertEqual("review_main_image", result["visual"]["review"]["assessment"])
        self.assertEqual("not_established", result["causal_status"])
        self.assertEqual(7, result["usage"]["model_calls"])
        self.assertEqual(5, result["usage"]["tool_calls"])
        self.assertEqual(1, result["usage"]["models"]["vision"]["calls"])
        self.assertEqual(6, result["usage"]["models"]["primary"]["calls"])
        self.assertEqual(4, len(result["evidence"]))
        self.assertNotIn("competition", result["stop_validation"]["covered"])

    def test_missing_and_narrow_budget_never_send_visual_request(self):
        for missing, code in ((True, "missing"), (False, "budget")):
            with self.subTest(code=code):
                result, _, tool = self.configure(
                    [self.investigate("content"), VISION_REQUEST, FINISH],
                    settings={"max_tool_calls": 1, "max_model_calls": 3}, missing=missing,
                )
                tool.compare.assert_not_called()
                self.assertEqual(code, result["visual"]["reason_code"])
                self.assertEqual("unavailable", result["visual"]["status"])
                self.assertEqual(["content"], [row["dimension"] for row in result["evidence"]])

    def test_provider_failure_keeps_operating_evidence_and_resumes_main(self):
        result, main, tool = self.configure([
            self.investigate("content"), VISION_REQUEST, self.investigate("price"), FINISH,
        ], settings={"max_tool_calls": 3}, error=engine.ModelError("视觉接口错误", kind="http_error", http_status=503))
        tool.compare.assert_called_once()
        self.assertEqual(4, len(main.context))
        self.assertEqual("http_error", result["visual"]["reason_code"])
        self.assertEqual({"content", "price"}, {row["dimension"] for row in result["evidence"]})
        self.assertGreater(result["usage"]["models"]["vision"]["cost_usd"], 0)
        self.assertTrue(result["usage"]["missing_provider_usage"])
        self.assertTrue(any(event["type"] == "model_error" and event["payload"]["http_status"] == 503
                            for event in result["trace"]))

    def test_no_visible_issue_cannot_support_a_problem_review(self):
        result, _, _ = self.configure([
            self.investigate("content"), VISION_REQUEST, self.investigate("price"), FINISH,
        ], settings={"max_tool_calls": 3}, observation={
            "visual_changes": "只换了背景。", "visual_issues": "无明显视觉问题。", "suggestions": "无需调整。",
        })
        self.assertIsNone(result["visual"]["review"])
        self.assertTrue(any(event["type"] == "vision_review_rejected" for event in result["trace"]))

    def test_each_visual_class_accepts_only_its_matching_main_model_review(self):
        assessments = {
            "review_main_image": "有明显视觉问题：主体被遮挡。",
            "no_obvious_issue": "无明显视觉问题：主体完整。",
            "uncertain": "无法判断：当前文件是占位图。",
        }
        for expected, issues in assessments.items():
            for proposed in assessments:
                with self.subTest(expected=expected, proposed=proposed):
                    finish = {**FINISH, "visual_review": proposed}
                    result, main, _ = self.configure([
                        self.investigate("content"), VISION_REQUEST, self.investigate("price"), finish,
                    ], settings={"max_tool_calls": 3}, observation={
                        "visual_changes": "主图已更换。", "visual_issues": issues, "suggestions": "立即重做主图。",
                    })
                    self.assertEqual(expected, main.context[2]["vision"]["observation_assessment"])
                    self.assertEqual(expected, result["visual"]["observation_assessment"])
                    self.assertEqual(proposed if proposed == expected else None,
                                     (result["visual"]["review"] or {}).get("assessment"))
                    self.assertEqual("not_established", result["causal_status"])
                    if expected != "review_main_image":
                        self.assertNotIn("立即重做主图", result["visual"]["observation"]["suggestions"])
                    event = "vision_review" if proposed == expected else "vision_review_rejected"
                    self.assertTrue(any(entry["type"] == event for entry in result["trace"]))

    def test_missing_main_review_keeps_observation_without_inventing_synthesis(self):
        finish = {key: value for key, value in FINISH.items() if key != "visual_review"}
        result, _, _ = self.configure([
            self.investigate("content"), VISION_REQUEST, self.investigate("price"), finish,
        ], settings={"max_tool_calls": 3})
        self.assertTrue(result["visual"]["observation"])
        self.assertIsNone(result["visual"]["review"])
        self.assertTrue(any(entry["type"] == "vision_review_missing" for entry in result["trace"]))
