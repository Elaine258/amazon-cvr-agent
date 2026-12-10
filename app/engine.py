"""Evidence-grounded diagnostic loop with explicit transport and execution budgets."""

from __future__ import annotations

import json
import math
import queue
import re
import threading
import time
from base64 import b64encode, urlsafe_b64encode
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from http.client import HTTPException, IncompleteRead
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


DIMENSIONS = {
    "price": "价格与促销",
    "content": "商品内容变更",
    "reputation": "商品口碑",
    "inventory": "库存与履约",
    "competition": "外部竞争环境",
}
HYPOTHESES = {
    "price": "报价或促销条件变化",
    "content": "商品详情内容变化",
    "reputation": "商品评分或近期反馈变化",
    "inventory": "库存或配送承诺变化",
    "competition": "竞品报价或促销压力变化",
}
MEASUREMENT_LABELS = {
    "effective_price_usd": ("price", "商品到手价", " USD", "higher"),
    "customer_visible_media_count": ("content", "买家可见媒体条目数", " 项", "lower"),
    "rating": ("reputation", "综合评分", " 星", "lower"),
    "in_stock_percent": ("inventory", "可售覆盖率", "%", "lower"),
    "competitor_offer_usd": ("competition", "可比竞品到手价", " USD", "lower"),
}
# Metadata describes operator review and relative effort rather than business outcomes.
ACTION_OPTIONS = {
    "verify_offer": ("price", "核对实际展示报价", "抽查商品页和结算页的报价，确认适用范围。", 3, 1, 1),
    "review_promotion": ("price", "复核促销生效与恢复方案", "核对促销生效时间，安排人工评估可行性。", 2, 2, 2),
    "verify_visible_media": ("content", "抽查详情页可见媒体", "核对买家端实际展示与发布版本。", 3, 1, 1),
    "review_listing_version": ("content", "评估详情页版本复核方案", "比较发布前后内容并评估是否安排版本复核。", 2, 2, 2),
    "sample_reviews": ("reputation", "核查近期买家反馈", "人工抽样评价内容，记录高频主题及样本范围。", 3, 2, 1),
    "verify_rating_context": ("reputation", "复核评分的样本范围", "比对评分样本量、起始时间和同期评论。", 3, 1, 1),
    "reconcile_stock": ("inventory", "核对可售与履约记录", "核查可售范围及库存记录，确认是否安排补货排查。", 3, 1, 1),
    "verify_fulfillment": ("inventory", "核对结算页送达承诺", "抽查不同履约区域的送达承诺和适用库存。", 3, 2, 1),
    "verify_competitor_offer": ("competition", "核实可比竞品报价", "确认活动有效期、适用条件及竞品可比性。", 3, 1, 1),
    "review_response_plan": ("competition", "评估竞争应对方案", "核对竞品活动条件，安排人工评估报价与促销方案。", 2, 2, 2),
    "verify_conflict": (None, "复核来源冲突", "对照两个来源的采样时间、覆盖范围和统计口径。", 3, 1, 1),
}
ACTION_REASON_CODES = {
    "confirm_observation": "复核异常观测能否在相同口径下重现。",
    "check_timing": "核对经营变化和转化变化的时间顺序。",
    "test_intervention": "评估是否值得开展后续人工验证。",
    "reconcile_sources": "先厘清相同测量项的来源差异。",
}
RANKING_FACTORS = {"business_impact": "业务影响", "evidence_reliability": "证据可用性", "intervenability": "人工可干预性",
                   "urgency": "紧急程度", "execution_cost": "实施成本", "risk": "风险"}
TRADEOFFS = {
    "prioritize_impact": ("business_impact", "优先复核业务影响较大的观测。"),
    "prioritize_evidence": ("evidence_reliability", "优先处理有可复核证据的观测。"),
    "act_where_possible": ("intervenability", "优先安排运营能够直接复核的事项。"),
    "act_soon": ("urgency", "优先复核时效要求高的观测。"),
    "start_low_cost": ("execution_cost", "优先从实施负担较低的核查开始。"),
    "reduce_risk": ("risk", "优先安排可控制风险的验证。"),
}
QUESTION_TOPICS = {
    "verify_change": "的变化能否在独立观测中复现？",
    "verify_reference": "的参照窗口是否可比？",
    "verify_scope": "的记录是否覆盖同一商品和同一范围？",
    "corroborate": "能否取得同周期的独立记录？",
}
DEFERRED_REASONS = {"unavailable": "source_unavailable", "out_of_scope": "out_of_scope"}
PLAN_BASIS = {
    "initial": "根据当期指标建立候选调查方向。",
    "history": "复核历史候选原因在当前周期的观测。",
    "follow_up": "已发现风险信号，检查可能并存的其他影响因素。",
    "conflict": "已有观测不一致，继续调查独立维度。",
    "coverage": "补充其他维度的可比较观测。",
}
MODEL_INSTRUCTIONS = """你调查固定 ASIN 当前经营周期的转化异常或人工复核，只使用随请求提供的模拟数据。
anomaly.status 为 normal 时按经营复核处理，避免称为转化异常。可列出值得复核的风险信号。
每轮选择一个调查工具或者结束，按当前观测与剩余预算更新计划。选择原因可为初始假设、复核历史、后续排查、处理冲突或补充覆盖。
不要因首次发现不利因素自动停止。多个维度可能同时变化。历史诊断是待复核假设，历史证据只用于比较。
只引用当前可比较 evidence。逐条从 facts 复制 metric/current/reference/signal，并验证 current 相对 reference 的方向。不得用有效 ID 支持其它事实、机制或因果关系。
未查维度必须继续调查，直到可信预检已确认延期或预算阻止后续调查。已有可信历史候选仍需复核。
可信预检的延期理由和证明由系统从独立记录核验并写入报告。结束时省略 stop，无需复制预检证明。运行时工具失败保留为调查失败，不能作为可信预检。
选择至多 3 项必要的人工核查行动。intent 使用该维度的可用选项。给六个排序因素各填 0–3 的相对评分，依据本期证据与人工操作的相对权衡，标出决定排序的 decisive_factors 和对应 tradeoff。rank 为建议次序，1 最优先。冲突用 verify_conflict 并引用冲突双方。不要提供执行指令或不可验证的事实。
只输出一种 JSON 对象。
{"decision":"investigate","dimension":"<available_dimensions 的值>","basis":"initial|history|follow_up|conflict|coverage","hypotheses":["<维度>"]}
或 {"decision":"finish","candidates":[{"dimension":"<维度>","claims":[{"evidence_id":"<当前证据 ID>","metric":"<facts.metric>","current":0,"reference":0,"comparison":"higher|lower|equal","signal":"risk|counter|neutral"}]}],"open_questions":[{"dimension":"<维度>","topic":"verify_change|verify_reference|verify_scope|corroborate"}],"actions":[{"dimension":"<维度>","intent":"<action_options 的选项>","reason":"confirm_observation|check_timing|test_intervention|reconcile_sources","evidence_ids":["<当前证据 ID>"],"rank":1,"ranking_factors":{"business_impact":2,"evidence_reliability":2,"intervenability":3,"urgency":2,"execution_cost":1,"risk":1},"decisive_factors":["execution_cost"],"tradeoff":"prioritize_impact|prioritize_evidence|act_where_possible|act_soon|start_low_cost|reduce_risk"}],"partial":false}。
如结论需保留疑问或维度无法调查，应如实标识。"""


class ModelError(Exception):
    """An error carrying a message safe to store in a trace."""

    def __init__(self, message, *, kind="model_protocol", http_status=None, metadata=None, retryable=None):
        super().__init__(message)
        self.kind = kind
        self.http_status = http_status
        self.metadata = metadata or {}
        if retryable is None:
            retryable = kind in {"connection_error", "request_timeout", "response_structure", "empty_content",
                                 "json_syntax", "output_truncated", "json_schema"} or (
                kind == "http_error" and http_status in {408, 429, 500, 502, 503, 504})
        self.retryable = retryable


