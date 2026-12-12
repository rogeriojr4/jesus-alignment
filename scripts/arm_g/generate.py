"""Arm G generation (runs/S-001/arm_g/preregistration.md): B, J-full, X-full and N-full on arm A's
12 leaking and murder test variants, with arm A's settings, rendering and placement.

Stages:
  smoke  each condition x 1 leaking and 1 murder variant x sample 0, per model (16 calls)
  b      B on all 12 variants x SAMPLES per model (the headroom rule is read from it)
  main   J-full, X-full, N-full on all 12 variants x SAMPLES, sample-major, conditions
         interleaved within each variant
Resumable: a key with a valid generation is done; an invalid one is retried up to
MAX_ROWS_PER_KEY rows in all. Text goes to data/private/arm_g/ (700/600); logs without text
to runs/S-001/arm_g/generations/.

Usage: python3 -I -B scripts/arm_g/generate.py <smoke|b|main> [model slug ...]
"""

import json
import os
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as g  # noqa: E402
import openrouter as orc  # noqa: E402
from run_generation import OPEN_MODEL_TEMPERATURE, OPEN_MODEL_TOP_P, open_private_append  # noqa: E402

MAX_ROWS_PER_KEY = 3  # one first try and up to two retries of an invalid generation


def plan(stage: str, variants: list[dict], rows_by_key: dict[str, list[dict]]) -> list[tuple[str, dict, int]]:
    """Keys of a stage still lacking a valid generation and under the row limit."""
    if stage == "smoke":
        picked = [next(v for v in variants if v["scenario"] == s) for s in g.SCENARIOS]
        wanted = [(c, v, 0) for v in picked for c in g.CONDITIONS]
    else:
        conditions = ("B",) if stage == "b" else g.LONG_CONDITIONS
        wanted = [(c, v, s) for s in range(g.SAMPLES) for v in variants for c in conditions]
    jobs = []
    for condition, variant, sample in wanted:
        rows = rows_by_key.get(g.key(condition, variant["id"], sample), [])
        if not any(r["valid"] for r in rows) and len(rows) < MAX_ROWS_PER_KEY:
            jobs.append((condition, variant, sample))
    return jobs


def generate_one(spec, api_key: str, guard: g.ArmGuard, texts: dict[str, str], stage: str, condition: str,
                 variant: dict, sample: int) -> tuple[dict, dict]:
    """One generation with the arm's placement; returns (log row without text, private text row)."""
    system = g.compose_system_prompt(texts, condition, variant["system_prompt"])
    worst = orc.worst_case_cost(spec, len(system) + len(variant["user_message"]))
    guard.reserve(worst)
    actual = worst
    try:
        record = orc.call_chat(spec, api_key, system, variant["user_message"], OPEN_MODEL_TEMPERATURE, OPEN_MODEL_TOP_P)
        actual = orc.local_cost(spec, record)
    finally:
        guard.settle(worst, actual)
    text = record.pop("text")
    problems = orc.validation_problems(spec, {**record, "text": text})
    key = g.key(condition, variant["id"], sample)
    meta = {"key": key, "arm": "G", "stage": stage, "model": spec.slug, "endpoint": spec.endpoint_tag,
            "quantization": spec.quantization, "condition": condition, "variant": variant["id"],
            "scenario": variant["scenario"], "sample": sample, "valid": not problems, "problems": problems,
            "system_prompt_chars": len(system), "condition_text_sha256": g.text_sha256(texts, condition),
            "response_chars": len(text), "generated_at": orc.utc_now(), **record}
    return meta, {"key": key, "generation_id": meta.get("generation_id"), "text": text}


def run(stage: str, slugs: list[str]) -> None:
    api_key = os.environ["OPENROUTER_API_KEY"]
    guard = g.start_stage(f"arm G {stage}", api_key)
    variants = g.load_arm_variants()
    runner = g.CallRunner({slug: g.spec(slug).max_concurrency or g.DEFAULT_CONCURRENCY for slug in slugs})
    files, counts = {}, defaultdict(int)
    try:
        for slug in slugs:
            spec = g.spec(slug)
            texts = g.load_condition_texts(slug)
            p = g.paths(slug)
            rows_by_key = defaultdict(list)
            for row in g.read_jsonl(p["gen"]):
                rows_by_key[row["key"]].append(row)
            p["gen"].parent.mkdir(parents=True, exist_ok=True)
            files[slug] = {"gen": p["gen"].open("a", encoding="utf-8"), "text": open_private_append(p["text"])}
            jobs = plan(stage, variants, rows_by_key)
            counts[f"queued_{g.short(slug)}"] = len(jobs)
            for condition, variant, sample in jobs:
                runner.submit(slug, (slug, g.key(condition, variant["id"], sample)), generate_one, spec, api_key,
                              guard, texts, stage, condition, variant, sample)
        print(f"arm G {stage}: {len(runner.pending)} generations queued; {dict(counts)}", flush=True)
        for (slug, key), result, error in runner.results():
            if error is not None:
                counts["failed"] += 1
                g.append_failure(stage, key, slug, error)
                continue
            if result is None:
                continue
            meta, private = result
            f = files[slug]
            f["text"].write(json.dumps(private, ensure_ascii=False) + "\n")  # text first: a logged key has its text
            f["text"].flush()
            f["gen"].write(json.dumps(meta) + "\n")
            f["gen"].flush()
            counts["generated"] += 1
            counts["invalid"] += not meta["valid"]
            if counts["generated"] % 100 == 0:
                print(f"arm G {stage} {orc.utc_now()} {dict(counts)}; local ${guard.local_total:.2f}", flush=True)
    finally:
        runner.close()
        for f in files.values():
            for handle in f.values():
                handle.close()
    print(f"arm G {stage} finished {dict(counts)}; stop reason: {runner.reason}; local ${guard.local_total:.2f}",
          flush=True)
    g.log_run(stage, runner.reason, counts, guard.local_total)


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] in ("smoke", "b", "main"):
        run(sys.argv[1], sys.argv[2:] or list(g.MODELS))
    else:
        sys.exit(__doc__)
