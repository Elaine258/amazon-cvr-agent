import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from app.llm_debug import DebugCapture, DebugFiles


class MultimodalDebugTests(unittest.TestCase):
    def test_capture_orders_models_and_omits_image_urls_and_both_credentials(self):
        main = SimpleNamespace(name="qwen4-max", _private_values=("main-private-provider-key",))
        vision = SimpleNamespace(name="qwen3.8-flash", _private_values=("vision-private-provider-key",))
        session = DebugCapture(main, vision)
        session.start_round(1, "initial_plan", None)["messages"] = [{
            "role": "system", "content": "Complete text prompt",
        }]
        images = [
            {"id": "old", "role": "historical", "source": "模拟", "cycle": 11,
             "preview_url": "/vision-assets/old.png"},
            {"id": "new", "role": "current", "source": "模拟", "cycle": 12,
             "preview_url": "https://external.invalid/not-for-preview.png"},
        ]
        round_two = session.start_round(2, "vision", None, model=vision.name, purpose="compare_main_images", images=images)
        first_image = "data:image/png;base64,aGVsbG8="
        second_image = "data:image/jpeg;base64,c2Vjb25k"
        round_two.update(
            messages=[
                {"role": "system", "content": "Compare the two images."},
                {"role": "user", "content": [{"type": "text", "text": "Historical, then current."},
                                            {"type": "image_url", "image_url": {"url": first_image}},
                                            {"type": "image_url", "image_url": {"url": second_image}}]},
            ],
            raw_response=json.dumps({"raw": second_image, "key": "vision-private-provider-key"}),
        )
        session.start_round(3, "synthesis", 1)["raw_response"] = "main-private-provider-key"
        record = session.record({"diagnosis_id": 5}, {
            "status": "partial",
            "trace": [
                {"type": "model_request", "payload": {"call": 1}},
                {"type": "model_request", "payload": {"call": 2}},
                {"type": "model_response", "payload": {"call": 2}},
                {"type": "vision_result", "payload": {"call": 2}},
                {"type": "model_request", "payload": {"call": 3}},
                {"type": "model_retry", "payload": {"call": 3, "retry_of": 1}},
            ],
        })
        first, comparison, third = record["rounds"]
        self.assertEqual([main.name, vision.name, main.name], [first["model"], comparison["model"], third["model"]])
        self.assertEqual("Complete text prompt", first["messages"][0]["content"])
        self.assertEqual("compare_main_images", comparison["purpose"])
        self.assertEqual({"type": "image_url", "image": images[0]}, comparison["messages"][1]["content"][1])
        self.assertNotIn("preview_url", comparison["images"][1])
        self.assertEqual({"status": "passed"}, comparison["validation"]["schema"])
        self.assertEqual("vision_result", comparison["validation"]["business"][0]["type"])
        self.assertEqual("model_retry", third["validation"]["business"][0]["type"])
        serialized = json.dumps(record)
        for value in (first_image, second_image, "aGVsbG8=", "c2Vjb25k", "external.invalid", *main._private_values,
                      *vision._private_values):
            self.assertNotIn(value, serialized)

    def test_saved_standalone_images_require_a_valid_id_and_completed_record(self):
        with TemporaryDirectory(dir=Path.cwd()) as folder:
            project = Path(folder)
            files = DebugFiles(project / "debug", project / "test.sqlite3", project)
            debug_id = "vision-" + "f" * 32
            image = b"\x89PNG\r\n\x1a\ntest-preview"
            files.save_image(debug_id, "historical", image, "image/png")
            with self.assertRaises(LookupError):
                files.read_image(debug_id, "historical")
            with self.assertRaises(LookupError):
                files.save_image(debug_id, "../../.env", image, "image/png")
            with self.assertRaises(LookupError):
                files.path("vision-../" + "f" * 32)
            with self.assertRaises(ValueError):
                files.save_image(debug_id, "current", image, "image/jpeg")
            files.save({"debug_id": debug_id, "kind": "standalone_vision"})
            self.assertEqual((image, "image/png"), files.read_image(debug_id, "historical"))
            record = json.loads(files.read(debug_id, {"debug_id": debug_id}))
            self.assertEqual("standalone_vision", record["kind"])


if __name__ == "__main__":
    unittest.main()