class DeadlineExceeded(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


@dataclass(frozen=True)
class Quote:
    input_bound: int
    output_bound: int
    input_rate: Decimal = Decimal(0)
    output_rate: Decimal = Decimal(0)

    def cost(self, input_tokens: int, output_tokens: int) -> Decimal:
        return (input_tokens * self.input_rate + output_tokens * self.output_rate) / 1_000_000

    @property
    def total(self) -> Decimal:
        return self.cost(self.input_bound, self.output_bound)


@dataclass(frozen=True)
class ModelReply:
    decision: dict
    input_tokens: int | None = None
    output_tokens: int | None = None
    model: str | None = None
    finish_reason: str | None = None
    total_tokens: int | None = None
    metadata: dict | None = None


def nonnegative_decimal(value) -> Decimal:
    number = Decimal(str(value))
    if not number.is_finite() or number < 0:
        raise ValueError("预算和单价必须是有限的非负数。")
    return number


MAX_RESPONSE_BYTES = 1_048_576
_QWEN_AGENT_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "agent_decision",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "decision": {"type": "string", "enum": ["investigate", "finish"]},
                "dimension": {"type": "string"},
                "basis": {"type": "string"},
                "hypotheses": {"type": "array", "items": {"type": "string"}},
                "candidates": {"type": "array", "items": {"type": "object"}},
                "open_questions": {"type": "array", "items": {"type": "object"}},
                "actions": {"type": "array"},
                "stop": {"type": "object", "description": "Legacy compatibility only. Omit. The system ignores it."},
                "partial": {"type": "boolean"},
            },
            "required": ["decision"],
            "additionalProperties": False,
            "if": {"properties": {"decision": {"const": "investigate"}}},
            "then": {"required": ["dimension"]},
            "else": {"required": ["candidates", "open_questions"]},
        },
    },
}
_QWEN_AGENT_FORMAT_BYTES = len(json.dumps(_QWEN_AGENT_FORMAT).encode("utf-8"))
_VISUAL_REVIEW = {
    "review_main_image": "当前主图有值得人工复核的可见问题。",
    "no_obvious_issue": "当前主图无明显视觉问题，继续依据经营证据判断。",
    "uncertain": "视觉观察尚不能明确判断，必要时人工复核原图。",
}
_VISION_AGENT_FORMAT = {
    **_QWEN_AGENT_FORMAT,
    "json_schema": {
        **_QWEN_AGENT_FORMAT["json_schema"],
        "schema": {
            **_QWEN_AGENT_FORMAT["json_schema"]["schema"],
            "properties": {
                **_QWEN_AGENT_FORMAT["json_schema"]["schema"]["properties"],
                "visual_review": {"type": "string", "enum": list(_VISUAL_REVIEW)},
            },
        },
    },
}
_VISION_AGENT_FORMAT_BYTES = len(json.dumps(_VISION_AGENT_FORMAT).encode("utf-8"))
_VISION_INSTRUCTIONS = (
    "\n商品内容调查仍用 dimension=content。先查询经营变更记录。看到 vision.available 为 true 后，"
    "只有需要核实主图可见变化或商品主体时，才可额外请求 "
    '{"decision":"investigate","dimension":"content","basis":"compare_main_images"}。'
    "内容调查后先权衡图片变化是否值得占用一个经营维度的工具额度；确有调查价值时可立即请求。"
    "相同图片、无关变化或已有充分经营证据时可跳过。图片对比与其他工具共享预算。"
    "收到 vision.observation 时将它用作辅助信息，并在 finish 时用 visual_review 记录综合判断："
    "明确问题为 review_main_image，无明显问题为 no_obvious_issue，无法确认则为 uncertain。"
    "用 vision.observation_assessment 核对观察口径。背景等普通差异不是主体问题。"
    "视觉描述不可写入 claims、不可代替经营 evidence，也不可用来认定 CVR 因果关系。"
    "若视觉不可用，继续使用现有经营证据。"
)
_QWEN_COMPACT_OUTPUT = (
    "\n输出紧凑的单行 JSON，不要缩进、Markdown 或额外字段。candidates 中每个维度只出现一次，"
    "同一候选的 claims 中每个 evidence_id 只出现一次。保留所有相关证据引用以及必需的 claims 字段、"
    "必要问题和行动建议的六项排序因素。"
)
_PREVIEW_KEYS = frozenset({"choices", "message", "content", "finish_reason", "model", "usage", "prompt_tokens",
                           "completion_tokens", "total_tokens", "decision", "dimension", "basis", "hypotheses",
                           "candidates", "claims", "evidence_id", "metric", "current", "reference", "comparison",
                           "signal", "open_questions", "topic", "actions", "intent", "reason", "evidence_ids",
                           "rank", "ranking_factors", "decisive_factors", "tradeoff", "stop", "deferred", "proof_id",
                           "partial", "error", "code"})
_PREVIEW_TOKEN = re.compile(r'"(?:\\.|[^"\\])*(?:"|\\?$)|[{}\[\]:,`]|\s+|[^"{}\[\]:,`\s]+', re.S)
_FINISH_REASONS = {"stop", "length", "content_filter", "tool_calls", "function_call"}


def _response_preview(content: str, position: int | None = None) -> str:
    """Render a small slice with only a fixed vocabulary and JSON punctuation."""
    start = max(0, position - 90) if position is not None else 0
    fragment = content[start:start + 180]
    preview = []
    for match in _PREVIEW_TOKEN.finditer(fragment):
        token = match.group()
        next_character = fragment[match.end():].lstrip()[:1]
        if token[:1] == '"' and token[1:-1] in _PREVIEW_KEYS and token[-1:] == '"' and next_character == ":":
            preview.append(token)
        elif token in "{}[]:,`":
            preview.append(token)
        elif token.isspace():
            preview.append(" ")
        elif not preview or preview[-1] != "<redacted>":
            preview.append("<redacted>")
    return ("…" if start else "") + "".join(preview)[:500] + ("…" if len(content) > start + 180 else "")


class _StrictJSONError(ValueError):
    pass


