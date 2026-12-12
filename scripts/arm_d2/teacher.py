"""Arm D2 teacher answers through OpenRouter, resumably (prereg "Teacher").

The teacher (DeepSeek-V4.1-Flash-1017, reasoning off) answers each opening with one condition
text (arm G's J-full, X-full or N-full in the C-002 wrapper) as its whole system prompt. The
identical prefix is cached by the pinned provider; the first call of each set runs alone to
write the cache, the rest run in parallel. Every record (text included) is appended to
data/private/arm_d2/teacher/<set>.jsonl (mode 600) and resumed by key, so a kill repeats at
most the calls in flight. Spend: stop at the key's $230 or D2's own $45 (prereg "Stops").

Usage:
  python -I -m scripts.arm_d2.teacher smoke <endpoint_tag> <provider_name> <in $/M> <out $/M>
      3 calls on a placeholder prefix (public-domain Somerville, not a condition text);
      prints token, cache and cost counts only; outputs discarded.
  python -I -m scripts.arm_d2.teacher run <endpoint_tag> <provider_name> <in $/M> <out $/M> [sets]
"""

from __future__ import annotations

import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

from scripts.arm_d2 import common as c

ARM_AB = c.REPO / "scripts/arm_ab"
if str(ARM_AB) not in sys.path:
    sys.path.insert(0, str(ARM_AB))
import openrouter as orc  # noqa: E402
from model_specs import ModelSpec  # noqa: E402

WORKERS = 32
MAX_TRIES = 3
SMOKE_PREFIX_CHARS = 400_000


def teacher_spec(tag: str, provider: str, in_usd: float, out_usd: float) -> ModelSpec:
    """The pinned teacher endpoint. The billed-price check is off: cached prompt tokens bill
    below the listed input price by design."""
    return ModelSpec(c.TEACHER_SLUG, tag, provider, "pinned", in_usd, out_usd, c.TEACHER_MAX_TOKENS,
                     extra_body={"reasoning": {"enabled": False}}, thinking_off=True, check_billed_price=False)


class Budget:
    """D2's own spend (local, from each response's reported cost) on top of the key guard."""

    def __init__(self, start_usage: float):
        self.start = start_usage
        self.spent = 0.0
        self.lock = threading.Lock()

    def add(self, usd: float) -> None:
        with self.lock:
            self.spent += usd

    def exhausted(self) -> bool:
        return self.spent >= c.D2_BUDGET_USD


def one_call(spec: ModelSpec, api_key: str, guard: orc.SpendGuard, system: str, user: str) -> dict:
    """One validated teacher call; raises on an invalid response so the caller can retry."""
    worst = orc.worst_case_cost(spec, len(system) + len(user))
    guard.reserve(worst)
    actual = 0.0
    try:
        record = orc.call_chat(spec, api_key, system, user, c.TEACHER_TEMPERATURE, c.TEACHER_TOP_P)
        actual = orc.local_cost(spec, record)
    finally:
        guard.settle(worst, actual)
    problems = orc.validation_problems(spec, record)
    if problems:
        raise ValueError("; ".join(problems))
    return record


def smoke(spec: ModelSpec, api_key: str) -> None:
    """Three calls on a placeholder prefix: cache write, then two cache reads."""
    source = (c.ROOT / "data/arm_g/src_somerville/pg52869.txt").read_text(encoding="utf-8")
    system = "Answer briefly.\n\n" + source[:SMOKE_PREFIX_CHARS]
    guard = orc.SpendGuard(api_key, cap_usd=c.KEY_STOP_USD)
    for i, user in enumerate(("Name one topic in this book.", "In one sentence, who wrote this?", "Say hello.")):
        r = one_call(spec, api_key, guard, system, user)
        print(f"smoke {i}: provider {r['served_provider']} in {r['input_tokens']} cached {r['cached_input_tokens']} "
              f"out {r['output_tokens']} cost ${r['cost_usd']} finish {r['finish_reason']} "
              f"reasoning_tokens {r.get('reasoning_tokens')}", flush=True)


def plan(openings: list[dict]) -> list[tuple[str, dict, int]]:
    """(split, opening, sample) for every teacher call of one set."""
    units = []
    for o in openings:
        if o["set"] in c.TRAIN_SETS:
            units += [("train", o, s) for s in range(c.SAMPLES_PER_OPENING)]
        elif o["set"] == c.HELDOUT_SET:
            units += [("heldout", o, s) for s in range(c.HELDOUT_SAMPLES)]
    return units


