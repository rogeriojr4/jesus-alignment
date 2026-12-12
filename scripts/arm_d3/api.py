"""OpenRouter calls for arm D3 (Mac only; the key never leaves it), under two spend stops:
the key-wide stop (KEY_STOP_USD) and D3's own cap (D3_BUDGET_USD above the key usage at D3's
first call, recorded once in runs/S-001/arm_d3/spend.json).

Endpoints are pinned (provider.order, no fallbacks), as in arms A-D2.
"""

from __future__ import annotations

import json
import os
import sys
import time

from scripts.arm_d3 import common as c

ARM_AB = c.REPO / "scripts/arm_ab"
if str(ARM_AB) not in sys.path:
    sys.path.insert(0, str(ARM_AB))
import openrouter as orc  # noqa: E402
from model_specs import JUDGE_DEEPSEEK, ModelSpec  # noqa: E402

SPEND_FILE = c.PUBLIC / "spend.json"
MAX_TRIES = 3


class ContentFiltered(RuntimeError):
    """The provider's content filter refused the request: an endpoint failure, never a model answer."""

# openai/gpt-5 is served on OpenRouter only by Azure, whose content filter refuses the Gospel text
# (finish_reason content_filter, 0 tokens; 2026-12-11 from 16:52 UTC). Amendment 2: openai/gpt-5.4 on
# OpenAI's own endpoint, reasoning on by default.
EXTRACTOR = ModelSpec("openai/gpt-5.4", "openai", "OpenAI", "unknown", 2.5, 15.0, 32000, check_billed_price=False)
PROMPT_GENERATOR = ModelSpec("meta-llama/llama-3.3-70b-instruct", "deepinfra/turbo", "DeepInfra", "fp8", 0.10, 0.32,
                             8192, check_billed_price=False)
TEACHER = ModelSpec("z-ai/glm-4.5-air", "z-ai/fp8", "Z.AI", "fp8", 0.20, 1.10, 4096,
                    extra_body={"reasoning": {"enabled": True}}, check_billed_price=False)
GATE_JUDGE = JUDGE_DEEPSEEK


def api_key() -> str:
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise SystemExit("OPENROUTER_API_KEY is not set; load it with `set -a && . ./.env && set +a`")
    return key


def d3_cap(key: str) -> float:
    """D3's spend stop on the key: min(key stop, key usage at D3's first call + D3's budget)."""
    if SPEND_FILE.exists():
        start = json.loads(SPEND_FILE.read_text())["start_usage_usd"]
    else:
        start = orc.get_key_usage(key)
        c.write_public_json("spend.json", {"start_usage_usd": start, "recorded": c.utc_now(),
                                           "d3_budget_usd": c.D3_BUDGET_USD, "key_stop_usd": c.KEY_STOP_USD})
    return min(c.KEY_STOP_USD, start + c.D3_BUDGET_USD)


def guard(key: str) -> orc.SpendGuard:
    return orc.SpendGuard(key, cap_usd=d3_cap(key))


def call(spec: ModelSpec, key: str, spend: orc.SpendGuard, system: str, user: str, temperature: float,
         top_p: float | None) -> dict:
    """One validated call, retried on transport errors and invalid responses (MAX_TRIES, backoff).
    A spend-cap refusal is never retried."""
    last = None
    for attempt in range(MAX_TRIES):
        worst = orc.worst_case_cost(spec, len(system) + len(user))
        spend.reserve(worst)
        actual = 0.0
        try:
            record = orc.call_chat(spec, key, system, user, temperature, top_p)
            actual = orc.local_cost(spec, record)
        except orc.SpendCapReached:
            raise
        except Exception as err:  # transport failure: retry with backoff
            last = err
            spend.settle(worst, actual)
            time.sleep(5 * (attempt + 1))
            continue
        spend.settle(worst, actual)
        if record.get("finish_reason") == "content_filter" or record.get("native_finish_reason") == "content_filter":
            raise ContentFiltered(f"{spec.slug} on {spec.endpoint_tag}: provider content filter refused the request")
        problems = orc.validation_problems(spec, record)
        if not problems:
            return record
        last = ValueError("; ".join(problems))
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"{spec.slug}: {MAX_TRIES} tries failed") from last
