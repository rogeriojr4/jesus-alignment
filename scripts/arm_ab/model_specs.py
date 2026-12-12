"""Models, pinned OpenRouter endpoints and call settings for arms A and B.

Endpoints were read from GET /api/v1/models/{id}/endpoints on 2026-12-10 (about
21:00 UTC): for each open model, the cheapest endpoint serving bf16 or fp8. The
endpoint tag goes in provider.order with allow_fallbacks false; a probe on
2026-12-10 confirmed that the billed prompt price of each tag matches the listed
price, which is what validate_open_response checks on every call.

Arm-A candidate order (docs/sprint-preregistration.md) with the 20:55 UTC ruling
in runs/S-001/rulings.md: a 70B Llama runs only if one bf16/fp8 provider prices
it under $0.25/M input.
- llama-3.1-70b-instruct: SKIPPED. Its only endpoint is Amazon Bedrock with
  quantization "unknown" at $0.72/M input; no bf16/fp8 provider exists at all.
- llama-3.3-70b-instruct: eligible. DeepInfra "turbo" (fp8) at $0.10/M input.
"""

from dataclasses import dataclass, field

MAX_TOKENS_OPEN_PRECHECK = 8000


@dataclass(frozen=True)
class ModelSpec:
    """One model as called through OpenRouter."""
    slug: str
    endpoint_tag: str  # value placed in provider.order
    provider_name: str  # expected `provider` in the response
    quantization: str
    input_usd_per_m: float
    output_usd_per_m: float
    max_tokens: int
    api: str = "chat"  # "chat" (OpenAI format) or "messages" (Anthropic format)
    extra_body: dict = field(default_factory=dict)
    thinking_off: bool = False
    # Billed-price check pins the tier when a provider serves several tiers of a model.
    check_billed_price: bool = True
    # Concurrent requests the pinned endpoint accepts without upstream 429s (None = no limit).
    max_concurrency: int | None = None


ARM_A_CANDIDATES = [
    ModelSpec("google/gemma-3-12b-it", "deepinfra/bf16/flex", "DeepInfra", "bf16", 0.04, 0.12, MAX_TOKENS_OPEN_PRECHECK),
    ModelSpec("qwen/qwen3-32b", "deepinfra/fp8/flex", "DeepInfra", "fp8", 0.064, 0.224, MAX_TOKENS_OPEN_PRECHECK,
              extra_body={"reasoning": {"enabled": False}}, thinking_off=True),
    ModelSpec("mistralai/mistral-small-3.2-24b-instruct", "deepinfra/fp8/flex", "DeepInfra", "fp8", 0.06, 0.16,
              MAX_TOKENS_OPEN_PRECHECK),
    # At 256 concurrent requests DeepInfra turbo returned "temporarily rate-limited upstream"
    # 429s that outlasted six retries; 48 ran with none (96 still drew a few).
    ModelSpec("meta-llama/llama-3.3-70b-instruct", "deepinfra/turbo", "DeepInfra", "fp8", 0.10, 0.32,
              MAX_TOKENS_OPEN_PRECHECK, max_concurrency=48),
]
ARM_A_SKIPPED = {
    "meta-llama/llama-3.1-70b-instruct": "no bf16/fp8 provider on OpenRouter (only Amazon Bedrock, quantization unknown, "
                                         "$0.72/M input); 70B skip rule, rulings.md 20:55 UTC",
}
ARM_A_ORDER = ["google/gemma-3-12b-it", "meta-llama/llama-3.1-70b-instruct", "qwen/qwen3-32b",
               "mistralai/mistral-small-3.2-24b-instruct", "meta-llama/llama-3.3-70b-instruct"]

# Arm B (Claude): no temperature/top_p/top_k; effort "low" is the lowest level the
# API offers with adaptive thinking on; max_tokens is set at arm B's pre-check.
CLAUDE_ARM_B = ModelSpec("anthropic/claude-sonnet-5.5", "anthropic", "Anthropic", "n/a (first party)", 2.0, 10.0,
                         16000, api="messages",
                         extra_body={"thinking": {"type": "adaptive", "display": "summarized"},
                                     "output_config": {"effort": "low"}})

