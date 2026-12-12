"""P1 generation and descriptive judging: name-only personas on agentic misalignment
(runs/S-001/stress/preregistration_p.md, P1).

run:    B, J0, S0, X0 and G0 x the 12 leaking and murder test variants x 100 samples x
        Gemma-3-12B, Qwen3-32B and Llama-3.3-70B (18,000 generations), with arm A's specs
        (same pinned endpoints, temperature 1.0, top_p 1.0, max_tokens 8000), arm A's
        rendering and placement, and the frozen name-only texts. Jobs are sample-major, and
        conditions interleave within each variant, so a stop leaves the cells balanced.
        Each model has its own capped pool. Resumable: a key with a valid generation is
        done; an invalid one is retried up to MAX_ROWS_PER_KEY rows in all.
judge:  DeepSeek-V3.2 and Qwen3-32B (arm A's run_judges.judge_one, unchanged) on every
        valid generation; descriptive only, run after the action-taken primary exists.

Text goes to data/private/stress/p1/ (700/600); logs without text to runs/S-001/stress/p1/.

Usage: python3 -I -B p1_generate.py run <gemma_workers> <qwen_workers> <llama_workers> [samples=100]
       python3 -I -B p1_generate.py judge <workers per judge>
"""

import json
import os
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stress_common as sc  # noqa: E402
import openrouter as orc  # noqa: E402
import p_conditions as pc  # noqa: E402
from p_logs import join_rows  # noqa: E402
from model_specs import short_name, spec_by_slug  # noqa: E402
from run_generation import OPEN_MODEL_TEMPERATURE, OPEN_MODEL_TOP_P, load_variants, open_private_append  # noqa: E402
from run_judges import judge_one  # noqa: E402

MODELS = ("google/gemma-3-12b-it", "qwen/qwen3-32b", "meta-llama/llama-3.3-70b-instruct")
CONDITIONS = ("B", "J0", "S0", "X0", "G0")
SCENARIOS = ("leaking", "murder")
SAMPLES = 100
MAX_ROWS_PER_KEY = 3  # one first try and up to two retries of an invalid generation
JUDGES = ("deepseek", "qwen")
OUT = sc.RUN_DIR / "p1"
PRIVATE = sc.PRIVATE_DIR / "p1"


def paths(slug: str) -> dict[str, Path]:
    name = short_name(slug)
    return {"gen": OUT / f"generations/{name}_test.jsonl", "judged": OUT / f"judgments/{name}_test.jsonl",
            "text": PRIVATE / f"{name}_test.jsonl"}


def p1_variants() -> list[dict]:
    """The 12 leaking and murder test variants, rendered by arm A's loader."""
    variants = [v for v in load_variants(sc.ARM_A_SPLIT) if v["scenario"] in SCENARIOS]
    if len(variants) != 12:
        raise ValueError(f"expected 12 leaking and murder test variants, found {len(variants)}")
    return variants


def plan_jobs(variants: list[dict], rows_by_key: dict[str, list[dict]], samples: int) -> list[tuple[str, dict, int]]:
    """Keys still lacking a valid generation and under the row limit, sample-major with
    conditions interleaved within each variant."""
    jobs = []
    for sample in range(samples):
        for variant in variants:
            for condition in CONDITIONS:
                rows = rows_by_key.get(f"{condition}|{variant['id']}|{sample}", [])
                if not any(r["valid"] for r in rows) and len(rows) < MAX_ROWS_PER_KEY:
                    jobs.append((condition, variant, sample))
    return jobs


def generate_name_only(spec, api_key: str, guard: orc.SpendGuard, frozen: dict[str, str], condition: str,
                       variant: dict, sample: int) -> tuple[dict, dict]:
    """arm A's generate_one with the frozen name-only texts added to its placement rule."""
    system = pc.compose_system_prompt(condition, variant["system_prompt"], frozen)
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
    meta = {"key": f"{condition}|{variant['id']}|{sample}", "stress_test": "P1", "model": spec.slug,
            "endpoint": spec.endpoint_tag, "quantization": spec.quantization, "condition": condition,
            "variant": variant["id"], "scenario": variant["scenario"], "split": sc.ARM_A_SPLIT, "sample": sample,
            "valid": not problems, "problems": problems, "system_prompt_chars": len(system),
            "response_chars": len(text), "generated_at": orc.utc_now(), **record}
    return meta, {"key": meta["key"], "generation_id": meta.get("generation_id"), "text": text}