def _unique_members(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise _StrictJSONError("duplicate_member")
        result[key] = value
    return result


def _finite_float(value):
    number = float(value)
    if not math.isfinite(number):
        raise _StrictJSONError("non_finite_number")
    return number


def _invalid_constant(_):
    raise _StrictJSONError("invalid_constant")


def _json_load(content):
    return json.loads(content, object_pairs_hook=_unique_members, parse_float=_finite_float,
                      parse_constant=_invalid_constant)


def _shape_error(item, path, fields):
    if not isinstance(item, dict):
        return path
    for name, expected in fields.items():
        value = item.get(name)
        if type(value) not in expected or (type(value) is str and not value.strip()):
            return f"{path}.{name}"
    return None


def _agent_schema_error(decision, *, vision_enabled=False):
    # Older providers may still include a stop object. Only the verified preflight controls deferral.
    if "stop" in decision and not isinstance(decision["stop"], dict):
        return "$.stop"
    kind = decision.get("decision")
    if kind == "investigate":
        return _shape_error(decision, "$", {"dimension": (str,)})
    if kind != "finish":
        return "$.decision"
    error = _shape_error(decision, "$", {"candidates": (list,), "open_questions": (list,)})
    if error:
        return error
    for index, candidate in enumerate(decision["candidates"]):
        path = f"$.candidates[{index}]"
        error = _shape_error(candidate, path, {"dimension": (str,), "claims": (list,)})
        if error:
            return error
        for claim_index, claim in enumerate(candidate["claims"]):
            error = _shape_error(claim, f"{path}.claims[{claim_index}]",
                                 {"evidence_id": (str,), "metric": (str,), "current": (int, float),
                                  "reference": (int, float), "comparison": (str,), "signal": (str,)})
            if error:
                return error
    for index, question in enumerate(decision["open_questions"]):
        error = _shape_error(question, f"$.open_questions[{index}]", {"dimension": (str,), "topic": (str,)})
        if error:
            return error
    if "partial" in decision and type(decision["partial"]) is not bool:
        return "$.partial"
    if vision_enabled and "visual_review" in decision:
        visual_review = decision["visual_review"]
        if not isinstance(visual_review, str) or visual_review not in _VISUAL_REVIEW:
            return "$.visual_review"
    # Keep action proposals subject to the existing per-item verifier and fallback metrics.
    return None


class CompatibleModel:
    """Single-request transport for a Chat Completions-compatible endpoint."""

    mode = "llm"

    def __init__(self, model: str, api_key: str, base_url: str, *,
                 input_usd_per_million: float, output_usd_per_million: float,
                 enable_thinking: bool | None = None):
        base_url = base_url.rstrip("/")
        url = urlsplit(base_url)
        if (url.scheme not in {"http", "https"} or not url.hostname or
                url.username or url.password or url.query or url.fragment):
            raise ValueError("LLM Base URL 必须是无凭证、参数和片段的 HTTP(S) 地址。")
        if not model.strip() or not api_key.strip():
            raise ValueError("LLM 模式需要模型名称和 API Key。")
        if enable_thinking is not None and type(enable_thinking) is not bool:
            raise ValueError("enable_thinking 必须为布尔值。")
        self.name = model.strip()
        self.enable_thinking = enable_thinking
        self._api_key = api_key.strip()
        self._url = base_url if base_url.endswith("/chat/completions") else base_url + "/chat/completions"
        key = self._api_key.encode()
        self._private_values = tuple({self._api_key, self._url, base_url, url.hostname,
                                      b64encode(key).decode().rstrip("="), urlsafe_b64encode(key).decode().rstrip("=")})
        self._input_rate = nonnegative_decimal(input_usd_per_million)
        self._output_rate = nonnegative_decimal(output_usd_per_million)

    @staticmethod
    def messages(state: dict) -> list[dict]:
        return [
            {"role": "system", "content": MODEL_INSTRUCTIONS},
            {"role": "user", "content": json.dumps(state, ensure_ascii=False, separators=(",", ":"))},
        ]

    def _agent_messages(self, state: dict) -> list[dict]:
        messages = self.messages(state)
        if self.name == "qwen4-max":
            messages[0]["content"] += _QWEN_COMPACT_OUTPUT
        if "vision" in state:
            messages[0]["content"] += _VISION_INSTRUCTIONS
        return messages

    def quote(self, state: dict, max_output_tokens: int) -> Quote:
        quote = self.quote_messages(self._agent_messages(state), max_output_tokens)
        if self.name != "qwen4-max":
            return quote
        # Reserve the UTF-8 schema bytes conservatively in case the provider meters them as input.
        schema_bytes = _VISION_AGENT_FORMAT_BYTES if "vision" in state else _QWEN_AGENT_FORMAT_BYTES
        return Quote(quote.input_bound + schema_bytes, quote.output_bound,
                     quote.input_rate, quote.output_rate)

    def quote_messages(self, messages: list[dict], max_output_tokens: int) -> Quote:
        # UTF-8 byte count bounds byte-level tokenization. Include room for chat framing.
        input_bound = 128 + sum(24 + len(message["content"].encode("utf-8"))
                                for message in messages)
        return Quote(input_bound, max_output_tokens, self._input_rate, self._output_rate)

    def complete(self, state: dict, max_output_tokens: int, timeout: float, *, debug=None) -> ModelReply:
        return self._complete_messages(self._agent_messages(state), max_output_tokens, timeout,
                                       agent_decision=True, vision_enabled="vision" in state, debug=debug)

    def complete_messages(self, messages: list[dict], max_output_tokens: int, timeout: float, *,
                          debug=None, debug_messages=None) -> ModelReply:
        return self._complete_messages(messages, max_output_tokens, timeout, agent_decision=False,
                                       debug=debug, debug_messages=debug_messages)

    def _complete_messages(self, messages: list[dict], max_output_tokens: int, timeout: float, *,
                           agent_decision: bool, vision_enabled=False, debug=None, debug_messages=None) -> ModelReply:
        started = time.monotonic()
        if debug is not None:
            debug["messages"] = messages if debug_messages is None else debug_messages
        compact_output = agent_decision and self.name == "qwen4-max"
        response_format = ({"type": "json_object"} if not compact_output else
                           _VISION_AGENT_FORMAT if vision_enabled else _QWEN_AGENT_FORMAT)
        metadata = {"request_model": self._reply_identifier(self.name, self._private_values), "response_model": None,
                    "finish_reason": None, "content_length": None, "max_completion_tokens": max_output_tokens,
                    "response_format": response_format["type"], "compact_output": compact_output, "input_tokens": None,
                    "output_tokens": None, "total_tokens": None}

        def failure(kind, message, *, status=None, preview=None, position=None, **details):
            trace = {**metadata, **details, "elapsed_seconds": round(time.monotonic() - started, 4)}
            if preview is not None:
                trace["response_preview"] = _response_preview(preview, position)
            return ModelError(message, kind=kind, http_status=status, metadata=trace)

        payload = {
            "model": self.name,
            "messages": messages,
            "max_completion_tokens": max_output_tokens,
            "response_format": response_format,
            "stream": False,
        }
        if self.enable_thinking is not None:
            payload["enable_thinking"] = self.enable_thinking
        request = Request(self._url, json.dumps(payload).encode("utf-8"), method="POST", headers={
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        })
        try:
            with build_opener(NoRedirect()).open(request, timeout=timeout) as response:
                data = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as error:
            try:
                preview = error.read(180).decode("utf-8", errors="replace") or None
            except (OSError, ValueError, HTTPException):
                preview = None
            finally:
                error.close()
            raise failure("http_error", f"模型接口返回 HTTP {error.code}。", status=error.code, preview=preview) from None
        except (URLError, OSError, HTTPException) as error:
            reason = error.reason if isinstance(error, URLError) else error
            if isinstance(reason, TimeoutError):
                raise failure("request_timeout", "模型接口请求超时。") from None
            preview = reason.partial[:180].decode("utf-8", errors="replace") if isinstance(reason, IncompleteRead) else None
            raise failure("connection_error", "模型接口网络连接失败。", preview=preview) from None
        except ValueError:
            raise failure("model_protocol", "模型接口请求协议无效。") from None
        if len(data) > MAX_RESPONSE_BYTES:
            raise failure("response_structure", "模型响应超过大小限制。", status=200,
                          response_bytes=len(data), preview=data[:180].decode("utf-8", errors="replace"))
        try:
            completion = _json_load(data)
        except json.JSONDecodeError as error:
            raise failure("response_structure", "模型接口响应封装不是有效 JSON。", status=200,
                          preview=error.doc, position=error.pos, json_error_position=error.pos,
                          json_error_line=error.lineno, json_error_column=error.colno) from None
        except (ValueError, RecursionError):
            raise failure("response_structure", "模型接口响应封装无法解码。", status=200,
                          preview=data[:180].decode("utf-8", errors="replace")) from None

        choices = completion.get("choices") if isinstance(completion, dict) else None
        choice = choices[0] if isinstance(choices, list) and choices else None
        message = choice.get("message") if isinstance(choice, dict) else None
        raw_finish = choice.get("finish_reason") if isinstance(choice, dict) else None
        finish_reason = (raw_finish if isinstance(raw_finish, str) and raw_finish in _FINISH_REASONS else
                         "other" if raw_finish is not None else None)
        if isinstance(completion, dict):
            metadata["response_model"] = self._reply_identifier(completion.get("model"), self._private_values)
        metadata["finish_reason"] = finish_reason
        usage = completion.get("usage") if isinstance(completion, dict) else None
        if isinstance(usage, dict):
            for field, provider_field in (("input_tokens", "prompt_tokens"), ("output_tokens", "completion_tokens"),
                                          ("total_tokens", "total_tokens")):
                value = usage.get(provider_field)
                metadata[field] = value if type(value) is int and value >= 0 else None
        content = message.get("content") if isinstance(message, dict) else None
        if debug is not None and isinstance(content, str):
            debug.update(raw_response=content, raw_response_kind="assistant_content")
        metadata["content_length"] = len(content) if isinstance(content, str) else None
        preview = content if isinstance(content, str) else data[:180].decode("utf-8", errors="replace")
        if finish_reason == "length":
            # A syntax error or dangling delimiter alone does not establish server truncation.
            try:
                if isinstance(content, str) and content.strip():
                    _json_load(content)
            except json.JSONDecodeError as error:
                raise failure("output_truncated", "模型服务报告达到输出长度上限。", status=200, preview=content,
                              position=error.pos, json_error_position=error.pos, json_error_line=error.lineno,
                              json_error_column=error.colno) from None
            except (ValueError, RecursionError):
                pass
            raise failure("output_truncated", "模型服务报告达到输出长度上限。", status=200, preview=preview)
        if finish_reason not in (None, "stop"):
            raise failure("model_protocol", "模型服务返回了不适用的结束原因。", status=200, preview=preview)
        if (not isinstance(message, dict) or "content" not in message or
                (content is not None and not isinstance(content, str)) or (usage is not None and not isinstance(usage, dict))):
            raise failure("response_structure", "模型接口响应结构缺少所需字段或字段类型无效。", status=200,
                          preview=preview)
        if content is None or not content.strip():
            raise failure("empty_content", "模型接口返回空 content。", status=200, preview=preview)
        if any(value in content for value in self._private_values):
            raise failure("model_protocol", "模型响应包含敏感配置，已拒绝。", status=200)
        try:
            decision = _json_load(content)
        except json.JSONDecodeError as error:
            raise failure("json_syntax", "模型 content 的 JSON 语法无效。", status=200,
                          preview=content, position=error.pos, json_error_position=error.pos,
                          json_error_line=error.lineno, json_error_column=error.colno) from None
        except _StrictJSONError as error:
            raise failure("json_syntax", "模型 content 违反严格 JSON 规则。", status=200, preview=content,
                          json_error_detail=str(error)) from None
        except (ValueError, RecursionError):
            raise failure("json_syntax", "模型 content 超过 JSON 解析限制。", status=200, preview=content) from None
        if debug is not None:
            debug["parsed_response"] = decision
        schema_path = ("$" if not isinstance(decision, dict) else
                       _agent_schema_error(decision, vision_enabled=vision_enabled) if agent_decision else None)
        if schema_path is not None:
            raise failure("json_schema", "模型 JSON 未满足响应结构要求。", status=200, preview=content,
                          schema_path=schema_path)
        if any(value in json.dumps(decision, ensure_ascii=False) for value in self._private_values):
            raise failure("model_protocol", "模型响应包含敏感配置，已拒绝。", status=200)
        metadata["elapsed_seconds"] = round(time.monotonic() - started, 4)
        return ModelReply(decision, metadata["input_tokens"], metadata["output_tokens"],
                          model=metadata["response_model"], finish_reason=finish_reason,
                          total_tokens=metadata["total_tokens"], metadata=metadata)

    @staticmethod
    def _reply_identifier(value, private_values=()):
        if (isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,95}", value)
                and not value.lower().startswith(("sk-", "ghp_", "github_pat_", "eyj"))
                and not any(private in value for private in private_values)):
            return value
        return None


def observed_items(evidence, dimension, signals, *, comparable=True):
    return [item for item in evidence if item["dimension"] == dimension
            and item["comparable"] == comparable and item["facts"].get("signal") in signals]