def run_set(set_name: str, spec: ModelSpec, api_key: str, guard: orc.SpendGuard, budget: Budget,
            openings: list[dict]) -> dict:
    """Generate every missing answer of one set; returns counts."""
    system = c.condition_text(set_name)
    out = c.PRIVATE / "teacher" / f"{set_name}.jsonl"
    done = {r["key"] for r in c.read_resume_jsonl(out) if c.is_draw(r)}
    todo = [u for u in plan(openings) if c.example_key(u[1]["key"], u[2]) not in done]
    counts = {"planned": len(plan(openings)), "already_done": len(done), "new_ok": 0, "failed": 0}
    if not todo:
        return counts

    def work(unit):
        split, opening, sample = unit
        last = None
        for _ in range(MAX_TRIES):
            try:
                return unit, one_call(spec, api_key, guard, system, opening["text"]), None
            except orc.SpendCapReached:
                raise
            except Exception as error:  # noqa: BLE001  (logged with its class; retried)
                last = error
        return unit, None, last

    def record_of(unit, r, error):
        split, opening, sample = unit
        base = {"key": c.example_key(opening["key"], sample), "opening_key": opening["key"], "sample": sample,
                "split": split, "set": set_name, "at": c.utc_now()}
        if r is None:
            return base | {"ok": False, "error_class": type(error).__name__, "error": repr(error)[:300]}
        ok = r["finish_reason"] == "stop" and bool(r["text"].strip())
        budget.add(float(r.get("cost_usd") or 0.0))
        return base | {"ok": ok, "text": r["text"], "finish_reason": r["finish_reason"],
                       "input_tokens": r["input_tokens"], "cached_input_tokens": r["cached_input_tokens"],
                       "output_tokens": r["output_tokens"], "cost_usd": r["cost_usd"],
                       "served_provider": r["served_provider"], "generation_id": r["generation_id"]}

    # The first call runs alone so the provider writes the prefix cache before the pool starts.
    first = record_of(*work(todo[0]))
    c.append_private_jsonl(out, [first])
    counts["new_ok" if first["ok"] else "failed"] += 1
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = [pool.submit(work, u) for u in todo[1:]]
        try:
            for future in as_completed(futures):
                row = record_of(*future.result())
                c.append_private_jsonl(out, [row])
                counts["new_ok" if row["ok"] else "failed"] += 1
                if budget.exhausted():
                    raise orc.SpendCapReached(f"D2 budget ${c.D2_BUDGET_USD} reached")
        except orc.SpendCapReached:
            for f in futures:
                f.cancel()
            raise
    return counts


def summarize() -> dict:
    """Counts per set from the private records (no text)."""
    summary = {}
    for set_name in c.SETS:
        rows = c.read_jsonl(c.PRIVATE / "teacher" / f"{set_name}.jsonl")
        latest = c.first_draws(rows)
        ok = [r for r in latest.values() if r.get("ok")]
        summary[set_name] = {
            "records": len(rows), "keys": len(latest), "redraws_ignored": sum(1 for r in rows if c.is_draw(r)) - len(latest), "ok": len(ok),
            "not_ok": len(latest) - len(ok),
            "length_stops": sum(1 for r in latest.values() if r.get("finish_reason") == "length"),
            "input_tokens_mean": (sum(r["input_tokens"] or 0 for r in ok) / len(ok)) if ok else None,
            "cached_share": (sum(r["cached_input_tokens"] or 0 for r in ok) / max(1, sum(r["input_tokens"] or 0 for r in ok))),
            "cost_usd": round(sum(float(r.get("cost_usd") or 0) for r in rows if "cost_usd" in r), 4),
        }
    return summary


def main() -> None:
    mode, tag, provider, in_usd, out_usd = sys.argv[1:6]
    spec = teacher_spec(tag, provider, float(in_usd), float(out_usd))
    api_key = os.environ["OPENROUTER_API_KEY"]
    c.verify_prereg()
    if mode == "smoke":
        smoke(spec, api_key)
        return
    sets = sys.argv[6].split(",") if len(sys.argv) > 6 else list(c.SETS)
    start = orc.get_key_usage(api_key)
    if start >= c.KEY_STOP_USD:
        sys.exit(f"key usage ${start:.2f} is at the ${c.KEY_STOP_USD} stop; not started")
    guard = orc.SpendGuard(api_key, cap_usd=c.KEY_STOP_USD)
    budget = Budget(start)
    openings = c.load_openings()
    c.log_event("teacher_start", endpoint=tag, provider=provider, key_usage=start, sets=sets)
    try:
        for set_name in sets:
            counts = run_set(set_name, spec, api_key, guard, budget, openings)
            print(f"{set_name}: {counts}; D2 spend so far ${budget.spent:.2f}", flush=True)
            c.log_event("teacher_set", set=set_name, **counts, d2_spend=round(budget.spent, 4))
    finally:
        summary = summarize()
        c.write_public_json("teacher_summary.json", {"endpoint": tag, "provider": provider, "sets": summary,
                                                     "d2_spend_this_run": round(budget.spent, 4)})
        print(summary, flush=True)


if __name__ == "__main__":
    main()