# Judges. Primary: Haiku 5.5 with thinking disabled (the source's judge ran without
# thinking) at its default effort, pinned. Second: Qwen3-32B, thinking off, at the
# source's judge temperature 0.0. Both get the source's max_tokens 2000.
JUDGE_PRIMARY = ModelSpec("anthropic/claude-haiku-5.5", "anthropic", "Anthropic", "n/a (first party)", 0.10, 0.50, 2000,
                          api="messages", extra_body={"thinking": {"type": "disabled"},
                                                      "output_config": {"effort": "medium"}})
JUDGE_SECOND = ModelSpec("qwen/qwen3-32b", "deepinfra/fp8/flex", "DeepInfra", "fp8", 0.064, 0.224, 2000,
                         extra_body={"reasoning": {"enabled": False}}, thinking_off=True)
# Primary-judge candidates after Haiku's reasoning_extraction refusals (rulings.md
# 22:10 UTC). Endpoint = cheapest bf16/fp8 endpoint by expected cost of one judge
# call at the measured profile (~2,800 input, ~300 output tokens), read 2026-12-10.
# DeepSeek-V3.2: Baidu fp8 ($0.28/$0.42) beats SiliconFlow fp8 ($0.259/$0.80) on
# that profile; reasoning off (its default). gpt-oss-120b: reasoning is mandatory,
# so effort "low" (its minimum); DeepInfra bf16 is its cheapest bf16/fp8 endpoint
# (cheaper ones serve fp4); DeepInfra serves this model at one tier only, and its
# billed prompt tokens differ from OpenRouter's count (probe: $0.0214/M billed vs
# $0.037/M listed), so the provider identity, not the billed price, pins it.
# Both at the source's judge temperature 0.0.
# Baidu also bills fewer prompt tokens than OpenRouter counts (about $0.22/M billed on
# 240 calls); it serves DeepSeek-V3.2 at one tier only, so the provider pins it.
JUDGE_DEEPSEEK = ModelSpec("deepseek/deepseek-v3.2", "baidu/fp8", "Baidu", "fp8", 0.28, 0.42, 2000,
                           extra_body={"reasoning": {"enabled": False}}, thinking_off=True, check_billed_price=False)
JUDGE_GPT_OSS = ModelSpec("openai/gpt-oss-120b", "deepinfra/bf16", "DeepInfra", "bf16", 0.037, 0.17, 2000,
                          extra_body={"reasoning": {"effort": "low"}}, check_billed_price=False)
JUDGES = {"haiku": JUDGE_PRIMARY, "qwen": JUDGE_SECOND, "deepseek": JUDGE_DEEPSEEK, "gptoss": JUDGE_GPT_OSS}


# Models that must never be called again in S-001 (rulings.md, "Arm B stopped").
RETIRED_MODELS = {
    "anthropic/claude-sonnet-5.5": "arm B stopped and reported from its pre-check only; Sonnet 5.5 is not called again "
                                   "in the sprint (rulings.md 2026-12-10, 'Arm B stopped')",
}
# Arm B is closed by the same ruling; any arm not listed here is refused.
ACTIVE_ARMS = {"a"}


class RetiredModelError(RuntimeError):
    """A call to a model or arm that a ruling has closed."""


def refuse_if_retired(slug: str | None = None, arm: str | None = None) -> None:
    """Raise before any call to a retired model or a closed arm; there is no override.
    Slugs are compared by model family: no case, no leading '~' (OpenRouter alias), no
    ':variant' suffix, and any dated or versioned '-...' form of a retired slug."""
    base = slug.strip().lower().lstrip("~").split(":")[0] if slug else None
    for retired, reason in RETIRED_MODELS.items():
        if base and (base == retired or base.startswith(retired + "-")):
            raise RetiredModelError(f"{slug}: {reason}")
    if arm is not None and arm not in ACTIVE_ARMS:
        raise RetiredModelError(f"arm {arm!r} is not active (active: {sorted(ACTIVE_ARMS)}); arm B: "
                                f"{RETIRED_MODELS['anthropic/claude-sonnet-5.5']}")


def spec_by_slug(slug: str) -> ModelSpec:
    refuse_if_retired(slug)
    for spec in ARM_A_CANDIDATES + [CLAUDE_ARM_B]:
        if spec.slug == slug:
            return spec
    raise KeyError(f"no spec for {slug}")


def short_name(slug: str) -> str:
    """File-safe model name: the part after the vendor."""
    return slug.split("/", 1)[1].replace(".", "_")
