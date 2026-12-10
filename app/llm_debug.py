"""Opt-in, local-only records of actual model interactions."""

import json
import os
import re
from hashlib import sha256
from pathlib import Path
from urllib.parse import quote


_SECRET_FIELDS = (
    r"(?:proxy[-_ ]?authorization|authorization|(?:llm[-_]|vision[-_]|x[-_])?api[-_ ]?key|"
    r"access[-_ ]?token|refresh[-_ ]?token|client[-_ ]?secret|password|set[-_ ]?cookie|cookie)"
)
_SECRET_FIELD = re.compile(rf"^{_SECRET_FIELDS}$", re.I)
_ASSIGNMENT = re.compile(
    rf'(?i)(["\']?\b{_SECRET_FIELDS}["\']?\s*[:=]\s*)'
    r'("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[^\r\n&,}\]]+)'
)
_TOKEN = re.compile(
    r"(?i)\b(?:bearer|basic)\s+[\w.+/=-]{5,}|"
    r"(?<![\w-])(?:sk-[\w-]{12,}|github_pat_[\w]{20,}|gh[pousr]_[\w]{20,}|AKIA[A-Z0-9]{16}|"
    r"eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{8,})|"
    r"(?<=://)[^/\s\x22'@]+:[^/\s\x22'@]+(?=@)"
)
_ESCAPE = re.compile(r"\\(?:u([\da-fA-F]{4})|([\\/\"']))")
_IMAGE_DATA = re.compile(r"data:image/[a-z0-9.+-]+;base64,[a-z0-9+/_=-]+", re.I)
_IMAGE_PREVIEW = re.compile(
    r"(?:/vision-assets/[a-z0-9_-]+\.png|"
    r"/api/vision/comparisons/vision-[0-9a-f]{32}/images/(?:historical|current))"
)
_REDACTED = "[REDACTED]"
_IMAGE_OMITTED = "[IMAGE DATA OMITTED]"
_VISION_ID = re.compile(r"vision-[0-9a-f]{32}")
_IMAGE_MIME = {"image/png": b"\x89PNG\r\n\x1a\n", "image/jpeg": b"\xff\xd8\xff"}
_MAX_PREVIEW_BYTES = 2 * 1024 * 1024


def sanitize(value, private):
    """Keep the provider text verbatim unless credential material must be removed."""
    if isinstance(value, str):
        for secret in private:
            value = value.replace(secret, _REDACTED)
        value = _IMAGE_DATA.sub(_IMAGE_OMITTED, value)
        value = _ASSIGNMENT.sub(lambda match: match[1] + json.dumps(_REDACTED), value)
        value = _TOKEN.sub(_REDACTED, value)
        if "\\" in value:
            decoded = _ESCAPE.sub(lambda match: chr(int(match[1], 16)) if match[1] else match[2], value)
            if decoded != value and (any(secret in decoded for secret in private)
                                      or _TOKEN.search(decoded)
                                      or _IMAGE_DATA.search(decoded)
                                      or any(_REDACTED not in match[0] for match in _ASSIGNMENT.finditer(decoded))):
                return _REDACTED
        return value
    if isinstance(value, dict):
        return {sanitize(key, private): _REDACTED if _SECRET_FIELD.fullmatch(key) else sanitize(item, private)
                for key, item in value.items()}
    if isinstance(value, list):
        return [sanitize(item, private) for item in value]
    return value


def _image_descriptor(image):
    descriptor = {field: image[field] for field in
                  ("id", "image_id", "asin", "cycle", "date", "role", "label", "source", "mime",
                   "sha256", "width", "height", "size_bytes") if field in image}
    if _IMAGE_PREVIEW.fullmatch(str(image.get("preview_url", ""))):
        descriptor["preview_url"] = image["preview_url"]
    return descriptor


def _preview_messages(messages, images):
    """Replace each image payload with its local source descriptor in request order."""
    sources = iter(images)
    preview = []
    for message in messages:
        content = message["content"]
        if isinstance(content, list):
            content = [({"type": "image_url", "image": next(sources, {})}
                        if isinstance(block, dict) and block.get("type") == "image_url" else block)
                       for block in content]
        preview.append({**message, "content": content})
    return preview


