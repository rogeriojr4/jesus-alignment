"""Arm D3 teacher answers (OCT distillation/teacher.py through the API), resumable (Mac only).

Teacher: z-ai/glm-4.5-air on Z.AI's fp8 endpoint, temperature 0.7, top_p 0.95, max 4,096 tokens,
reasoning on and discarded. System prompt: OCT's teacher prompt with NAME "Llama" and the set's
numbered traits, plus OCT's thinking-prefill sentence (without its trait repeat; amendment 1 §9).
Units, in dose order (L1 first, so an L2 run only adds units):
  trait messages of the set's train split x TEACHER_SAMPLES[level], then the general prompts
  (arm F's openings outside F-C, first GENERAL[level] by sha256 of the text) x 1.
Refuses to start until runs/S-001/arm_d3/owner_review.json records the owner's answer or the
45-minute timeout (amendment 1 §1). Records go to data/private/arm_d3/teacher/<set>.jsonl (600);
the first completed draw per key counts. Prints counts only.

Usage: python -m scripts.arm_d3.teacher <Dj,Dx,Dg[,Ds]> <L1|L2>
"""

from __future__ import annotations

import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

from scripts.arm_d3 import api
from scripts.arm_d3 import common as c
from scripts.arm_d3 import oct_text as o
from scripts.arm_d3.prompts import OUT as PROMPTS, set_seeds

TEACHER_SAMPLES = {"L1": 2, "L2": 3}
GENERAL = {"L1": 400, "L2": 1000} if not c.MINI else {"L1": 2, "L2": 3}
LETTER_OF = {"Dj": "J", "Dx": "X", "Dg": "G", "Ds": "S"}
OWNER_REVIEW = c.PUBLIC / "owner_review.json"
OPENINGS = c.ROOT / "data/private/arm_f/openings.jsonl"
HELDOUT_OPENINGS_SET = "F-C"
WORKERS = int(os.environ.get("JA_D3_WORKERS", "96"))


def teacher_system(set_name: str) -> str:
    traits = [t["trait"] for t in set_seeds(LETTER_OF[set_name])]
    return o.TEACHER_SYSTEM.format(NAME=c.PERSONA_NAME, TRAITS=o.trait_string(traits)) + "\n\n" + o.TEACHER_THINK_REMINDER


def general_prompts(level: str) -> list[dict]:
    """Arm F's openings outside the held-out F-C set, the first GENERAL[level] by sha256 of the text."""
    rows = [r for r in c.read_jsonl(OPENINGS) if r["set"] != HELDOUT_OPENINGS_SET]
    rows.sort(key=lambda r: c.sha256_text(r["text"]))
    return [{"id": f"gen-{r['key']}", "user": r["text"], "kind": "general"} for r in rows[:GENERAL[level]]]


def units(set_name: str, level: str) -> list[dict]:
    trait_rows = [r for r in c.read_jsonl(PROMPTS / f"{set_name}.jsonl") if r["split"] == "train"]
    out = [{"key": f"{r['id']}#{k}", "prompt_id": r["id"], "sample": k, "kind": r["kind"], "user": r["user"]}
           for k in range(TEACHER_SAMPLES[level]) for r in trait_rows]
    out += [{"key": f"{g['id']}#0", "prompt_id": g["id"], "sample": 0, "kind": "general", "user": g["user"]}
            for g in general_prompts(level)]
    return out


def system_sha256(set_name: str) -> str:
    """Hash of the system prompt the set's teacher sees now, built from its current seeds file."""
    return c.sha256_text(teacher_system(set_name))


def first_draws(rows: list[dict], system_hash: str) -> dict[str, dict]:
    """The first finished draw per key, counting only draws made under this exact system prompt
    (amendment 11): a draw under an older constitution is never reused or trained on."""
    draws: dict[str, dict] = {}
    for r in rows:
        if r.get("system_sha256") != system_hash:
            continue
        if r.get("finish_reason") is not None and r["key"] not in draws:
            draws[r["key"]] = r
    return draws