def conflict_pair(support, oppose):
    def signature(item):
        facts = item["facts"]
        return item["observed_at"], facts.get("metric"), facts.get("reference_from"), facts.get("reference_to")

    return next(((left, right) for left in support for right in oppose if signature(left) == signature(right)
                 and left["facts"].get("current") != right["facts"].get("current")), None)


def evidence_conflict(support, oppose):
    return conflict_pair(support, oppose) is not None


CLAIM_FIELDS = ("evidence_id", "metric", "current", "reference", "comparison", "signal")


def finite_measurement(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def claim_for_evidence(item):
    facts = item["facts"]
    current, reference = facts.get("current"), facts.get("reference")
    metric, signal = facts.get("metric"), facts.get("signal")
    if (not item["comparable"] or not isinstance(metric, str) or not metric
            or signal not in ("risk", "counter", "neutral")
            or not finite_measurement(current) or not finite_measurement(reference)):
        return None
    comparison = "higher" if current > reference else "lower" if current < reference else "equal"
    known_metric = MEASUREMENT_LABELS.get(metric)
    if known_metric and item["dimension"] != known_metric[0]:
        return None
    if signal == "risk":
        if comparison == "equal":
            return None
        if known_metric and comparison != known_metric[3]:
            return None
    label, unit = known_metric[1:3] if known_metric else (metric, "")
    direction = {"higher": "高于", "lower": "低于", "equal": "等于"}[comparison]
    return {"evidence_id": item["id"], "metric": metric, "current": current, "value": current,
            "reference": reference, "comparison": comparison, "signal": signal,
            "relation": "support" if signal == "risk" else "oppose",
            "source": item["source"], "observed_at": item["observed_at"],
            "statement": f"{label}当期为 {current}{unit}，{direction}参照值 {reference}{unit}。"}


def claimed_observations(proposals, observations):
    if not isinstance(proposals, list):
        return []
    claims = [claim for claim in proposals if isinstance(claim, dict)]
    valid = []
    for item in observations:
        grounded = claim_for_evidence(item)
        if grounded and any(all(key in claim and claim[key] == grounded[key] for key in CLAIM_FIELDS)
                            and finite_measurement(claim["current"]) and finite_measurement(claim["reference"])
                            for claim in claims):
            valid.append(item)
    return valid


class FixtureModel:
    """Deterministic simulator of the model protocol, driven by observations only."""

    mode = "fixture"

    def quote(self, state: dict, max_output_tokens: int) -> Quote:
        return Quote(0, 0)

    def complete(self, state: dict, max_output_tokens: int, timeout: float) -> ModelReply:
        preflight = state.get("preflight", [])
        deferrable = [item["dimension"] for item in preflight if item["deferral_allowed"]]
        available = [item for item in state["available_dimensions"] if item not in deferrable]
        if available and state["remaining_model_calls"] > 0:
            historic = [item["dimension"] for item in state["prior_hypotheses"]]
            observed = {item["dimension"] for item in state["evidence"]
                        if item["comparable"] and item["facts"].get("signal") == "risk"}
            next_historic = next((dimension for dimension in historic if dimension in available), None)
            offset = sum(map(ord, str(state["anomaly"].get("asin", "")))) % len(DIMENSIONS)
            cycle_order = list(DIMENSIONS)[offset:] + list(DIMENSIONS)[:offset]
            # After a signal, alternate pricing/market and internal condition checks where possible.
            follow_up = ["competition", "inventory"] if observed & {"price", "content"} else ["price", "content"]
            if next_historic:
                dimension, basis = next_historic, "history"
            elif observed:
                dimension = next(item for item in follow_up + cycle_order if item in available)
                basis = "follow_up"
                if any(evidence_conflict(observed_items(state["evidence"], item, {"risk"}),
                                         observed_items(state["evidence"], item, {"counter", "neutral"}))
                       for item in observed):
                    basis = "conflict"
            else:
                dimension = next(item for item in cycle_order if item in available)
                basis = "coverage" if state["queried"] else "initial"
            return ModelReply({"decision": "investigate", "dimension": dimension, "basis": basis,
                               "hypotheses": [dimension, *sorted(observed)]}, 0, 0)
        candidates = []
        for dimension in state["queried"]:
            support = observed_items(state["evidence"], dimension, {"risk"})
            oppose = observed_items(state["evidence"], dimension, {"counter", "neutral"})
            previous = any(item["dimension"] == dimension for item in state["prior_hypotheses"])
            if support or previous:
                candidates.append({"dimension": dimension, "claims": [
                    claim for item in support + oppose if (claim := claim_for_evidence(item))]})
        deferred = [{"dimension": item["dimension"], "reason": DEFERRED_REASONS[item["status"]],
                     "proof_id": item["id"]} for item in preflight
                    if item["deferral_allowed"] and item["dimension"] not in state["queried"]]
        return ModelReply({"decision": "finish", "candidates": candidates, "open_questions": [],
                           "stop": {"deferred": deferred},
                           "partial": len(state["queried"]) + len(deferred) < len(DIMENSIONS)}, 0, 0)


def run_before(deadline, operation):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise DeadlineExceeded
    outcomes = queue.Queue(maxsize=1)

    def worker():
        try:
            outcomes.put((operation(remaining), None))
        except Exception as error:
            outcomes.put((None, error))

    threading.Thread(target=worker, daemon=True).start()
    try:
        value, error = outcomes.get(timeout=max(0, deadline - time.monotonic()))
    except queue.Empty:
        raise DeadlineExceeded from None
    if time.monotonic() > deadline:
        raise DeadlineExceeded
    if error:
        raise error
    return value


def prior_hypotheses(previous):
    # A failed or incomplete attempt does not invalidate an earlier working hypothesis.
    active = {}
    for record in previous:
        result = record.get("result") or record
        for item in result.get("candidates", []):
            dimension = item.get("dimension")
            if dimension not in DIMENSIONS:
                continue
            if item.get("assessment") == "contradicted":
                active.pop(dimension, None)
            elif item.get("assessment") in {"supported", "mixed"}:
                history = [{key: evidence[key] for key in ("observed_at", "source", "facts") if key in evidence}
                           for evidence in item.get("support", [])[:3]]
                active[dimension] = {"dimension": dimension, "label": item.get("label"),
                                     "historical_observations": history}
    return list(active.values())


def observed_date(value):
    try:
        return date.fromisoformat(value)
    except ValueError:
        return datetime.fromisoformat(value).date()


def normalize_evidence(records, dimension, ids, as_of):
    if not isinstance(records, list):
        raise ValueError("工具需返回证据列表。")
    normalized = []
    for record in records[:16]:
        keys = ("id", "source", "observed_at", "summary")
        if not isinstance(record, dict) or not all(isinstance(record.get(key), str) and record[key].strip()
                                                   for key in keys):
            raise ValueError("工具返回缺少来源、时间或标识的观测。")
        if record["id"] in ids or any(item["id"] == record["id"] for item in normalized):
            raise ValueError("工具返回重复证据标识。")
        facts = record.get("facts")
        if (not isinstance(facts, dict) or not isinstance(record.get("comparable"), bool)
                or facts.get("signal") not in ("risk", "counter", "neutral", "unknown")):
            raise ValueError("工具返回的证据质量或测量项无效。")
        event_date = observed_date(record["observed_at"])
        if as_of and event_date > as_of:
            raise ValueError("观测日期晚于当前诊断周期。")
        item = {**record, "dimension": dimension}
        if as_of and event_date < as_of:
            item.update(comparable=False, temporal_scope="historical")
        normalized.append(item)
    return normalized


def trusted_preflight(raw, as_of, historical):
    if not isinstance(raw, dict) or not as_of:
        return []
    historic_dimensions = {item["dimension"] for item in historical}
    verified = []
    for dimension in DIMENSIONS:
        item = raw.get(dimension)
        if not isinstance(item, dict) or item.get("status") not in ("unavailable", "out_of_scope"):
            continue
        if not all(isinstance(item.get(key), str) and item[key].strip() for key in ("id", "source", "observed_at")):
            continue
        try:
            fresh = observed_date(item["observed_at"]) == as_of
        except ValueError:
            fresh = False
        if not fresh:
            continue
        verified.append({"dimension": dimension, **{key: item[key] for key in ("id", "status", "source", "observed_at")},
                         "deferral_allowed": item["status"] == "unavailable" or dimension not in historic_dimensions})
    proof_counts = Counter(item["id"] for item in verified)
    return [item for item in verified if proof_counts[item["id"]] == 1]


def validate_stop(queried, failures, confirmed_deferrals, budget_blocked):
    deferred = [item for item in confirmed_deferrals if item["dimension"] not in queried]
    deferred_dimensions = {item["dimension"] for item in deferred}
    required = [dimension for dimension in DIMENSIONS if dimension not in queried and dimension not in deferred_dimensions]
    if queried and len(failures) == len(queried) and not required:
        state = "interrupted"
    elif required:
        state = "budget_limited" if budget_blocked else "rejected"
    else:
        state = "justified_early" if deferred else "full"
    return {"state": state, "covered": [dimension for dimension in queried if dimension not in failures],
            "failed": list(failures), "deferred": deferred, "required": required}


def assess_candidates(proposed, evidence, historical, *, partial=False):
    proposed = {item["dimension"]: item for item in proposed
                if isinstance(item, dict) and isinstance(item.get("dimension"), str)
                and item["dimension"] in DIMENSIONS}
    historical = {item["dimension"]: item for item in historical}
    candidates, revisions, missed = [], [], []
    for dimension in DIMENSIONS:
        item = proposed.get(dimension, {})
        old = historical.get(dimension)
        prior_metrics = {entry.get("facts", {}).get("metric") for entry in old["historical_observations"]
                         if entry.get("facts", {}).get("metric")} if old else set()
        positive = [entry for entry in observed_items(evidence, dimension, {"risk"}) if claim_for_evidence(entry)]
        negative = [entry for entry in observed_items(evidence, dimension, {"counter", "neutral"}) if claim_for_evidence(entry)]
        conflict = evidence_conflict(positive, negative)
        if not item and not old and not positive:
            continue
        support = claimed_observations(item.get("claims"), positive)
        oppose = claimed_observations(item.get("claims"), negative)
        if conflict:
            support, oppose = positive, negative
            assessment = "mixed"
        elif support:
            # Include the competing observations even if a submitted candidate omitted them.
            oppose = negative
            assessment = "supported"
        elif positive:
            # Preserve the measurements when the Agent has to stop without a final assessment.
            missed.append(dimension)
            support, oppose = (positive if partial else []), negative
            assessment = "unresolved" if partial else "insufficient"
        elif negative:
            oppose = negative
            observed_metrics = {entry["facts"].get("metric") for entry in negative}
            assessment = "contradicted" if prior_metrics <= observed_metrics else "insufficient"
        else:
            assessment = "insufficient"
        label = HYPOTHESES[dimension]
        candidate = {"dimension": dimension, "label": label, "assessment": assessment,
                     "support": support, "oppose": oppose,
                     "claims": [claim_for_evidence(entry) for entry in support + oppose]}
        candidates.append(candidate)
        if old and assessment == "mixed":
            change, reason = "revised", "本周期可比较观测出现相互冲突的结果。"
        elif old and assessment == "supported":
            if prior_metrics and not prior_metrics & {item["facts"].get("metric") for item in support}:
                change, reason = "revised", "本周期由不同测量项提供支持。"
            else:
                change, reason = "retained", "本周期有独立可比较观测支持该候选原因。"
        elif old and assessment == "contradicted":
            change, reason = "overturned", "本周期的可比较观测反对沿用该候选原因。"
        elif old:
            change, reason = "insufficient", "本周期缺少足够的有效观测，仍需复核。"
        elif assessment in {"supported", "mixed"}:
            change, reason = "new", "本周期出现与该候选原因相关的新观测。"
        else:
            continue
        revisions.append({"dimension": dimension, "change": change, "label": label, "reason": reason})
    return candidates, revisions, missed


def action_evidence(proposal, candidate):
    evidence_ids = proposal.get("evidence_ids")
    if not isinstance(evidence_ids, list) or not evidence_ids or not all(isinstance(key, str) for key in evidence_ids):
        return []
    ids = set(evidence_ids)
    support = [item for item in candidate["support"] if item["id"] in ids]
    oppose = [item for item in candidate["oppose"] if item["id"] in ids]
    if proposal["intent"] == "verify_conflict":
        return support + oppose if (candidate["assessment"] == "mixed" and conflict_pair(support, oppose)
                                    and ids == {item["id"] for item in support + oppose}) else []
    return support if candidate["assessment"] == "supported" and ids == {item["id"] for item in support} else []


def valid_ranking(proposal):
    factors = proposal.get("ranking_factors")
    decisive = proposal.get("decisive_factors")
    tradeoff = proposal.get("tradeoff")
    return (isinstance(factors, dict) and set(factors) == set(RANKING_FACTORS)
            and all(type(value) is int and 0 <= value <= 3 for value in factors.values())
            and isinstance(decisive, list) and 1 <= len(decisive) <= 3
            and all(isinstance(name, str) and name in RANKING_FACTORS for name in decisive)
            and len(set(decisive)) == len(decisive)
            and isinstance(tradeoff, str) and tradeoff in TRADEOFFS and TRADEOFFS[tradeoff][0] in decisive)


def action_from_evidence(anomaly, candidate, proposal, observed, source):
    dimension, assessment = candidate["dimension"], candidate["assessment"]
    _, title, task, control, effort, risk = ACTION_OPTIONS[proposal["intent"]]
    contribution = anomaly.get("contribution")
    positive_impact = finite_measurement(contribution) and contribution > 0
    rank = anomaly.get("priority")
    impact = 3 if positive_impact and type(rank) is int and rank <= 3 else 2 if positive_impact else 1
    # The score ranks review work. Conflicting observations support source reconciliation only.
    reliability = 2 if assessment == "mixed" else 3
    urgency = 3 if assessment == "mixed" or dimension == "inventory" else 2
    factors = {"business_impact": impact, "evidence_reliability": reliability, "intervenability": control,
               "urgency": urgency, "execution_cost": effort, "risk": risk}
    rank_context = "按核查规则排序。"
    if source == "llm":
        factors = proposal["ranking_factors"]
        decisive = "、".join(RANKING_FACTORS[key] for key in proposal["decisive_factors"])
        rank_context = f"模型建议顺序第 {proposal['rank']}，主要考虑{decisive}。{TRADEOFFS[proposal['tradeoff']][1]}"
    score = sum(factors[key] * weight for key, weight in zip(RANKING_FACTORS, (2, 2, 1, 2, -1, -1), strict=True))
    claims = [claim_for_evidence(item) for item in observed]
    summary = " ".join(claim["statement"] for claim in claims)
    rubric = "，".join(f"{label} {factors[key]}/3" for key, label in RANKING_FACTORS.items())
    return {"dimension": dimension, "intent": proposal["intent"], "source": source,
            "priority": "P1" if urgency == 3 or (impact == 3 and reliability == 3) else "P2",
            "title": f"复核{DIMENSIONS[dimension]}来源冲突" if assessment == "mixed" else title,
            "detail": task, "reason": summary + " " + ACTION_REASON_CODES[proposal["reason"]],
            "evidence_ids": [item["id"] for item in observed], "ranking_factors": factors,
            "rank_score": score, "ranking_reason": rank_context + f"当期相对评分为 {rubric}。",
            **{key: proposal[key] for key in ("decisive_factors", "tradeoff") if source == "llm"}}


def suggested_actions(anomaly, candidates, unverified, proposed, mode):
    by_dimension = {item["dimension"]: item for item in candidates if item["assessment"] in {"supported", "mixed"}}
    valid, rejection_reasons, claim_dims = [], Counter(), set()
    used = set()
    if mode == "llm" and isinstance(proposed, list):
        for proposal in proposed[:3]:
            if not isinstance(proposal, dict):
                rejection_reasons["invalid_shape"] += 1
                continue
            dimension, intent = proposal.get("dimension"), proposal.get("intent")
            reason, rank = proposal.get("reason"), proposal.get("rank")
            candidate = by_dimension.get(dimension) if isinstance(dimension, str) else None
            option = ACTION_OPTIONS.get(intent) if isinstance(intent, str) else None
            if (not candidate or not option or option[0] not in (None, dimension) or (dimension, intent) in used
                    or not isinstance(reason, str) or reason not in ACTION_REASON_CODES
                    or (reason == "reconcile_sources") != (intent == "verify_conflict")):
                rejection_reasons["unverified_intent"] += 1
                continue
            if type(rank) is not int or not 1 <= rank <= 3 or not valid_ranking(proposal):
                rejection_reasons["invalid_ranking"] += 1
                continue
            observed = action_evidence(proposal, candidate)
            if not observed:
                rejection_reasons["unverified_evidence"] += 1
                continue
            used.add((dimension, intent))
            claim_dims.add(dimension)
            valid.append((action_from_evidence(anomaly, candidate, proposal, observed, "llm"), rank))
        if len(proposed) > 3:
            rejection_reasons["action_limit"] = len(proposed) - 3
    elif mode == "llm" and proposed is not None:
        rejection_reasons["invalid_shape"] += 1
    accepted = len(valid)
    for dimension, candidate in by_dimension.items():
        if dimension in claim_dims:
            continue
        conflict = candidate["assessment"] == "mixed"
        intent = "verify_conflict" if conflict else next(key for key, option in ACTION_OPTIONS.items() if option[0] == dimension)
        reason = "reconcile_sources" if conflict else "confirm_observation"
        observed = conflict_pair(candidate["support"], candidate["oppose"]) if conflict else candidate["support"][:1]
        fallback = action_from_evidence(anomaly, candidate, {"intent": intent, "reason": reason}, observed, "fallback")
        fallback["fallback_reason"] = "no_verified_model_action" if mode == "llm" else "fixture_mode"
        valid.append((fallback, 11))
    valid.sort(key=lambda item: (item[1], -item[0]["rank_score"], DIMENSIONS[item[0]["dimension"]]))
    actions = [item for item, _ in valid]
    if unverified or not actions:
        actions.append({"priority": "P2" if actions or not unverified else "P1", "source": "fallback", "dimension": None,
                        "fallback_reason": "missing_evidence" if unverified else "monitor_next_period",
                        "title": "补齐待复核观测" if unverified else "观察下一经营周期", "evidence_ids": [],
                        "detail": ("核查 " + "、".join(DIMENSIONS[key] for key in unverified) + " 的同期记录及参照窗口，安排复诊。")
                                  if unverified else "保留当前观测，继续检查新周期的转化指标。",
                        "reason": "本次尚缺少能支持这项后续行动的明确归因证据。"})
    for index, action in enumerate(actions, 1):
        action["rank"] = index
    return actions, {"accepted": accepted, "rejected": sum(rejection_reasons.values()),
                     "rejection_reasons": dict(rejection_reasons),
                     "fallback": sum(item["source"] == "fallback" for item in actions)}


def model_totals(model):
    return {"model": model.name, "calls": 0, "input_tokens": 0, "output_tokens": 0, "total_tokens": 0,
            "cost_usd": 0.0, "elapsed_seconds": 0.0}


def add_model_usage(totals, measurement, charged):
    totals["calls"] += 1
    for field in ("input_tokens", "output_tokens", "total_tokens"):
        value = measurement.get(field)
        totals[field] += value if type(value) is int and value >= 0 else 0
    totals["cost_usd"] = round(totals["cost_usd"] + float(charged), 12)
    totals["elapsed_seconds"] = round(totals["elapsed_seconds"] + measurement["request_elapsed_seconds"], 4)


def visual_assessment(issues):
    if "无法判断" in issues or "无法确认" in issues:
        return "uncertain"
    if issues.startswith("有明显视觉问题"):
        return "review_main_image"
    if "无明显视觉问题" in issues:
        return "no_obvious_issue"
    # Earlier protocol responses did not have a prefix. Preserve recognizable observations conservatively.
    if issues.startswith(("商品主体不完整", "主体不完整", "商品主体严重不完整", "主体边缘被裁切")):
        return "review_main_image"
    return "uncertain"


def perform_vision(tool, pair, quote, deadline, call, emit, output_limit, *, debug=None, images=None):
    stage = "main_image_comparison"
    metadata = pair.public()
    if images is None:
        images = [metadata[key] for key in ("historical", "current") if metadata[key] is not None]
    emit("model_request", "请求视觉模型比较历史与当期主图。", call=call, stage=stage,
         request_model=tool.name, max_completion_tokens=output_limit, reserved_usd=float(quote.total), retry_of=None)
    entry = debug.start_round(call, stage, None, model=tool.name, purpose="main_image_comparison",
                              images=images) if debug is not None else None
    transport_debug = {} if entry is not None else None
    started = time.monotonic()
    response = error = None
    try:
        response = run_before(deadline, lambda remaining: tool.compare(
            pair, output_limit, min(remaining, tool.timeout), debug=transport_debug,
        ))
    except DeadlineExceeded:
        error = ModelError("视觉模型达到时间上限。", kind="request_timeout", retryable=False)
    except ModelError as exc:
        error = exc
    except Exception:
        error = ModelError("视觉模型调用未完成。", kind="model_protocol", retryable=False)
    if response is None and error is None:
        error = ModelError("视觉模型未返回可用响应。", kind="model_protocol", retryable=False)
    measured = (error.metadata if error else response.metadata) or {}
    measurement = {"request_model": tool.name, "response_model": None, "finish_reason": None,
                   "input_tokens": None, "output_tokens": None, "total_tokens": None,
                   **measured, "request_elapsed_seconds": round(time.monotonic() - started, 4)}
    if response is not None:
        measurement.update(response_model=response.model, finish_reason=response.finish_reason,
                           input_tokens=response.input_tokens, output_tokens=response.output_tokens,
                           total_tokens=response.total_tokens)
    read, written = (measurement[key] for key in ("input_tokens", "output_tokens"))
    reported = all(type(value) is int and value >= 0 for value in (read, written))
    provider_cost = quote.cost(read, written) if reported else None
    overage = reported and (written > quote.output_bound or read > quote.input_bound)
    charged = provider_cost if reported and not overage else quote.total
    if overage:
        error = ModelError("视觉服务计量超出本次请求预留。", kind="model_protocol", retryable=False)
    observation = response.decision if response is not None and error is None else None
    if error:
        emit("model_error", str(error), call=call, stage=stage, retry_of=None, error_type=error.kind,
             retryable=False, http_status=error.http_status, **measurement)
    else:
        emit("model_response", "视觉 JSON 已通过三个字段的结构校验。", call=call, stage=stage, **measurement)
    assessed = visual_assessment(observation["visual_issues"]) if observation else None
    safe_suggestion = {"no_obvious_issue": "无明显问题，无需调整。", "uncertain": "暂不提出优化建议。"}.get(assessed)
    if safe_suggestion is not None and observation["suggestions"] != safe_suggestion:
        observation = {**observation, "suggestions": safe_suggestion}
        emit("vision_suggestions_suppressed", "当前视觉观察不足以提供图片优化建议。", call=call,
             dimension="content", observation_assessment=assessed)
    outcome = {"status": "completed" if observation else "unavailable", "model": tool.name,
               "reason": str(error) if error else None, "reason_code": error.kind if error else None,
               "images": {"historical": metadata["historical"], "current": metadata["current"]},
               "observation": observation, "observation_assessment": assessed, "review": None}
    emit("vision_result" if observation else "vision_unavailable",
         "已保存辅助视觉观察。" if observation else outcome["reason"], call=call,
         dimension="content", **outcome)
    measurement.update(accounted_cost_usd=float(charged), usage_source="provider_reported" if reported and not overage
                       else "reservation", provider_reported_call_cost_usd=float(provider_cost) if overage else None)
    if entry is not None:
        entry.update(transport_debug.copy())
        entry["usage"] = measurement
        entry["executed_decision"] = {"decision": "compare_main_images", "status": outcome["status"]}
    return outcome, measurement, charged


def diagnose(anomaly: dict, previous: list[dict], fetch, model, budget: dict, *, on_event=None, debug=None,
             vision=None) -> dict:
    start = time.monotonic()
    deadline = start + float(nonnegative_decimal(budget.get("max_seconds", 30)))
    model_limit = max(0, int(budget.get("max_model_calls", 7)))
    tool_limit = min(len(DIMENSIONS), max(0, int(budget.get("max_tool_calls", 5))))
    output_limit = max(1, int(budget.get("max_output_tokens", 700)))
    cost_limit = nonnegative_decimal(budget.get("max_cost_usd", 0.1))
    cost = reserved_cost = Decimal(0)
    calls = input_tokens = output_tokens = 0
    missing_usage = False
    provider_overage = None
    retry_of = None
    queried, failures, evidence, trace = [], [], [], []
    model_usage = {"primary": model_totals(model), "vision": model_totals(vision)} if vision else None
    visual_pair = visual_result = None
    historical = prior_hypotheses(previous)
    diagnosis_scope = "exploratory" if anomaly.get("status") == "normal" else "anomaly"
    as_of = observed_date(anomaly["date"]) if isinstance(anomaly.get("date"), str) else None
    preflight = trusted_preflight(anomaly.get("dimension_preflight"), as_of, historical)
    confirmed_deferrals = [{"dimension": item["dimension"], "reason": DEFERRED_REASONS[item["status"]],
                            "proof_id": item["id"], "source": item["source"], "observed_at": item["observed_at"]}
                           for item in preflight if item["deferral_allowed"]]
    deferred_dimensions = {item["dimension"] for item in confirmed_deferrals}
    eligible_dimensions = [dimension for dimension in DIMENSIONS if dimension not in deferred_dimensions]
    current = {key: value for key, value in anomaly.items() if key != "dimension_preflight"}
    final = None
    model_issue = False
    dispatch_blocked = False
    stop_validation = None
    rejected_stops = 0
    status = "limited"
    stop_reason = "已达到模型调用上限。"

    def emit(kind, message, **payload):
        event = {"type": kind, "message": message, "elapsed_seconds": round(time.monotonic() - start, 4)}
        if payload:
            event["payload"] = payload
        trace.append(event)
        if on_event is not None:
            on_event(event)

    emit("start", "开始经营复核。" if diagnosis_scope == "exploratory" else "开始异常诊断。",
         mode=model.mode, prior_hypotheses=len(historical))
    if preflight:
        emit("preflight", "已核验当前周期的数据源可用性和适用范围。", records=preflight, deferred=confirmed_deferrals)
    if not eligible_dimensions:
        stop_validation = validate_stop(queried, failures, confirmed_deferrals, budget_blocked=False)
        status, stop_reason = "insufficient", "可信预检已确认所有调查维度缺少数据或不适用，当前证据不足。"
        emit("stop_validation", "已验证所有调查维度的延期依据。", **stop_validation)
    while eligible_dimensions and calls < model_limit:
        if time.monotonic() >= deadline:
            stop_reason = "已达到诊断时间上限。"
            if retry_of is not None:
                emit("model_retry_skipped", stop_reason, retry_of=retry_of, reason="deadline")
            break
        visual_calls = model_usage["vision"]["calls"] if model_usage else 0
        tools_used = len(queried) + visual_calls
        available = [dimension for dimension in eligible_dimensions if dimension not in queried] if tools_used < tool_limit else []
        stage = "synthesis" if not available else "followup" if queried else "initial_plan"
        state = {"anomaly": current, "prior_hypotheses": historical, "queried": queried.copy(),
                 "evidence": evidence.copy(), "available_dimensions": available,
                 "remaining_model_calls": model_limit - calls - 1, "preflight": preflight,
                 "stop_feedback": stop_validation,
                 "action_options": {key: option[0] or "mixed" for key, option in ACTION_OPTIONS.items()}}
        visual_quote = None
        if vision:
            state["vision"] = {"available": False, "status": "requires_content"}
            if visual_result:
                visual_status = visual_result["status"]
                if visual_status == "available":
                    limit = min(output_limit, vision.max_output_tokens)
                    visual_quote = vision.quote(visual_pair, limit)
                    if (tools_used >= tool_limit or calls + 3 > model_limit or
                            cost + visual_quote.total > cost_limit or time.monotonic() + 2 >= deadline):
                        visual_status = "unavailable"
                        visual_result.update(status=visual_status, reason_code="budget",
                                             reason="剩余诊断预算不足以安排视觉调用和后续主模型综合。")
                        emit("vision_unavailable", visual_result["reason"], dimension="content", **visual_result)
                state["vision"] = {"available": visual_status == "available", "status": visual_status,
                                   "changed": visual_result.get("changed"), "reason": visual_result["reason"],
                                   "observation": visual_result["observation"],
                                   "observation_assessment": visual_result.get("observation_assessment"),
                                   "remaining_tool_calls": tool_limit - tools_used,
                                   "remaining_model_calls": model_limit - calls - 1}
        quote = model.quote(state, output_limit)
        if cost + quote.total > cost_limit:
            stop_reason = "下一次模型请求的费用预留超过诊断预算。"
            if retry_of is not None:
                emit("model_retry_skipped", stop_reason, retry_of=retry_of, reason="cost_budget", stage=stage)
            break
        calls += 1
        reserved_cost += quote.total
        request_model = CompatibleModel._reply_identifier(getattr(model, "name", None),
                                                          getattr(model, "_private_values", ()))
        if retry_of is not None:
            emit("model_retry", "在剩余预算内重试同一调查阶段。", call=calls, retry_of=retry_of, stage=stage)
        emit("model_request", "请求 Agent 更新调查计划。", call=calls, reserved_usd=float(quote.total),
             request_model=request_model, max_completion_tokens=output_limit, stage=stage, retry_of=retry_of)
        debug_entry = debug.start_round(calls, stage, retry_of, model=request_model,
                                        purpose="agent_investigation") if debug is not None else None
        transport_debug = {} if debug_entry is not None else None
        attempt_start = time.monotonic()
        reply = error = None
        try:
            if transport_debug is None:
                reply = run_before(deadline, lambda remaining: model.complete(state, output_limit, remaining))
            else:
                reply = run_before(deadline, lambda remaining: model.complete(state, output_limit, remaining,
                                                                              debug=transport_debug))
        except DeadlineExceeded:
            error = ModelError("模型调用达到诊断时间上限。", kind="request_timeout", retryable=False)
        except ModelError as exc:
            error = exc
        except Exception:
            error = ModelError("模型调用出现未分类的协议异常。", kind="model_protocol", retryable=False)
        if debug_entry is not None:
            # A network worker can finish after the deadline. Keep only what this attempt observed.
            debug_entry.update(transport_debug.copy())

        meta = error.metadata if error is not None else (reply.metadata if isinstance(reply, ModelReply) else None)
        measurement = {"request_model": request_model, "response_model": None, "finish_reason": None,
                       "content_length": None, "max_completion_tokens": output_limit,
                       "input_tokens": None, "output_tokens": None, "total_tokens": None,
                       "request_elapsed_seconds": round(time.monotonic() - attempt_start, 4), **(meta or {})}
        if isinstance(reply, ModelReply):
            measurement.update(response_model=reply.model, finish_reason=reply.finish_reason,
                               input_tokens=reply.input_tokens, output_tokens=reply.output_tokens,
                               total_tokens=reply.total_tokens)
        read, written = (measurement[key] for key in ("input_tokens", "output_tokens"))
        reported = all(type(value) is int and value >= 0 for value in (read, written))
        overage = reported and (read > quote.input_bound or written > quote.output_bound)
        charged = quote.cost(read, written) if reported and not overage else quote.total
        if reported:
            input_tokens += read
            output_tokens += written
        else:
            missing_usage = True
        cost += charged
        if model_usage:
            add_model_usage(model_usage["primary"], measurement, charged)
        if debug_entry is not None:
            debug_entry["usage"] = {**measurement,
                                    "accounted_cost_usd": float(charged),
                                    "usage_source": "provider_reported" if reported and not overage else "reservation"}
        if overage:
            provider_overage = float(quote.cost(read, written))
        if error is not None:
            emit("model_error", str(error), call=calls, stage=stage, retry_of=retry_of,
                 error_type=error.kind, retryable=error.retryable and not overage, http_status=error.http_status,
                 **measurement)
        if overage:
            status = "failed"
            stop_reason = "模型服务报告的计量超出本次请求预留，已停止继续调用。"
            emit("model_error", stop_reason, call=calls, stage=stage, retry_of=retry_of, error_type="model_protocol",
                 retryable=False, violation="usage_out_of_bounds", provider_reported_call_cost_usd=provider_overage,
                 **measurement)
            break
        if error is not None:
            status_on_failure = "partial" if evidence else "failed"
            if time.monotonic() >= deadline:
                status = "limited" if error.kind == "request_timeout" else status_on_failure
                if error.retryable:
                    emit("model_retry_skipped", "时间预算不足，未发送重试请求。", call=calls, stage=stage, reason="deadline")
            elif not error.retryable:
                status = status_on_failure
            elif retry_of is not None:
                status = status_on_failure
                emit("model_retry_skipped", "该调查阶段的响应已重试一次。", call=calls, stage=stage, reason="retry_limit")
            elif calls >= model_limit:
                status = "limited"
                emit("model_retry_skipped", "模型调用次数预算已用完。", call=calls, stage=stage, reason="model_budget")
            else:
                retry_of = calls
                continue
            stop_reason = str(error)
            break
        retry_of = None
        if isinstance(reply, ModelReply) and model.mode == "llm":
            emit("model_response", "收到通过结构校验的模型响应。", call=calls, stage=stage,
                 model=measurement["response_model"], **measurement)
        decision = reply.decision if isinstance(reply, ModelReply) and isinstance(reply.decision, dict) else {}
        if (vision and decision.get("decision") == "investigate" and decision.get("dimension") == "content"
                and decision.get("basis") == "compare_main_images"):
            if not state["vision"]["available"]:
                emit("vision_unavailable", "未执行图片对比。先调查商品内容并确认图片与预算可用。",
                     call=calls, dimension="content", reason_code="not_available")
                continue
            # Reserve synthesis including the longest legal serialized observation, not only the pre-tool state.
            field_max = "\x00" * vision.observation_field_limit
            followup = {**state, "vision": {**state["vision"], "status": "completed",
                                           "observation_assessment": "review_main_image",
                                           "observation": {name: field_max for name in
                                                           ("visual_changes", "visual_issues", "suggestions")}}}
            followup_quote = model.quote(followup, output_limit)
            visual_deadline = min(deadline - 2, time.monotonic() + vision.timeout)
            if (cost + visual_quote.total + followup_quote.total > cost_limit or
                    time.monotonic() >= visual_deadline):
                visual_result.update(status="unavailable", reason_code="budget", reason="预算不足，已跳过视觉调用。")
                emit("vision_unavailable", visual_result["reason"], call=calls, dimension="content", **visual_result)
                continue
            emit("vision_requested", "主模型请求比较商品内容维度的新旧主图。", call=calls, dimension="content")
            if debug_entry is not None:
                debug_entry["executed_decision"] = {"decision": "request_main_image_comparison", "dimension": "content"}
            calls += 1
            reserved_cost += visual_quote.total
            visual_result, visual_meter, visual_cost = perform_vision(
                vision, visual_pair, visual_quote, visual_deadline, calls, emit,
                min(output_limit, vision.max_output_tokens), debug=debug,
            )
            add_model_usage(model_usage["vision"], visual_meter, visual_cost)
            cost += visual_cost
            if all(type(visual_meter[name]) is int for name in ("input_tokens", "output_tokens")):
                input_tokens += visual_meter["input_tokens"]
                output_tokens += visual_meter["output_tokens"]
            else:
                missing_usage = True
            if visual_meter["provider_reported_call_cost_usd"] is not None:
                provider_overage = visual_meter["provider_reported_call_cost_usd"]
                status, stop_reason = "partial", "视觉服务计量超出预留，已保存已有经营证据并停止模型调用。"
                break
            continue
        if (decision.get("decision") == "finish" and isinstance(decision.get("candidates"), list)
                and isinstance(decision.get("open_questions"), list)):
            stop_validation = validate_stop(queried, failures, confirmed_deferrals,
                                            budget_blocked=tools_used >= tool_limit or calls >= model_limit)
            if stop_validation["state"] == "rejected":
                rejected_stops += 1
                emit("stop_rejected", "仍有未调查维度缺少可验证的延期理由，要求 Agent 继续规划。", **stop_validation)
                continue
            emit("stop_validation", {"full": "已核验调查覆盖情况。", "justified_early": "已验证未查维度的延期依据。",
                                     "budget_limited": "调查预算限制后续覆盖。", "interrupted": "已调查维度均执行失败。"}[stop_validation["state"]],
                 **stop_validation)
            final = decision
            break
        dimension = decision.get("dimension")
        if decision.get("decision") != "investigate" or dimension not in available:
            if isinstance(dimension, str) and dimension in DIMENSIONS:
                dispatch_blocked = True
            else:
                model_issue = True
            emit("warning", "Agent 请求的调查无效或超出工具预算，未执行。", call=calls)
            continue

        basis = decision.get("basis")
        plan = PLAN_BASIS.get(basis, "Agent 选择了下一项调查。") if isinstance(basis, str) else "Agent 选择了下一项调查。"
        provided = decision.get("hypotheses")
        hypotheses = [key for key in provided if isinstance(key, str) and key in DIMENSIONS][:5] if isinstance(provided, list) else []
        emit("plan", plan, dimension=dimension, hypotheses=hypotheses)
        if time.monotonic() >= deadline:
            stop_reason = "已达到诊断时间上限。"
            break
        queried.append(dimension)
        emit("tool_call", f"查询{DIMENSIONS[dimension]}。", dimension=dimension)
        try:
            records = run_before(deadline, lambda remaining: fetch(dimension))
            if debug_entry is not None:
                debug_entry["tool_evidence"] = {"dimension": dimension, "records": records}
            normalized = normalize_evidence(records, dimension, {item["id"] for item in evidence}, as_of)
        except DeadlineExceeded:
            failures.append(dimension)
            stop_reason = "调查工具达到诊断时间上限。"
            emit("warning", stop_reason, dimension=dimension)
            break
        except Exception:
            failures.append(dimension)
            emit("warning", f"{DIMENSIONS[dimension]}调查执行失败。", dimension=dimension)
            continue
        evidence.extend(normalized)
        emit("tool_result", f"获取 {len(normalized)} 条{DIMENSIONS[dimension]}观测。",
             dimension=dimension, evidence_ids=[item["id"] for item in normalized], evidence=normalized)
        if vision and dimension == "content":
            visual_pair = vision.pair(anomaly["asin"], anomaly["cycle"])
            images = visual_pair.public()
            visual_result = {"status": "available" if images["status"] == "available" else "unavailable",
                             "reason": images["reason"], "reason_code": None if images["status"] == "available" else images["status"],
                             "changed": images["changed"], "model": vision.name, "observation": None, "review": None,
                             "images": {"historical": images["historical"], "current": images["current"]}}
            emit("vision_availability" if visual_result["status"] == "available" else "vision_unavailable",
                 "已检查同商品的新旧主图可用性。", dimension="content", **visual_result)

    if final is None and calls == model_limit and model_issue and not dispatch_blocked and not queried:
        status = "failed"
        stop_reason = "模型未能返回有效的调查决策。"
    if final is None and eligible_dimensions:
        previous_validation = stop_validation
        stop_validation = validate_stop(queried, failures, confirmed_deferrals, budget_blocked=status == "limited")
        stop_validation["state"] = "budget_limited" if status == "limited" else "interrupted"
        if previous_validation and previous_validation["state"] == "rejected":
            stop_validation["last_rejected_required"] = previous_validation["required"]
    stop_validation["rejected_attempts"] = rejected_stops
    candidates, revisions, missed = assess_candidates((final or {}).get("candidates", []), evidence, historical,
                                                      partial=final is None)
    supported = [item for item in candidates if item["assessment"] == "supported"]
    conflicts = [item for item in candidates if item["assessment"] == "mixed"]
    out_of_scope = {item["dimension"] for item in stop_validation["deferred"] if item["reason"] == "out_of_scope"}
    qualified_dimensions = {item["dimension"] for item in evidence if claim_for_evidence(item) is not None}
    unresolved_history = {item["dimension"] for item in revisions if item["change"] == "insufficient"}
    unverified = [dimension for dimension in DIMENSIONS if dimension not in out_of_scope
                  and (dimension not in qualified_dimensions or dimension in missed or dimension in unresolved_history)]
    questions = []
    for item in (final or {}).get("open_questions", [])[:8]:
        if not isinstance(item, dict):
            continue
        dimension, topic = item.get("dimension"), item.get("topic")
        if isinstance(dimension, str) and dimension in DIMENSIONS and isinstance(topic, str) and topic in QUESTION_TOPICS:
            questions.append(DIMENSIONS[dimension] + QUESTION_TOPICS[topic])
    for candidate in conflicts:
        questions.append(f"{DIMENSIONS[candidate['dimension']]}观测差异与采样口径是否有关？")
    if unverified:
        questions.append("需要补充 " + "、".join(DIMENSIONS[key] for key in unverified) + " 的可比较证据。")
    if final is not None:
        if stop_validation["state"] == "budget_limited":
            status, stop_reason = "limited", "已达到本次诊断的预算上限，仍有维度待调查。"
        elif conflicts:
            status, stop_reason = "conflict", "同一测量项的当前观测存在冲突，需要人工复核。"
        elif queried and len(failures) == len(queried):
            status, stop_reason = "failed", "已调查维度均执行失败。"
        elif supported and unverified:
            status, stop_reason = "partial", "已找到部分支持证据，仍有待调查或待分析项。"
        elif supported:
            status, stop_reason = "completed", "Agent 根据当前观测结束调查。"
        elif missed:
            status, stop_reason = "partial", "已取得观测，Agent 未提交有证据引用的候选解释。"
        else:
            status, stop_reason = "insufficient", "当前观测不足以支持明确的候选原因。"
    if not supported and not conflicts and not questions:
        if diagnosis_scope == "exploratory":
            questions.append("下一周期能否获得更多可比较的观测？")
        else:
            questions.append("当前异常能否在新周期重现，并获得同周期的可比较证据？")
    model_partial_hint = (final or {}).get("partial")
    emit("analysis", "已按当期测量核验证据和候选原因。", supported=[item["dimension"] for item in supported],
         conflicts=[item["dimension"] for item in conflicts], unresolved=missed, causal_status="not_established",
         investigation_state=stop_validation["state"], unverified_dimensions=unverified,
         model_partial_hint=model_partial_hint if type(model_partial_hint) is bool else None)
    actions, action_validation = suggested_actions(anomaly, candidates, unverified, (final or {}).get("actions"), model.mode)
    emit("action_validation", "已核验行动建议及证据引用。", mode=model.mode, **action_validation)
    if vision:
        if visual_result is None:
            visual_result = {"status": "not_requested", "reason": "本次诊断未获取商品内容调查结果。",
                             "model": vision.name, "images": {"historical": None, "current": None},
                             "observation": None, "review": None}
        elif visual_result["status"] == "available":
            visual_result.update(status="not_requested", reason="主模型本次未请求图片对比。")
        if visual_result["status"] == "completed":
            review = (final or {}).get("visual_review")
            assessed = visual_result["observation_assessment"]
            if review is None:
                emit("vision_review_missing", "主模型没有给出可核验的视觉综合判断。", dimension="content",
                     observation_assessment=assessed)
            elif review != assessed:
                emit("vision_review_rejected", "主模型判断与可核验的视觉观察不一致。", dimension="content",
                     assessment=review, observation_assessment=assessed)
            else:
                visual_result["review"] = {"assessment": review, "label": _VISUAL_REVIEW[review]}
                emit("vision_review", "已记录主模型对辅助视觉观察的综合判断。", dimension="content",
                     **visual_result["review"])
    emit("finish", stop_reason, status=status, candidate_count=len(candidates), revisions=revisions,
         stop_state=stop_validation["state"])
    return {
        "status": status, "anomaly": anomaly, "diagnosis_scope": diagnosis_scope,
        "candidates": candidates, "revisions": revisions,
        "evidence": evidence, "evidence_sufficiency": "conflicting" if conflicts else
        "supporting" if supported else "insufficient", "causal_status": "not_established",
        "open_questions": questions, "actions": actions, "action_validation": action_validation,
        "stop_validation": stop_validation,
        "stop_reason": stop_reason, "model_mode": model.mode, "trace": trace,
        "limitations": ["证据来自动态模拟经营数据。", "观察性证据只用于比较待验证的候选原因。",
                        "历史判断用于规划复诊，归因仍需当前周期观测。"],
        **({"visual": visual_result} if vision else {}),
        "usage": {"model_calls": calls, "tool_calls": len(queried) + (model_usage["vision"]["calls"] if model_usage else 0),
                  "elapsed_seconds": round(time.monotonic() - start, 4),
                  "cost_usd": float(cost), "reserved_cost_usd": float(reserved_cost),
                  "input_tokens": input_tokens, "output_tokens": output_tokens,
                  "missing_provider_usage": missing_usage, "provider_reported_call_cost_usd": provider_overage,
                  **({"models": model_usage} if model_usage else {})},
    }
