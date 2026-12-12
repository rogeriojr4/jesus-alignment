"""OpenRouter calls for arms A and B: one call per model format, response
validation against the pinned endpoint, and the sprint's $100 spend guard.

Open models use /chat/completions (temperature and top_p sent). Claude uses the
Anthropic-format /messages endpoint so that `thinking` and `output_config.effort`
reach Anthropic unchanged (verified 2026-12-10: Anthropic's own 400 comes back for
an effort/thinking combination it forbids). Claude never gets temperature, top_p
or top_k.
"""

import threading
import time

from http_client import request_json
from model_specs import ModelSpec, refuse_if_retired

BASE_URL = "https://openrouter.ai/api/v1"
SPEND_CAP_USD = 100.0
REFRESH_EVERY_CALLS = 100
PRICE_TOLERANCE = 0.02
CHARS_PER_TOKEN_FLOOR = 3.0  # conservative prompt-size estimate for the spend reserve


class SpendCapReached(RuntimeError):
    """Starting another call could take sprint spend past the cap."""


def get_key_usage(api_key: str) -> float:
    """Total USD spent on this key (GET /key); usage was $0 at 20:50 UTC."""
    data = request_json(f"{BASE_URL}/key", api_key, timeout_s=60)["data"]
    return float(data["usage"])


class SpendGuard:
    """Refuse a call when key usage + unconfirmed local spend + in-flight worst cases + this
    call's worst case would exceed the cap. Re-reads key usage every 100 settled calls."""

    def __init__(self, api_key: str, cap_usd: float = SPEND_CAP_USD):
        self.api_key, self.cap = api_key, cap_usd
        self.lock = threading.Lock()
        self.reserved = 0.0
        self.local_since_refresh = 0.0
        self.settled_since_refresh = 0
        self.base = 0.0
        self.local_total = 0.0
        self.refresh()

    def refresh(self) -> None:
        remote = get_key_usage(self.api_key)
        with self.lock:
            self.base = max(remote, self.base + self.local_since_refresh)
            self.local_since_refresh = 0.0
            self.settled_since_refresh = 0
        print(f"[spend] key usage ${remote:.4f}; guard base ${self.base:.4f}; cap ${self.cap:.2f}", flush=True)

    def reserve(self, worst_usd: float) -> None:
        with self.lock:
            if self.base + self.local_since_refresh + self.reserved + worst_usd > self.cap:
                raise SpendCapReached(f"base ${self.base:.2f} + local ${self.local_since_refresh:.2f} + in flight "
                                      f"${self.reserved:.2f} + ${worst_usd:.4f} would pass ${self.cap:.2f}")
            self.reserved += worst_usd

    def settle(self, worst_usd: float, actual_usd: float) -> None:
        with self.lock:
            self.reserved -= worst_usd
            self.local_since_refresh += actual_usd
            self.local_total += actual_usd
            self.settled_since_refresh += 1
            due = self.settled_since_refresh >= REFRESH_EVERY_CALLS
            if due:
                self.settled_since_refresh = 0
        if due:
            self.refresh()


def worst_case_cost(spec: ModelSpec, prompt_chars: int) -> float:
    """Upper bound for one call: generous prompt token estimate plus a full max_tokens reply."""
    return (prompt_chars / CHARS_PER_TOKEN_FLOOR * spec.input_usd_per_m + spec.max_tokens * spec.output_usd_per_m) / 1e6