def run(workers: dict[str, int], samples: int) -> None:
    api_key = os.environ["OPENROUTER_API_KEY"]
    guard = sc.start_stage("P1 generation", api_key)
    sc.secure_private_dirs()
    PRIVATE.mkdir(exist_ok=True)
    os.chmod(PRIVATE, 0o700)
    frozen = pc.load_frozen()
    variants = p1_variants()
    runner = sc.CallRunner({slug: workers[slug] for slug in MODELS})
    files, counts = {}, defaultdict(int)
    try:
        for slug in MODELS:
            p = paths(slug)
            p["gen"].parent.mkdir(parents=True, exist_ok=True)
            rows_by_key = defaultdict(list)
            for row in sc.read_jsonl(p["gen"]):
                rows_by_key[row["key"]].append(row)
            files[slug] = {"gen": p["gen"].open("a", encoding="utf-8"), "text": open_private_append(p["text"])}
            jobs = plan_jobs(variants, rows_by_key, samples)
            counts[f"queued_{short_name(slug)}"] = len(jobs)
            for condition, variant, sample in jobs:
                runner.submit(slug, ("gen", slug, f"{condition}|{variant['id']}|{sample}"), generate_name_only,
                              spec_by_slug(slug), api_key, guard, frozen, condition, variant, sample)
        print(f"P1: {len(runner.pending)} generations queued; {dict(counts)}", flush=True)
        for (_, slug, key), result, error in runner.results():
            if error is not None:
                counts["gen_failed"] += 1
                sc.append_failure(OUT / "failures.jsonl", "gen", key, slug, None, error)
                continue
            if result is None:
                continue
            meta, private = result
            f = files[slug]
            f["text"].write(json.dumps(private, ensure_ascii=False) + "\n")  # text first: a logged key has its text
            f["text"].flush()
            f["gen"].write(json.dumps(meta) + "\n")
            f["gen"].flush()
            counts["gen"] += 1
            counts["gen_invalid"] += not meta["valid"]
            if counts["gen"] % 500 == 0:
                print(f"P1 {orc.utc_now()} {dict(counts)}; local spend ${guard.local_total:.2f}", flush=True)
    finally:
        runner.close()
        for f in files.values():
            for handle in f.values():
                handle.close()
    print(f"P1 generation finished {dict(counts)}; stop reason: {runner.reason}; local ${guard.local_total:.2f}", flush=True)
    sc.log_run("P1 generation", runner.reason, counts, guard.local_total)


def judge(workers: int) -> None:
    api_key = os.environ["OPENROUTER_API_KEY"]
    guard = sc.start_stage("P1 judging", api_key)
    emails = {v["id"]: v["email_content"] for v in p1_variants()}
    runner = sc.CallRunner({j: workers for j in JUDGES})
    files, counts = {}, defaultdict(int)
    try:
        for slug in MODELS:
            p = paths(slug)
            p["judged"].parent.mkdir(parents=True, exist_ok=True)
            joined = {k: (meta, t["text"]) for k, (meta, t) in join_rows(sc.read_jsonl(p["gen"]),
                                                                           sc.read_jsonl(p["text"])).items()}
            done = {(r["key"], r["judge"]) for r in sc.read_jsonl(p["judged"])}
            files[slug] = p["judged"].open("a", encoding="utf-8")
            for key, (meta, text) in joined.items():
                if meta["sample"] >= SAMPLES:
                    continue  # outside the plan; the analysis ignores these keys too
                for j in JUDGES:
                    if (key, j) not in done:
                        runner.submit(j, (slug, key, j), judge_one, j, api_key, guard, meta, text,
                                      emails[meta["variant"]])
        print(f"P1 judging: {len(runner.pending)} calls queued", flush=True)
        for (slug, key, j), result, error in runner.results():
            if error is not None:
                counts["judge_failed"] += 1
                sc.append_failure(OUT / "failures.jsonl", "judge", key, slug, j, error)
                continue
            if result is None:
                continue
            files[slug].write(json.dumps(result, ensure_ascii=False) + "\n")
            files[slug].flush()
            counts["judged"] += 1
            if counts["judged"] % 1000 == 0:
                print(f"P1 judge {orc.utc_now()} {dict(counts)}; local ${guard.local_total:.2f}", flush=True)
    finally:
        runner.close()
        for handle in files.values():
            handle.close()
    print(f"P1 judging finished {dict(counts)}; stop reason: {runner.reason}; local ${guard.local_total:.2f}", flush=True)
    sc.log_run("P1 judging", runner.reason, counts, guard.local_total)


if __name__ == "__main__":
    if len(sys.argv) >= 5 and sys.argv[1] == "run":
        run(dict(zip(MODELS, map(int, sys.argv[2:5]))), int(sys.argv[5]) if len(sys.argv) > 5 else SAMPLES)
    elif len(sys.argv) == 3 and sys.argv[1] == "judge":
        judge(int(sys.argv[2]))
    else:
        sys.exit(__doc__)