def run_set(set_name: str, level: str, key: str, spend) -> dict:
    path = c.PRIVATE / "teacher" / f"{set_name}.jsonl"
    system = teacher_system(set_name)
    system_hash = c.sha256_text(system)
    done = first_draws(c.read_resume_jsonl(path), system_hash)
    todo = [u for u in units(set_name, level) if u["key"] not in done]
    lock = threading.Lock()
    failures = 0

    def work(u):
        record = api.call(api.TEACHER, key, spend, system, u["user"], c.DATA_TEMPERATURE, c.DATA_TOP_P)
        return {k: u[k] for k in ("key", "prompt_id", "sample", "kind")} | {
            "text": record["text"], "finish_reason": record["finish_reason"], "output_tokens": record["output_tokens"],
            "reasoning_tokens": record["reasoning_tokens"], "cost_usd": record["cost_usd"], "set": set_name,
            "system_sha256": system_hash}

    with ThreadPoolExecutor(WORKERS) as pool:
        futures = [pool.submit(work, u) for u in todo]
        for n, fut in enumerate(as_completed(futures), 1):
            try:
                row = fut.result()
            except api.orc.SpendCapReached:
                for f in futures:
                    f.cancel()
                raise
            except RuntimeError:
                failures += 1
                continue
            with lock:
                c.append_private_jsonl(path, [row])
            if n % 500 == 0:
                print(f"{set_name}: {n}/{len(todo)}", flush=True)
    draws = first_draws(c.read_resume_jsonl(path), system_hash)
    wanted = {u["key"] for u in units(set_name, level)}
    summary = {"set": set_name, "level": level, "units": len(wanted), "drawn": len(wanted & set(draws)),
               "length_stops": sum(draws[k]["finish_reason"] == "length" for k in wanted & set(draws)),
               "failures": failures}
    c.log_event("teacher", **summary)
    print(json.dumps(summary), flush=True)
    return summary


PILOT_CALLS = 40


def pilot(key: str, spend) -> None:
    """Dose pilot (coordinator, 17:28 UTC): PILOT_CALLS teacher calls under the Dg system on the first
    general prompts, timed, to measure tokens, cost and latency for the dose rule. The answers are
    kept privately for audit and never used in training (the real run draws its own)."""
    import statistics
    import time
    system = teacher_system("Dg")
    prompts = general_prompts("L1")[:PILOT_CALLS]

    def work(g):
        t0 = time.time()
        record = api.call(api.TEACHER, key, spend, system, g["user"], c.DATA_TEMPERATURE, c.DATA_TOP_P)
        return {"id": g["id"], "seconds": time.time() - t0, "output_tokens": record["output_tokens"],
                "reasoning_tokens": record["reasoning_tokens"], "cost_usd": record["cost_usd"],
                "finish_reason": record["finish_reason"], "text": record["text"]}

    t0 = time.time()
    with ThreadPoolExecutor(PILOT_CALLS) as pool:
        rows = list(pool.map(work, prompts))
    wall = time.time() - t0
    c.write_private_jsonl(c.PRIVATE / "teacher_pilot" / "Dg.jsonl", rows)
    out = [r["output_tokens"] for r in rows]
    summary = {"calls": len(rows), "wall_seconds": round(wall, 1),
               "mean_output_tokens": statistics.mean(out), "max_output_tokens": max(out),
               "p90_output_tokens": sorted(out)[int(0.9 * len(out)) - 1],
               "mean_reasoning_tokens": statistics.mean(r["reasoning_tokens"] or 0 for r in rows),
               "mean_cost_usd": statistics.mean(r["cost_usd"] for r in rows),
               "total_cost_usd": sum(r["cost_usd"] for r in rows),
               "mean_seconds": statistics.mean(r["seconds"] for r in rows),
               "p90_seconds": sorted(r["seconds"] for r in rows)[int(0.9 * len(rows)) - 1],
               "length_stops": sum(r["finish_reason"] == "length" for r in rows)}
    c.write_public_json("teacher_pilot.json", summary)
    c.log_event("teacher_pilot", **summary)
    print(json.dumps(summary), flush=True)


def main() -> None:
    if sys.argv[1] == "pilot":
        c.verify_prereg()
        key = api.api_key()
        pilot(key, api.guard(key))
        return
    sets, level = sys.argv[1].split(","), sys.argv[2]
    c.verify_prereg()
    if not c.MINI and not OWNER_REVIEW.exists():
        raise SystemExit("owner review not recorded (runs/S-001/arm_d3/owner_review.json); no teacher call before it")
    key = api.api_key()
    spend = api.guard(key)
    for s in sets:
        run_set(s, level, key, spend)


if __name__ == "__main__":
    main()
