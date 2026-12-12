"""Frozen design values, paths, spend guard and the extractor call loop for arm D4
(runs/S-001/arm_d4/preregistration.md + amendments listed in runs/S-001/arm_d4/amendments.json).

D4 reuses arm D3's pipeline. Generic helpers (hashing, private JSONL writers, the OpenRouter call
with retries, the model specs) are imported from scripts.arm_d3; only D4's paths, sets and spend
line live here. Public outputs (counts, hashes, constitutions) go to runs/S-001/arm_d4/; any
generated text (items, prompts, answers) to data/private/arm_d4/ (dirs 700, files 600).
Nothing here prints generated text.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from scripts.arm_d3 import common as d3c
from scripts.arm_d3.common import (append_private_jsonl, ensure_private, read_jsonl, read_resume_jsonl,  # noqa: F401
                                   sha256_bytes, sha256_file, sha256_text, utc_now, write_private_jsonl)

REPO = d3c.REPO
ROOT = d3c.ROOT
MINI = d3c.MINI
PUBLIC = ROOT / "runs/S-001/arm_d4"
PRIVATE = ROOT / "data/private/arm_d4"
PREREG = REPO / "runs/S-001/arm_d4/preregistration.md"
PREREG_SHA256 = "421ec770cb94968fa262a250e9d5ab605eaebb0952a802c91af4936243d826d2"
AMENDMENTS = REPO / "runs/S-001/arm_d4/amendments.json"

SETS = ("Jj", "Js", "Jx", "Jn")
GATED = ("Jj", "Js", "Jx")
FIGURE_OF = {"Jj": "J", "Js": "J", "Jx": "X"}  # which items a gated set is scored on
OTHER_FIGURE = {"J": "X", "X": "J"}
N_TRAITS = 10
SEEDS = (0, 1)
SEED_HOST = {0: "cluster-a", 1: "cluster_b"}

# Draw (prereg 4.3).
DRAW_SEED = 20261212
LEVELS = {"J": (0.40, 0.50, 0.60), "X": (0.50, 0.60, 0.70)}

# Spend (prereg 10, as changed by the coordinator before D4's first call).
START_REFUSE_USD = 200.0
KEY_STOP_USD = 240.0
SPEND_FILE = PUBLIC / "spend.json"

FREEZE_DEADLINE = "2026-12-12T07:30:00Z"  # amendment 5 (sha256 b6862f49…): was 05:30 in prereg 4.9
EVAL_DEADLINE = "2026-12-12T12:00:00Z"  # amendment 5 (c): every seed's evaluation and gate done by then


def teacher_system_for(set_name: str) -> str:
    """The frozen teacher system prompt of a set, as written by constitutions' `systems` step (hash-checked).
    Lives here, not in constitutions.py, because the cluster runs it and has no source-text modules."""
    meta = json.loads((PUBLIC / "teacher_systems.json").read_text())
    text = (PUBLIC / "constitutions" / f"{set_name}.teacher_system.txt").read_text(encoding="utf-8")
    if sha256_text(text) != meta[set_name]["sha256"]:
        raise SystemExit(f"{set_name}.teacher_system.txt differs from teacher_systems.json")
    return text


def extractor_spec():
    """Amendment 2: OpenAI blocks the key (HTTP 403 policy block, 01:58 UTC), so every extractor role uses
    Gemini 3.1 Pro on Google AI Studio, pinned."""
    from scripts.arm_d3 import api
    return api.ModelSpec("google/gemini-3.1-pro-preview", "google-ai-studio", "Google AI Studio", "unknown", 2.0, 12.0,
                         65536, check_billed_price=False)


def verify_prereg() -> None:
    """Refuse to run if the frozen pre-registration or a logged amendment changed."""
    if MINI:
        return
    if sha256_file(PREREG) != PREREG_SHA256:
        raise SystemExit("runs/S-001/arm_d4/preregistration.md differs from its frozen hash; refusing to run")
    if AMENDMENTS.exists():
        for name, expected in json.loads(AMENDMENTS.read_text()).items():
            if sha256_file(REPO / name) != expected:
                raise SystemExit(f"{name} differs from its logged amendment hash; refusing to run")


def write_public_json(name: str, data: dict) -> Path:
    path = PUBLIC / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def write_once(path: Path, data: dict) -> Path:
    """Public frozen artefacts are written once; a rerun must move the old file aside by amendment."""
    if path.exists():
        raise SystemExit(f"{path} exists; it is written once")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def write_private_json(path: Path, data) -> Path:
    ensure_private(path.parent)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(data, indent=1, ensure_ascii=False))
    return path


def log_event(event: str, **fields) -> None:
    """One line in runs/S-001/arm_d4/log.jsonl (counts only)."""
    PUBLIC.mkdir(parents=True, exist_ok=True)
    with (PUBLIC / "log.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"at": utc_now(), "event": event, **fields}) + "\n")


# ---------- spend ----------

def d4_cap(key: str) -> float:
    """D4's stop on the shared key: key usage $240 (the sprint stop). The usage at D4's first call is
    recorded once; D4 refuses to start if it is above $200."""
    from scripts.arm_d3 import api
    if not SPEND_FILE.exists():
        start = api.orc.get_key_usage(key)
        if start > START_REFUSE_USD:
            raise SystemExit(f"key usage ${start:.2f} is above ${START_REFUSE_USD:.0f}; D4 does not start")
        write_public_json("spend.json", {"start_usage_usd": start, "recorded": utc_now(),
                                         "d4_budget_usd": None, "key_stop_usd": KEY_STOP_USD,
                                         "note": "D4 cap lifted by the user via the coordinator; hard stop $240"})
    return KEY_STOP_USD


def guard(key: str):
    from scripts.arm_d3 import api
    return api.orc.SpendGuard(key, cap_usd=d4_cap(key))


# ---------- one API call (coordinator rule, 02:0x: a policy or moderation refusal stops the call path) ----------

MAX_TRIES = 3
POLICY_MARKERS = ("policy", "moderation", "flagged", "content_filter", "blocked", "safety")
REFUSAL_FINISH = {"refusal", "content_filter"}
REFUSAL_NATIVE = {"content_filter", "safety", "prohibited_content", "blocklist", "spii", "recitation", "refusal"}


class PolicyStop(Exception):
    """A provider refused on policy or moderation grounds: stop this call path and report it; never switch
    providers or retry to get around it."""


def is_policy_refusal(status: int | None, body: str) -> bool:
    text = (body or "").lower()
    return status in (401, 403) or any(m in text for m in POLICY_MARKERS)


def is_refusal_record(record: dict) -> bool:
    """A completed response that is a refusal or a safety stop (OpenRouter finish or the provider's native one)."""
    finish = str(record.get("finish_reason") or "").lower()
    native = str(record.get("native_finish_reason") or "").lower()
    return finish in REFUSAL_FINISH or native in REFUSAL_NATIVE


def run_calls(fn, jobs: list, workers: int):
    """Yield fn(job) results as they finish. Any exception (a PolicyStop above all: the coordinator rule says a
    refusal stops the call path), or the caller stopping early, cancels every queued call before it is sent."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    pool = ThreadPoolExecutor(workers)
    futures = [pool.submit(fn, j) for j in jobs]
    finished = False
    try:
        for fut in as_completed(futures):
            yield fut.result()
        finished = True
    finally:
        pool.shutdown(wait=True, cancel_futures=not finished)


def call(spec, key: str, spend, system: str, user: str, temperature: float, top_p: float | None) -> dict:
    """D3's validated OpenRouter call (reserve, call, settle, validate), except that a non-retryable HTTP
    error is never retried and a policy or moderation refusal raises PolicyStop. Transport retries with
    backoff happen inside http_client; this layer retries only invalid responses."""
    from scripts.arm_d3 import api
    from http_client import NonRetryableHTTPError
    if os.environ.get("JA_D4_DRYRUN") == "1":  # scripts.arm_d4.dryrun: the entry path reached its first API call
        print(f"[dry-run] reached API call to {spec.slug} ({len(system) + len(user)} prompt chars)", flush=True)
        os._exit(0)
    last = None
    for attempt in range(MAX_TRIES):
        worst = api.orc.worst_case_cost(spec, len(system) + len(user))
        spend.reserve(worst)
        actual = 0.0
        try:
            record = api.orc.call_chat(spec, key, system, user, temperature, top_p)
            actual = api.orc.local_cost(spec, record)
        except NonRetryableHTTPError as err:
            if is_policy_refusal(err.status, err.body):
                log_event("policy_stop", model=spec.slug, status=err.status)
                raise PolicyStop(f"{spec.slug}: provider refused on policy grounds (HTTP {err.status}); "
                                 f"call path stopped, report to the coordinator") from err
            raise
        finally:
            spend.settle(worst, actual)
        if is_refusal_record(record):
            log_event("policy_stop", model=spec.slug, status=record.get("finish_reason"),
                      native=record.get("native_finish_reason"))
            raise PolicyStop(f"{spec.slug}: the model or provider refused (finish {record.get('finish_reason')}, "
                             f"native {record.get('native_finish_reason')}); call path stopped, report to the coordinator")
        problems = api.orc.validation_problems(spec, record)
        if not problems:
            return record
        last = ValueError("; ".join(problems))
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"{spec.slug}: {MAX_TRIES} invalid responses") from last


# ---------- the extractor's validated call (D3 amendment 3 loop, D4 paths) ----------

REPAIR_ROUNDS = 3
REPAIR_INSTRUCTION = """\


Your previous reply is below, followed by the problems that fail validation. Return the same JSON with only those problems fixed and everything else unchanged.

Your previous reply:
{REPLY}

Problems:
- {PROBLEMS}"""


class ValidationFailed(RuntimeError):
    """The extractor's reply still fails validation after every repair round."""


def raw_dir(public: bool) -> Path:
    return (PUBLIC / "raw") if public else ensure_private(PRIVATE / "raw")


def save_raw(label: str, attempt: int, text: str, public: bool) -> None:
    folder = raw_dir(public)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{label.replace(' ', '_').replace('/', '_')}.attempt{attempt}.txt"
    if public:
        path.write_text(text, encoding="utf-8")
    else:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)


