"""Run a single live qwen4-max request through the workbench adapter."""

import json
import os
import re
import time

from app import config, engine


MODEL = "qwen4-max"
EXPECTED = {"probe": "ok"}
MESSAGES = [
    {"role": "system", "content": "Return only a JSON object. Do not add markdown or explanation."},
    {"role": "user", "content": 'Return this JSON object exactly: {"probe":"ok"}.'},
]


def safe_identifier(value):
    """Expose only identifiers without the configured key or endpoint."""
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_./:-]{1,120}", value):
        return None
    for key in ("LLM_API_KEY", "LLM_BASE_URL"):
        secret = os.environ.get(key, "").strip()
        if secret and secret in value:
            return None
    if value.startswith(("http:", "https:", "sk-")):
        return None
    return value


def probe(model):
    report = {
        "passed": False,
        "connection_status": "not_attempted",
        "requested_model": MODEL,
        "response_model": None,
        "json_structured_output": False,
        "probe_payload_matches": False,
        "input_tokens": None,
        "output_tokens": None,
        "total_tokens": None,
        "latency_seconds": None,
        "estimated_cost_usd": None,
        "finish_reason": None,
        "external_model_requests": 0,
    }
    if not isinstance(model, engine.CompatibleModel) or model.name != MODEL:
        return {**report, "error": "请确认 .env 已配置 DIAGNOSIS_MODE=llm 和 LLM_MODEL=qwen4-max。"}
    opts = config.DEFAULTS
    output_limit = opts["max_output_tokens"]
    quote = model.quote_messages(MESSAGES, output_limit)
    if opts["max_model_calls"] < 1 or quote.total > engine.nonnegative_decimal(opts["max_cost_usd"]):
        return {**report, "error": "探测请求超出模型调用预算或 USD 费用预算。"}

    start = time.monotonic()
    report["external_model_requests"] = 1
    try:
        reply = engine.run_before(start + opts["max_seconds"],
                                  lambda remaining: model.complete_messages(MESSAGES, output_limit, remaining))
    except engine.DeadlineExceeded:
        report.update(connection_status="timeout", error="超过探测时限，未收到可验证响应。")
        reply = None
    except engine.ModelError as error:
        status = {"http_error": "http_error", "connection_error": "connection_failed", "request_timeout": "timeout"}
        report.update(connection_status=status.get(error.kind, "invalid_response"), http_status=error.http_status,
                      error_type=error.kind, error=str(error))
        reply = None
    except Exception:
        report.update(connection_status="failed", error="接口探测执行失败。")
        reply = None
    report["latency_seconds"] = round(time.monotonic() - start, 6)
    if reply is None:
        return report

    report.update(connection_status="connected", response_model=safe_identifier(reply.model),
                  json_structured_output=isinstance(reply.decision, dict), probe_payload_matches=reply.decision == EXPECTED,
                  finish_reason=safe_identifier(reply.finish_reason))
    for field in ("input_tokens", "output_tokens", "total_tokens"):
        value = getattr(reply, field)
        if type(value) is int and value >= 0:
            report[field] = value
    input_tokens, output_tokens, total_tokens = (report[field] for field in ("input_tokens", "output_tokens", "total_tokens"))
    if input_tokens is not None and output_tokens is not None:
        report["estimated_cost_usd"] = float(quote.cost(input_tokens, output_tokens))

    failed_checks = []
    if not report["probe_payload_matches"]:
        failed_checks.append("JSON 探测标记与预期不符")
    if not report["response_model"]:
        failed_checks.append("缺少可报告的响应模型标识")
    if report["finish_reason"] != "stop":
        failed_checks.append("模型未正常结束")
    if input_tokens is None or output_tokens is None or total_tokens != input_tokens + output_tokens:
        failed_checks.append("服务返回的 Token 计量缺失或不一致")
    elif (input_tokens > quote.input_bound or output_tokens > quote.output_bound
          or quote.cost(input_tokens, output_tokens) > engine.nonnegative_decimal(opts["max_cost_usd"])):
        failed_checks.append("服务返回的用量超出预留预算")
    if failed_checks:
        report["error"] = "、".join(failed_checks) + "。"
    report["passed"] = not failed_checks
    return report


def main():
    try:
        config.load_env_file()
        model, error = config.load_model()
    except (OSError, ValueError):
        model, error = None, "无法读取 .env 配置。"
    report = probe(model)
    if error:
        report["error"] = error
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