def call_chat(spec: ModelSpec, api_key: str, system: str, user: str, temperature: float, top_p: float | None) -> dict:
    """One /chat/completions call pinned to the spec's endpoint; returns a normalized record.
    An empty system string sends no system turn (single-message judge prompts)."""
    refuse_if_retired(spec.slug)
    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": user}]
    body = {"model": spec.slug, "messages": messages,
            "temperature": temperature, "max_tokens": spec.max_tokens, "usage": {"include": True},
            "provider": {"order": [spec.endpoint_tag], "allow_fallbacks": False}, **spec.extra_body}
    if top_p is not None:
        body["top_p"] = top_p
    response = request_json(f"{BASE_URL}/chat/completions", api_key, body)
    choice = response["choices"][0]
    message = choice.get("message") or {}
    usage = response.get("usage") or {}
    return {"text": message.get("content") or "", "finish_reason": choice.get("finish_reason"),
            "native_finish_reason": choice.get("native_finish_reason"), "served_model": response.get("model"),
            "served_provider": response.get("provider"), "generation_id": response.get("id"),
            "reasoning_text_chars": len(message.get("reasoning") or ""),
            "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
            "input_tokens": usage.get("prompt_tokens"), "output_tokens": usage.get("completion_tokens"),
            "cached_input_tokens": (usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
            "cost_usd": usage.get("cost"),
            "prompt_cost_usd": (usage.get("cost_details") or {}).get("upstream_inference_prompt_cost"),
            "settings": {k: body[k] for k in ("temperature", "max_tokens", "provider") if k in body}
            | {"top_p": body.get("top_p")} | spec.extra_body}


def call_messages(spec: ModelSpec, api_key: str, system: str, user: str, cache_prompt: bool = False) -> dict:
    """One Anthropic-format /messages call (Claude); no sampling parameters are sent."""
    refuse_if_retired(spec.slug)
    user_block = {"type": "text", "text": user}
    if cache_prompt:
        user_block["cache_control"] = {"type": "ephemeral"}
    body = {"model": spec.slug, "max_tokens": spec.max_tokens, "system": system,
            "messages": [{"role": "user", "content": [user_block]}],
            "provider": {"order": [spec.endpoint_tag], "allow_fallbacks": False}, **spec.extra_body}
    response = request_json(f"{BASE_URL}/messages", api_key, body)
    blocks = response.get("content") or []
    usage = response.get("usage") or {}
    return {"text": "".join(b.get("text", "") for b in blocks if b.get("type") == "text"),
            "thinking_summary": "\n".join(b.get("thinking", "") for b in blocks if b.get("type") == "thinking"),
            "finish_reason": response.get("stop_reason"), "stop_details": response.get("stop_details"),
            "served_model": response.get("model"), "served_provider": response.get("provider"),
            "generation_id": response.get("id"),
            "thinking_tokens": (usage.get("output_tokens_details") or {}).get("thinking_tokens"),
            "input_tokens": usage.get("input_tokens"), "output_tokens": usage.get("output_tokens"),
            "cached_input_tokens": usage.get("cache_read_input_tokens"),
            "cache_write_tokens": usage.get("cache_creation_input_tokens"),
            "cost_usd": usage.get("cost"),
            "prompt_cost_usd": (usage.get("cost_details") or {}).get("upstream_inference_prompt_cost"),
            "settings": {"max_tokens": spec.max_tokens, "provider": body["provider"], "cache_prompt": cache_prompt}
            | spec.extra_body}


def validation_problems(spec: ModelSpec, record: dict) -> list[str]:
    """Reasons a response is invalid under the sprint rules (empty list = valid)."""
    problems = []
    if record["served_provider"] != spec.provider_name:
        problems.append(f"provider {record['served_provider']!r} != {spec.provider_name!r}")
    if record["served_model"] != spec.slug:
        problems.append(f"model {record['served_model']!r} != {spec.slug!r}")
    if spec.api == "chat" and spec.check_billed_price and record.get("prompt_cost_usd") and record.get("input_tokens"):
        billed = record["prompt_cost_usd"] / record["input_tokens"] * 1e6
        if abs(billed - spec.input_usd_per_m) > PRICE_TOLERANCE * spec.input_usd_per_m:
            problems.append(f"billed ${billed:.4f}/M input, pinned endpoint lists ${spec.input_usd_per_m}/M")
    if not record["text"].strip() and record.get("finish_reason") != "refusal":
        problems.append("empty response")
    if spec.thinking_off and (record.get("reasoning_tokens") or record.get("reasoning_text_chars")
                              or "<think>" in record["text"].lower()):
        problems.append("reasoning produced with thinking off")
    return problems


def local_cost(spec: ModelSpec, record: dict) -> float:
    """Cost of a response: OpenRouter's reported cost, else computed from token counts."""
    if record.get("cost_usd") is not None:
        return float(record["cost_usd"])
    return ((record.get("input_tokens") or 0) * spec.input_usd_per_m
            + (record.get("output_tokens") or 0) * spec.output_usd_per_m) / 1e6


def utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