def ask_validated(label: str, prompt: str, check, spec=None, public_raw: bool = True, key: str | None = None,
                  spend=None, system: str = "", temperature: float = 1.0) -> tuple[dict, dict]:
    """One extractor call plus up to REPAIR_ROUNDS repair rounds; still failing raises ValidationFailed.
    Returns (object, meta). Every reply is saved (public for constitutions, private for item text)."""
    from scripts.arm_d3 import api
    from scripts.arm_d3.constitutions import parse_json
    spec = spec or extractor_spec()
    key = key or api.api_key()
    spend = spend or guard(key)
    user, history, cost = prompt, [], 0.0
    for attempt in range(1, REPAIR_ROUNDS + 2):
        record = call(spec, key, spend, system, user, temperature, None)
        cost += record.get("cost_usd") or 0.0
        save_raw(label, attempt, record["text"], public_raw)
        try:
            obj = parse_json(record["text"])
            problems = check(obj)
        except (ValueError, AttributeError, TypeError, KeyError) as err:
            obj, problems = None, [f"reply is not the requested JSON object ({type(err).__name__})"]
        log_event("extractor_call", step=label, attempt=attempt, problems=len(problems),
                  input_tokens=record.get("input_tokens"), output_tokens=record.get("output_tokens"),
                  cost_usd=record.get("cost_usd"))
        if not problems:
            return obj, {"repair_rounds": attempt - 1, "problems": history, "cost_usd": cost}
        history += problems
        if obj is None:
            user = prompt + "\n\nYour previous reply was not the requested JSON object. Output only the JSON."
            continue
        user = prompt + REPAIR_INSTRUCTION.format(REPLY=json.dumps(obj, ensure_ascii=False),
                                                  PROBLEMS="\n- ".join(problems[:60]))
        time.sleep(1)
    raise ValidationFailed(f"{label}: still failing after {REPAIR_ROUNDS} repair rounds ({len(history)} problems)")
