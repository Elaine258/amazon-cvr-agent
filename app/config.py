import math
import os
from pathlib import Path

from .engine import CompatibleModel, FixtureModel


ROOT = Path(__file__).resolve().parent.parent

DEFAULTS = {
    "history_window": 8,
    "min_history": 5,
    "min_sessions": 100,
    "min_contribution": 0.00002,
    "min_impact_sessions": 300,
    "auto_limit": 2,
    "cycle_tool_limit": 25,
    "cycle_model_limit": 35,
    "cycle_cost_limit": 0.50,
    "max_tool_calls": 5,
    "max_model_calls": 7,
    "max_seconds": 30,
    "max_cost_usd": 0.10,
    "max_output_tokens": 1200,
}
# The UI and API take proportions, USD and seconds in their native units.
RANGES = {
    "history_window": (2, 52), "min_history": (2, 52), "min_sessions": (1, 1000000),
    "min_contribution": (0, 1), "min_impact_sessions": (0, 1000000), "auto_limit": (0, 100),
    "cycle_tool_limit": (0, 500), "cycle_model_limit": (0, 800), "cycle_cost_limit": (0, 1000),
    "max_tool_calls": (0, 5), "max_model_calls": (0, 30), "max_seconds": (1, 180),
    "max_cost_usd": (0, 100), "max_output_tokens": (128, 8192),
}


def update_settings(current, patch):
    updated = dict(current)
    for key, value in patch.items():
        if key not in DEFAULTS:
            raise ValueError(f"未知设置项 {key}")
        expected = type(DEFAULTS[key])
        if expected is int and type(value) is int:
            parsed = value
        elif expected is float and type(value) in (int, float):
            parsed = float(value)
        else:
            raise ValueError(f"{key} 必须为{'整数' if expected is int else '数字'}")
        lower, upper = RANGES[key]
        if not lower <= parsed <= upper:
            raise ValueError(f"{key} 的允许范围为 {lower}–{upper}")
        updated[key] = parsed
    if updated["min_history"] > updated["history_window"]:
        raise ValueError("最少历史周期不能超过历史窗口")
    return updated


def load_env_file(path=ROOT / ".env"):
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = (part.strip() for part in line.split("=", 1))
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if name:
            os.environ.setdefault(name, value)


def load_debug_flag():
    value = os.getenv("LLM_DEBUG", "false").strip().lower()
    if value not in {"true", "false"}:
        raise ValueError("LLM_DEBUG 须为 true 或 false。")
    return value == "true"


def load_model():
    fields = ("LLM_MODEL", "LLM_API_KEY", "LLM_BASE_URL")
    mode = os.getenv("DIAGNOSIS_MODE", "").strip().lower()
    mode = mode or ("llm" if any(os.getenv(key) for key in fields) else "fixture")
    if mode == "fixture":
        return FixtureModel(), None
    if mode != "llm":
        return None, "DIAGNOSIS_MODE 须为 fixture 或 llm。"
    price_fields = ("LLM_INPUT_USD_PER_MILLION", "LLM_OUTPUT_USD_PER_MILLION")
    missing = [key for key in (*fields, *price_fields) if not os.getenv(key, "").strip()]
    if missing:
        return None, "配置缺失：" + "、".join(missing)
    thinking = os.getenv("LLM_ENABLE_THINKING", "").strip().lower()
    if thinking not in {"", "true", "false"}:
        return None, "LLM_ENABLE_THINKING 须为 true、false 或留空。"
    try:
        input_price, output_price = (float(os.environ[key]) for key in price_fields)
        if not all(math.isfinite(price) and price >= 0 for price in (input_price, output_price)):
            raise ValueError
        model = CompatibleModel(*(os.environ[key].strip() for key in fields),
                                input_usd_per_million=input_price,
                                output_usd_per_million=output_price,
                                enable_thinking=thinking == "true" if thinking else None)
    except ValueError:
        return None, "模型端点或 USD 费率配置无效。请检查 .env。"
    return model, None


def load_vision():
    enabled = os.getenv("VISION_ENABLED", "false").strip().lower()
    if enabled not in {"true", "false"}:
        return None, "VISION_ENABLED 须为 true 或 false。"
    if enabled == "false":
        return None, None

    from .vision import VisionModel

    name = os.getenv("VISION_MODEL", "qwen3.8-flash").strip()
    vision_key = os.getenv("VISION_API_KEY", "").strip()
    vision_url = os.getenv("VISION_BASE_URL", "").strip()
    default_url = os.getenv("LLM_BASE_URL", "").strip()
    endpoint = vision_url.rstrip("/").removesuffix("/chat/completions")
    default_endpoint = default_url.rstrip("/").removesuffix("/chat/completions")
    if vision_url and endpoint != default_endpoint and not vision_key:
        return None, "使用独立 VISION_BASE_URL 时须显式配置 VISION_API_KEY。"
    api_key = vision_key or os.getenv("LLM_API_KEY", "").strip()
    base_url = vision_url or default_url
    rates = ("VISION_INPUT_USD_PER_MILLION", "VISION_OUTPUT_USD_PER_MILLION")
    missing = [label for label, value in (
        ("VISION_MODEL", name), ("VISION_API_KEY 或 LLM_API_KEY", api_key),
        ("VISION_BASE_URL 或 LLM_BASE_URL", base_url),
        *((key, os.getenv(key, "").strip()) for key in rates),
    ) if not value]
    if missing:
        return None, "视觉配置缺失：" + "、".join(missing)
    try:
        timeout = float(os.getenv("VISION_TIMEOUT", "8"))
        output_limit = int(os.getenv("VISION_MAX_OUTPUT_TOKENS", "320"))
    except ValueError:
        return None, "VISION_TIMEOUT 和 VISION_MAX_OUTPUT_TOKENS 需填写有效数字。"
    if not 0 < timeout <= 30 or not 64 <= output_limit <= 1200:
        return None, "VISION_TIMEOUT 须大于 0 且不超过 30 秒，VISION_MAX_OUTPUT_TOKENS 须为 64 至 1200 的整数。"
    try:
        input_price, output_price = (float(os.environ[key]) for key in rates)
        if not all(math.isfinite(rate) and rate >= 0 for rate in (input_price, output_price)):
            raise ValueError
        return VisionModel(name, api_key, base_url, timeout=timeout, max_output_tokens=output_limit,
                           input_usd_per_million=input_price, output_usd_per_million=output_price), None
    except ValueError:
        return None, "视觉模型端点或 USD 费率配置无效。请检查 .env。"