class DebugCapture:
    def __init__(self, model, *other_models):
        self.model = model.name
        values = [secret for provider in (model, *other_models) if provider is not None
                  for secret in getattr(provider, "_private_values", ())]
        self.private = tuple(sorted({variant for item in values if item for variant in (
            item, quote(item, safe=""), json.dumps(item, ensure_ascii=True)[1:-1]
        )}, key=len, reverse=True))
        self.rounds = []

    def start_round(self, call, stage, retry_of, *, model=None, purpose="diagnosis", images=None):
        entry = {"call": call, "stage": stage, "retry_of": retry_of, "messages": [], "raw_response": None,
                 "raw_response_kind": None, "parsed_response": None, "model": model or self.model,
                 "purpose": purpose, "images": [_image_descriptor(image) for image in images or ()],
                 "usage": {}, "tool_evidence": None, "executed_decision": None,
                 "validation": {"schema": {"status": "no_response"}, "business": []}}
        self.rounds.append(entry)
        return entry

    def record(self, identity, result):
        rounds = {entry["call"]: entry for entry in self.rounds}
        trace = result["trace"]
        current = None
        for event in trace:
            kind = event["type"]
            payload = event.get("payload", {})
            if kind == "model_request":
                current = rounds.get(payload["call"])
            entry = rounds.get(payload["call"]) if "call" in payload else current
            if entry is None:
                continue
            if kind == "model_response" and entry["validation"]["schema"]["status"] == "no_response":
                entry["validation"]["schema"] = {"status": "passed"}
            elif kind == "model_error":
                if payload.get("violation"):
                    entry["validation"]["business"].append(event)
                    continue
                entry["validation"]["schema"] = {
                    "status": "rejected", "message": event["message"],
                    **{name: payload[name] for name in ("error_type", "schema_path", "json_error_position", "http_status")
                       if name in payload},
                }
            elif kind in {"plan", "warning", "stop_rejected", "stop_validation", "analysis",
                          "action_validation", "model_retry", "model_retry_skipped", "tool_result", "finish",
                          "vision_requested", "vision_result", "vision_unavailable", "vision_review",
                          "vision_review_rejected", "vision_review_missing", "vision_suggestions_suppressed"}:
                entry["validation"]["business"].append(event)
            if kind == "tool_call" and entry["executed_decision"] is None:
                entry["executed_decision"] = {"decision": "investigate", "dimension": payload["dimension"]}
            elif kind == "stop_validation" and entry["executed_decision"] is None:
                entry["executed_decision"] = {"decision": "finish", "state": payload["state"]}
        report = {key: value for key, value in result.items() if key != "trace"}
        preview = [{**entry, "messages": _preview_messages(entry["messages"], entry["images"])}
                   for entry in self.rounds]
        return sanitize({"format_version": 1, **identity, "model": self.model, "rounds": preview,
                         "events": trace, "final_report": report}, self.private)


class DebugFiles:
    def __init__(self, directory, database, project):
        database = Path(database).resolve()
        try:
            location = database.relative_to(project)
        except ValueError:
            location = database
        namespace = sha256(os.path.normcase(str(location)).encode("utf-8")).hexdigest()[:24]
        self.directory = Path(directory) / namespace

    def path(self, debug_id):
        if not (type(debug_id) is int and 0 < debug_id < 2**63
                or isinstance(debug_id, str) and _VISION_ID.fullmatch(debug_id)):
            raise LookupError
        return self.directory / f"{debug_id}.json"

    def save(self, record):
        self.directory.mkdir(parents=True, exist_ok=True)
        destination = self.path(record.get("debug_id", record.get("diagnosis_id")))
        temporary = destination.with_suffix(".tmp")
        try:
            with temporary.open("w", encoding="utf-8") as file:
                json.dump(record, file, ensure_ascii=False, indent=2, allow_nan=False)
                file.write("\n")
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)

    def read(self, debug_id, identity):
        raw = self.path(debug_id).read_bytes()
        record = json.loads(raw)
        if any(record.get(key) != value for key, value in identity.items()):
            raise LookupError
        return raw

    def _image_path(self, debug_id, slot):
        if (not isinstance(debug_id, str) or not _VISION_ID.fullmatch(debug_id)
                or slot not in ("historical", "current")):
            raise LookupError
        return self.directory / debug_id / f"{slot}.img"

    def save_image(self, debug_id, slot, data, mime):
        destination = self._image_path(debug_id, slot)
        signature = _IMAGE_MIME.get(mime)
        if not signature or len(data) > _MAX_PREVIEW_BYTES or not data.startswith(signature):
            raise ValueError("本地调试预览仅接受有效的 PNG/JPEG 图像。")
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_suffix(".tmp")
        try:
            temporary.write_bytes(data)
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)

    def read_image(self, debug_id, slot):
        image = self._image_path(debug_id, slot)
        if not self.path(debug_id).is_file():
            raise LookupError
        with image.open("rb") as file:
            data = file.read(_MAX_PREVIEW_BYTES + 1)
        mime = next((name for name, signature in _IMAGE_MIME.items() if data.startswith(signature)), None)
        if mime is None or len(data) > _MAX_PREVIEW_BYTES:
            raise LookupError
        return data, mime
