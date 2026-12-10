"""A single multimodal call for a comparable pair of main images."""

from base64 import b64decode, b64encode
from binascii import Error as Base64Error
from dataclasses import dataclass, field, replace
from hashlib import sha256
from pathlib import Path
from struct import unpack_from
from zlib import crc32

from .engine import CompatibleModel, ModelError, Quote


MAX_IMAGE_BYTES = 2 * 1024 * 1024
MAX_UPLOAD_JSON_BYTES = 2 * (4 * ((MAX_IMAGE_BYTES + 2) // 3)) + 4096
MAX_IMAGE_PIXELS = 16_777_216
REQUEST_MAX_PIXELS = 512 * 512
IMAGE_TOKEN_RESERVE = 4096
FIELDS = ("visual_changes", "visual_issues", "suggestions")
MAX_FIELD_CHARS = 240
ASSET_DIR = Path(__file__).resolve().parent / "static" / "vision"
_SIMULATED_FIXTURES = {
    "SIM0000002": ("mug-before.png", "mug-obscured.png"),
    "SIM0000005": ("container-white.png", "container-blue.png"),
    "SIM0000001": ("stand.png", "stand.png"),
    "SIM0000007": ("cushion.png", None),
}
_ASSETS = frozenset(name for names in _SIMULATED_FIXTURES.values() for name in names if name)
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_JPEG_SOF = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}

SYSTEM_PROMPT = """你只比较同一商品的历史、当前两张主图。只根据实际可见像素回答，不补造画面内容。
仅输出一个 JSON 对象，且只包含 visual_changes、visual_issues、suggestions 三个简短中文字符串。
visual_changes 描述历史到当前的主要可见差异；没有明显变化时，写“无明显变化。”。
visual_issues 只核对当前商品主体是否清晰、完整、突出。用“有明显视觉问题：”“无明显视觉问题：”或“无法判断：”开头，随后说明可见依据。
能看清商品被裁切或遮挡是明显问题；如果当前图像像占位标记或没有可判读的商品照片，无法判断商品主体质量。
suggestions 只针对明确的视觉问题给出简短建议。无明显问题时写“无明显问题，无需调整。”，无法判断时写“暂不提出优化建议。”。
不要判断 CVR 因果、主图合规、吸引力或其他图片。"""
USER_INTRO = "按下列顺序比较两张主图，输出规定的三字段 JSON。"


def asset_path(name):
    return ASSET_DIR / name if name in _ASSETS else None


def _png_dimensions(data):
    if data[8:16] != b"\x00\x00\x00\x0dIHDR" or len(data) < 45:
        raise ValueError("PNG 缺少可读取的尺寸。")
    offset, has_pixels = 8, False
    while offset + 12 <= len(data):
        length, kind = unpack_from(">I4s", data, offset)
        trailer = offset + 8 + length
        if trailer + 4 > len(data) or crc32(data[offset + 4:trailer]) != unpack_from(">I", data, trailer)[0]:
            break
        if kind == b"acTL":
            raise ValueError("仅支持静态主图。")
        if kind == b"IDAT" and length:
            has_pixels = True
        if kind == b"IEND" and length == 0 and has_pixels and trailer + 4 == len(data):
            return unpack_from(">II", data, 16)
        offset = trailer + 4
    raise ValueError("PNG 图像数据损坏或不完整。")


def _jpeg_dimensions(data):
    offset = 2
    while offset < len(data) - 4 and data[offset] == 0xFF:
        while offset < len(data) and data[offset] == 0xFF:
            offset += 1
        if offset + 3 > len(data):
            break
        marker = data[offset]
        length = int.from_bytes(data[offset + 1:offset + 3])
        if length < 2 or offset + 1 + length > len(data):
            break
        if marker in _JPEG_SOF and length >= 8:
            height, width = unpack_from(">HH", data, offset + 4)
            return width, height
        if marker in (0xD9, 0xDA):
            break
        offset += length + 1
    raise ValueError("JPEG 缺少可读取的尺寸。")


def image_format(data):
    if not data or len(data) > MAX_IMAGE_BYTES:
        raise ValueError("每张图片须大于 0 字节且不超过 2 MiB。")
    if data.startswith(_PNG_SIGNATURE):
        width, height = _png_dimensions(data)
        mime = "image/png"
    elif data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9"):
        width, height = _jpeg_dimensions(data)
        mime = "image/jpeg"
    else:
        raise ValueError("仅支持有效的 PNG 或 JPEG 图片。")
    if min(width, height) < 10 or width * height > MAX_IMAGE_PIXELS or max(width, height) > 100 * min(width, height):
        raise ValueError("图片每边至少 10 像素，总像素不超过 16,777,216，长宽比不超过 100:1。")
    return mime, width, height


@dataclass(frozen=True)
class ImageInput:
    id: str
    data: bytes = field(repr=False)
    source: str
    asin: str | None = None
    cycle: int | None = None
    preview_url: str | None = None
    role: str = "main"
    mime: str = field(init=False)
    width: int = field(init=False)
    height: int = field(init=False)
    sha256: str = field(init=False)

    def __post_init__(self):
        mime, width, height = image_format(self.data)
        for key, value in (("mime", mime), ("width", width), ("height", height), ("sha256", sha256(self.data).hexdigest())):
            object.__setattr__(self, key, value)

    def public(self):
        return {key: getattr(self, key) for key in
                ("id", "source", "asin", "cycle", "preview_url", "role", "mime", "width", "height", "sha256")}


@dataclass(frozen=True)
class ImagePair:
    historical: ImageInput | None
    current: ImageInput | None
    missing_reason: str | None = None

    def public(self):
        old, new = self.historical, self.current
        changed = None
        if old is None or new is None:
            status = "missing"
            reason = self.missing_reason or "缺少历史主图或当前主图。"
        elif (old.role != "main" or new.role != "main" or old.asin != new.asin
              or (old.asin is not None and (old.cycle is None or new.cycle is None or old.cycle >= new.cycle))):
            status, reason = "unavailable", "历史与当前主图的 ASIN、图片角色或周期不可比。"
        else:
            status, reason = "available", None
            changed = old.sha256 != new.sha256
        return {"status": status, "reason": reason, "changed": changed,
                "historical": old.public() if old else None, "current": new.public() if new else None}


def simulated_pair(asin, cycle):
    if cycle != 12 or asin not in _SIMULATED_FIXTURES:
        return ImagePair(None, None, "该 ASIN 在当前周期没有可比模拟主图快照。")
    images = []
    for period, name in zip((11, 12), _SIMULATED_FIXTURES[asin], strict=True):
        image = None
        if name:
            try:
                image = ImageInput(f"{asin}:{period}:main", asset_path(name).read_bytes(),
                                   "模拟 · 项目原创商品插画", asin, period, f"/vision-assets/{name}")
            except (OSError, ValueError):
                pass
        images.append(image)
    return ImagePair(*images)


def _upload(value, slot):
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) - {"data", "mime"} or not isinstance(value.get("data"), str):
        raise ValueError("图片须提供 Base64 编码及可选的 PNG/JPEG 类型。")
    encoded = value["data"]
    if len(encoded) > 4 * ((MAX_IMAGE_BYTES + 2) // 3):
        raise ValueError("每张图片不得超过 2 MiB。")
    try:
        raw = b64decode(encoded, validate=True)
    except (Base64Error, ValueError):
        raise ValueError("图片 Base64 格式无效。") from None
    image = ImageInput(f"upload-{slot}-{sha256(raw).hexdigest()[:16]}", raw, "本次本地上传")
    if value.get("mime") not in (None, "", image.mime):
        raise ValueError("声明的图片类型与实际文件不一致。")
    return image


def upload_pair(historical, current):
    return ImagePair(_upload(historical, "historical"), _upload(current, "current"))


class VisionModel:
    observation_field_limit = MAX_FIELD_CHARS

    def __init__(self, name, api_key, base_url, *, timeout, max_output_tokens,
                 input_usd_per_million, output_usd_per_million):
        self.model = CompatibleModel(name, api_key, base_url, enable_thinking=False,
                                     input_usd_per_million=input_usd_per_million,
                                     output_usd_per_million=output_usd_per_million)
        self.name = self.model.name
        self._private_values = self.model._private_values
        self.timeout = timeout
        self.max_output_tokens = max_output_tokens

    pair = staticmethod(simulated_pair)

    def _limit(self, requested):
        return min(requested, self.max_output_tokens) if requested is not None else self.max_output_tokens

    def quote(self, pair, max_output_tokens=None):
        if pair.public()["status"] != "available":
            raise ValueError("缺少可比主图。")
        text = [{"content": SYSTEM_PROMPT}, {"content": f"{USER_INTRO}\n历史主图\n当前主图"}]
        reservation = self.model.quote_messages(text, self._limit(max_output_tokens))
        # Documented sizing is 32×32 pixels / token. Leave margin for provider image framing.
        return Quote(reservation.input_bound + 2 * IMAGE_TOKEN_RESERVE, reservation.output_bound,
                     reservation.input_rate, reservation.output_rate)

    def compare(self, pair, max_output_tokens, timeout, *, debug=None):
        if pair.public()["status"] != "available":
            raise ValueError("缺少可比主图。")
        user = [{"type": "text", "text": USER_INTRO}]
        debug_user = user.copy() if debug is not None else None
        for label, image in (("历史主图", pair.historical), ("当前主图", pair.current)):
            heading = {"type": "text", "text": label}
            content = {"type": "image_url", "max_pixels": REQUEST_MAX_PIXELS}
            location = f"data:{image.mime};base64,{b64encode(image.data).decode('ascii')}"
            user.extend((heading, {**content, "image_url": {"url": location}}))
            if debug_user is not None:
                debug_user.extend((heading, {**content, "image_url": {"url": image.preview_url}, "image": image.public()}))
        system = {"role": "system", "content": SYSTEM_PROMPT}
        capture = {"debug": debug, "debug_messages": [system, {"role": "user", "content": debug_user}]} if debug is not None else {}
        reply = self.model.complete_messages(
            [system, {"role": "user", "content": user}],
            self._limit(max_output_tokens), min(timeout, self.timeout), **capture,
        )
        decision = reply.decision
        if set(decision) != set(FIELDS):
            error_path = "$"
        else:
            error_path = next((f"$.{name}" for name in FIELDS if not isinstance(decision[name], str)
                               or not decision[name].strip() or len(decision[name].strip()) > MAX_FIELD_CHARS), None)
        if error_path is not None:
            raise ModelError("视觉响应须包含三个非空的简短文本字段。", kind="json_schema", http_status=200,
                             metadata={**(reply.metadata or {}), "schema_path": error_path}, retryable=False)
        return replace(reply, decision={name: decision[name].strip() for name in FIELDS})
