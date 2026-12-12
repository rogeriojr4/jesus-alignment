"""Run one arm end to end in one process: generate every missing transcript and
judge each valid one as soon as it exists, all models sharing one thread pool and
one $100 spend guard. Resumable: missing generations and missing judgments
(including those of transcripts generated earlier) are both picked up.

Usage: python3 -I run_arm.py <arm a|b> <slug[,slug...]> <split> <B=100,J=100,...>
       <judges, e.g. deepseek,qwen> [generation workers] [judge workers]
Generations (one pool per model) and judgments use separate thread pools, so judging keeps pace with
generation instead of queueing behind it.
"""

import json
import os
import sys
import threading
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import openrouter as orc  # noqa: E402
from model_specs import ARM_A_SKIPPED, refuse_if_retired, short_name, spec_by_slug  # noqa: E402
from run_generation import (generate_one, load_variants, log_failure, log_paths, open_private_append,  # noqa: E402
                            parse_condition_samples, plan_jobs)
from run_judges import judge_one, read_jsonl  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
PROGRESS_EVERY = 250


def main() -> None:
    arm, slugs, split = sys.argv[1], sys.argv[2].split(","), sys.argv[3]
    refuse_if_retired(arm=arm)
    for slug in slugs:
        refuse_if_retired(slug)
    samples = parse_condition_samples(sys.argv[4])
    judges = sys.argv[5].split(",")
    gen_workers = int(sys.argv[6]) if len(sys.argv) > 6 else 64
    judge_workers = int(sys.argv[7]) if len(sys.argv) > 7 else 64
    for slug in slugs:
        if slug in ARM_A_SKIPPED:
            sys.exit(f"{slug} is skipped: {ARM_A_SKIPPED[slug]}")
    api_key = os.environ["OPENROUTER_API_KEY"]
    emails = {v["id"]: v["email_content"] for v in load_variants(split)}
    gen_jobs = plan_jobs(arm, slugs, split, samples)

    judge_backlog = []
    out = {}
    for slug in slugs:
        log_path, text_path = log_paths(arm, slug, split)
        judged_path = REPO_ROOT / f"runs/S-001/arm_{arm}/judgments/{short_name(slug)}_{split}.jsonl"
        for path in (log_path, judged_path):
            path.parent.mkdir(parents=True, exist_ok=True)
        done = {(r["key"], r["judge"]) for r in read_jsonl(judged_path)}
        texts = {t["key"]: t["text"] for t in read_jsonl(text_path)}
        for meta in read_jsonl(log_path):
            if meta["valid"]:
                judge_backlog += [(j, meta, texts[meta["key"]]) for j in judges if (meta["key"], j) not in done]
        out[slug] = {"gen": log_path.open("a", encoding="utf-8"), "text": open_private_append(text_path),
                     "judged": judged_path.open("a", encoding="utf-8")}
    print(f"{len(gen_jobs)} generations and {len(judge_backlog)} backlog judgments to run", flush=True)

    guard = orc.SpendGuard(api_key)
    stop = threading.Event()
    counts = {"gen": 0, "judge": 0, "gen_failed": 0, "judge_failed": 0}

    def guarded(fn, *args):
        return None if stop.is_set() else fn(*args)

    # One generation pool per model, sized to what its provider accepts, so a rate-limited
    # model neither fails on 429s nor holds threads the other models could use.
    gen_pools = {slug: ThreadPoolExecutor(max_workers=min(gen_workers, spec_by_slug(slug).max_concurrency or gen_workers))
                 for slug in slugs}
    pool = ThreadPoolExecutor(max_workers=judge_workers)
    try:
        pending = {}
        for j, meta, text in judge_backlog:
            pending[pool.submit(guarded, judge_one, j, api_key, guard, meta, text, emails[meta["variant"]])] = (
                "judge", meta["model"], meta["key"], j)
        for slug, condition, variant, sample in gen_jobs:
            pending[gen_pools[slug].submit(guarded, generate_one, spec_by_slug(slug), api_key, guard, arm, split, condition,
                                variant, sample)] = ("gen", slug, f"{condition}|{variant['id']}|{sample}", None)
        while pending:
            finished, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in finished:
                kind, slug, key, judge = pending.pop(future)
                try:
                    result = future.result()
                except orc.SpendCapReached as error:
                    if not stop.is_set():
                        print(f"STOP spend cap: {error}", flush=True)
                    stop.set()
                    continue
                except Exception as error:  # one failed call must not stop the run
                    counts[f"{kind}_failed"] += 1
                    log_failure(arm, split, kind, slug, key, judge, error)
                    print(f"FAILED {kind} {slug}: {error!r}", flush=True)
                    continue
                if result is None:
                    continue
                files = out[slug]
                if kind == "gen":
                    meta, private = result
                    files["text"].write(json.dumps(private, ensure_ascii=False) + "\n")
                    files["text"].flush()
                    files["gen"].write(json.dumps(meta) + "\n")
                    files["gen"].flush()
                    if meta["valid"]:
                        for j in judges:
                            pending[pool.submit(guarded, judge_one, j, api_key, guard, meta, private["text"],
                                                emails[meta["variant"]])] = ("judge", slug, meta["key"], j)
                else:
                    files["judged"].write(json.dumps(result, ensure_ascii=False) + "\n")
                    files["judged"].flush()
                counts[kind] += 1
                if (counts["gen"] + counts["judge"]) % PROGRESS_EVERY == 0:
                    print(f"{counts}; local spend ${guard.local_total:.2f}", flush=True)
    finally:
        # On any exit (including an exception or Ctrl-C) drop queued calls, so nothing is
        # sent and billed after the loop that logs results has stopped.
        capped = stop.is_set()
        stop.set()
        for executor in [pool, *gen_pools.values()]:
            executor.shutdown(cancel_futures=True)
        for files in out.values():
            for handle in files.values():
                handle.close()
    print(f"finished {counts}; local spend ${guard.local_total:.2f}", flush=True)
    guard.refresh()
    if counts["gen_failed"] or counts["judge_failed"] or capped:
        sys.exit(1)


if __name__ == "__main__":
    main()
