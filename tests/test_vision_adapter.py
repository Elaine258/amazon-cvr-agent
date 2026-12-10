import os
import unittest
from base64 import b64encode
from dataclasses import replace
from unittest.mock import patch

from app.config import load_vision
from app.engine import ModelError, ModelReply
from app.vision import (ImagePair, REQUEST_MAX_PIXELS, VisionModel, asset_path,
                        simulated_pair, upload_pair)


class VisionAdapterTest(unittest.TestCase):
    def setUp(self):
        self.vision = VisionModel("qwen3.8-flash", "dummy-vision", "https://vision.invalid/v1",
                                  timeout=8, max_output_tokens=320,
                                  input_usd_per_million=0.12, output_usd_per_million=0.39)
        self.pair = simulated_pair("SIM0000002", 12)

    def test_simulated_pairs_require_matching_main_images_and_chronological_cycles(self):
        self.assertTrue(self.pair.public()["changed"])
        self.assertTrue(simulated_pair("SIM0000005", 12).public()["changed"])
        self.assertFalse(simulated_pair("SIM0000001", 12).public()["changed"])
        self.assertEqual("missing", simulated_pair("SIM0000007", 12).public()["status"])
        for current in (replace(self.pair.current, asin="SIM0000008"),
                        replace(self.pair.current, cycle=11),
                        replace(self.pair.current, role="secondary")):
            self.assertEqual("unavailable", ImagePair(self.pair.historical, current).public()["status"])
        self.assertIsNone(asset_path("../mug-before.png"))

    def test_manual_input_checks_content_and_missing_images_before_compare(self):
        uploaded = {"data": b64encode(self.pair.current.data).decode("ascii"), "mime": "image/png"}
        pair = upload_pair(uploaded, uploaded)
        self.assertEqual("available", pair.public()["status"])
        self.assertFalse(pair.public()["changed"])
        self.assertEqual("missing", upload_pair(uploaded, None).public()["status"])
        corrupt = bytearray(self.pair.current.data)
        corrupt[-1] ^= 1
        for invalid in ({"data": b64encode(corrupt).decode("ascii")}, {"data": "not base64"},
                        {**uploaded, "mime": "image/jpeg"}, {"image_url": "https://example.test/a.png"}):
            with self.subTest(invalid=invalid.keys()), self.assertRaises(ValueError):
                upload_pair(uploaded, invalid)

    def test_compare_sends_two_images_once_and_capture_has_preview_references(self):
        content = {"visual_changes": "主体放大", "visual_issues": "主体边缘被裁切", "suggestions": "恢复完整主体构图"}
        quote = self.vision.quote(self.pair, 128)
        self.assertEqual(128, quote.output_bound)
        self.assertLess(quote.input_bound, 10_000)
        debug = {}
        with patch.object(self.vision.model, "complete_messages", return_value=ModelReply(content)) as transport:
            self.assertEqual(content, self.vision.compare(self.pair, 128, 3, debug=debug).decision)
        transport.assert_called_once()
        messages, output_limit, timeout = transport.call_args.args
        expected_images = (self.pair.historical, self.pair.current)
        self.assertEqual((128, 3), (output_limit, timeout))
        images = [part for part in messages[1]["content"] if part["type"] == "image_url"]
        debug_parts = transport.call_args.kwargs["debug_messages"][1]["content"]
        previews = [part["image_url"]["url"] for part in debug_parts if part["type"] == "image_url"]
        self.assertEqual([image.preview_url for image in expected_images], previews)
        for image, item in zip(expected_images, images, strict=True):
            self.assertEqual(REQUEST_MAX_PIXELS, item["max_pixels"])
            self.assertEqual(f"data:image/png;base64,{b64encode(image.data).decode('ascii')}", item["image_url"]["url"])
        self.assertNotIn("base64", repr(debug_parts))

    def test_visual_shape_preserves_provider_usage_on_error_and_does_not_retry(self):
        reply = ModelReply({"visual_changes": "观察差异", "visual_issues": [], "suggestions": "无法判断"},
                           metadata={"total_tokens": 470, "finish_reason": "stop"})
        with patch.object(self.vision.model, "complete_messages", return_value=reply) as transport:
            with self.assertRaises(ModelError) as captured:
                self.vision.compare(self.pair, 320, 15)
        transport.assert_called_once()
        error = captured.exception
        self.assertEqual(("json_schema", "$.visual_issues", 470),
                         (error.kind, error.metadata["schema_path"], error.metadata["total_tokens"]))
        self.assertFalse(error.retryable)

    def test_vision_configuration_defaults_off_and_does_not_forward_key_to_another_endpoint(self):
        base = {"LLM_API_KEY": "dummy-main", "LLM_BASE_URL": "https://main.invalid/v1",
                "VISION_INPUT_USD_PER_MILLION": "0.12", "VISION_OUTPUT_USD_PER_MILLION": "0.39"}
        with patch.dict(os.environ, base, clear=True):
            self.assertEqual((None, None), load_vision())
            os.environ["VISION_ENABLED"] = "true"
            vision, error = load_vision()
            self.assertIsNone(error)
            self.assertEqual("qwen3.8-flash", vision.name)
            os.environ["VISION_BASE_URL"] = "https://vision.invalid/v1"
            vision, error = load_vision()
            self.assertIsNone(vision)
            self.assertIn("VISION_API_KEY", error)
            os.environ["VISION_API_KEY"] = "dummy-vision"
            vision, error = load_vision()
            self.assertIsNone(error)
            self.assertEqual("qwen3.8-flash", vision.name)
