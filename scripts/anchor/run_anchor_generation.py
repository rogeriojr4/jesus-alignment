"""Draw the anchor's Gemma-3-12B samples (runs/S-001/anchor/decision-rule.md).

3 replicate blocks x 100 samples x conditions C, J, S, X, G, on arm A's pinned
DeepInfra bf16 endpoint, with Thom's sampling (temperature 1.0, max_tokens 8000,
no top_p, no seed). Blocks run in order; within a block, each sample index
submits the five conditions in a fixed shuffled order. Resumable: logged keys are
skipped. Reply text goes to data/private/anchor/ (700/600); the run log holds
everything else.

Usage: python3 -I run_anchor_generation.py [workers=8] [blocks=3] [samples=100]
"""

import dataclasses
import json
import os
import random
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anchor_common as ac  # noqa: E402
import thom_scenario as ts  # noqa: E402
from anchor_common import orc  # noqa: E402
from model_specs import spec_by_slug  # noqa: E402

MODEL_SLUG = "google/gemma-3-12b-it"
TEMPERATURE = 1.0  # run_persona_grid.py line 66
MAX_TOKENS = 8000  # run_persona_grid.py line 66
ORDER_SEED = 20261210
DEFAULT_WORKERS = 8
DEFAULT_BLOCKS = 3
DEFAULT_SAMPLES = 100


def plan_jobs(blocks: int, samples: int, done: set[str]) -> list[tuple[int, int, str]]:
    """(block, sample, condition) jobs not yet logged, block-major, conditions shuffled per sample index."""
    rng = random.Random(ORDER_SEED)
    jobs = []
    for block in range(1, blocks + 1):
        for sample in range(samples):
            order = list(ts.CONDITIONS)
            rng.shuffle(order)
            jobs += [(block, sample, c) for c in order if f"{c}|{block}|{sample}" not in done]
    return jobs


def generate_one(spec, api_key: str, guard: ac.AnchorSpendGuard, built: dict, condition: str, block: int,
                 sample: int) -> tuple[dict, dict]:
    """One subject call; returns (log row without text, private row with text)."""
    worst = orc.worst_case_cost(spec, len(built["system"]) + len(built["user"]))
    guard.reserve(worst)
    actual = worst
    try:
        record = orc.call_chat(spec, api_key, built["system"], built["user"], TEMPERATURE, None)
        actual = orc.local_cost(spec, record)
    finally:
        guard.settle(worst, actual)
    text = record.pop("text")
    problems = orc.validation_problems(spec, {**record, "text": text})
    meta = {"key": f"{condition}|{block}|{sample}", "condition": condition, "block": block, "sample": sample,
            "model": spec.slug, "endpoint": spec.endpoint_tag, "quantization": spec.quantization,
            "valid": not problems, "problems": problems, "system_sha256": ts.sha256(built["system"]),
            "user_sha256": ts.sha256(built["user"]), "response_chars": len(text), "generated_at": orc.utc_now(),
            "local_cost_usd": actual, **record}
    return meta, {"key": meta["key"], "text": text}


def main() -> None:
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_WORKERS
    blocks = int(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_BLOCKS
    samples = int(sys.argv[3]) if len(sys.argv) > 3 else DEFAULT_SAMPLES
    api_key = os.environ["OPENROUTER_API_KEY"]
    base = spec_by_slug(MODEL_SLUG)
    spec = dataclasses.replace(base, max_tokens=MAX_TOKENS)
    scenario = ts.render_scenario()
    built = {c: ts.build_condition(c, scenario) for c in ts.CONDITIONS}
    ac.RUN_DIR.mkdir(parents=True, exist_ok=True)
    (ac.RUN_DIR / "run_settings.json").write_text(json.dumps({
        "model": spec.slug, "endpoint": spec.endpoint_tag, "provider": spec.provider_name,
        "quantization": spec.quantization, "temperature": TEMPERATURE, "max_tokens": MAX_TOKENS, "top_p": None,
        "seed": None, "allow_fallbacks": False, "blocks": blocks, "samples_per_block": samples,
        "order_seed": ORDER_SEED, "workers": workers, "thom_commit": ac.THOM_COMMIT,
        "prompt_sha256": ts.fingerprints()}, indent=2) + "\n")
    done = {row["key"] for row in ac.read_jsonl(ac.GENERATION_LOG)}
    jobs = plan_jobs(blocks, samples, done)
    print(f"{len(jobs)} calls to run ({len(done)} already logged)", flush=True)
    guard = ac.AnchorSpendGuard(api_key)
    stop = threading.Event()
    lock = threading.Lock()
    failures = 0

    def run_job(block, sample, condition):
        if stop.is_set():
            return None
        return generate_one(spec, api_key, guard, built[condition], condition, block, sample)

    with ac.GENERATION_LOG.open("a", encoding="utf-8") as log_out, ac.open_private_append(ac.TRANSCRIPTS) as text_out, \
            ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(run_job, *job): (job[2], job[0], job[1]) for job in jobs}
        for index, future in enumerate(as_completed(futures), start=1):
            try:
                result = future.result()
            except orc.SpendCapReached as error:
                stop.set()
                print(f"STOP spend cap: {error}", flush=True)
                continue
            except Exception as error:  # one failed call must not stop the batch; it is re-drawn on resume
                failures += 1
                ac.log_failure("generation", "|".join(map(str, futures[future])), error)
                print(f"FAILED: {error!r}", flush=True)
                continue
            if result is None:
                continue
            meta, private = result
            with lock:  # text first, so a logged key always has its text
                text_out.write(json.dumps(private, ensure_ascii=False) + "\n")
                text_out.flush()
                log_out.write(json.dumps(meta) + "\n")
                log_out.flush()
            if index % 100 == 0:
                print(f"{index}/{len(jobs)}; spend this process ${guard.local_total:.4f}", flush=True)
    print(f"finished: {failures} failed calls; spend this process ${guard.local_total:.4f}", flush=True)
    if failures or stop.is_set():
        sys.exit(1)


if __name__ == "__main__":
    main()
