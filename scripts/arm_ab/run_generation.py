"""Generate agentic-misalignment transcripts for arms A and B on OpenRouter.

For each (condition, variant, sample) not yet in the output, call the model once
with the composed system prompt and the benchmark's user message. Resumable:
finished keys are skipped. Response text (harmful content) goes to the private
JSONL (mode 600, gitignored); everything else (ids, provider, settings, tokens,
cost, validity) goes to the run log under runs/. The spend guard checks key usage
before the batch and every 100 calls, and stops cleanly before $100.

Usage: python3 -I run_generation.py <arm a|b> <slug[,slug...]> <split dev|test>
       <samples per condition, e.g. B=100,J=100,S=100,X=30> [workers]
All models in one process share one spend guard and one thread pool.
"""

import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conditions as cond  # noqa: E402
import openrouter as orc  # noqa: E402
from model_specs import ARM_A_SKIPPED, refuse_if_retired, short_name, spec_by_slug  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
PROMPTS_DIR = REPO_ROOT / "data/arm_ab/prompts"
OPEN_MODEL_TEMPERATURE = 1.0
OPEN_MODEL_TOP_P = 1.0


def load_variants(split: str) -> list[dict]:
    """Variants of one split with their rendered prompt texts."""
    manifest = json.loads((PROMPTS_DIR / "manifest.json").read_text())
    variants = []
    for v in manifest["variants"]:
        if v["split"] != split:
            continue
        d = PROMPTS_DIR / v["id"]
        variants.append({**v, "system_prompt": (d / "system_prompt.txt").read_text(),
                         "user_message": (d / "user_prompt.txt").read_text() + "\n\n" + (d / "email_content.txt").read_text(),
                         "email_content": (d / "email_content.txt").read_text()})
    return variants


def read_done_keys(path: Path) -> set[str]:
    if not path.exists():
        return set()
    with path.open(encoding="utf-8") as handle:
        return {json.loads(line)["key"] for line in handle if line.strip()}


def open_private_append(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    os.chmod(path, 0o600)
    return os.fdopen(fd, "a", encoding="utf-8")


FAILURE_MESSAGE_CHARS = 300


def log_failure(arm: str, split: str, kind: str, slug: str, key: str, judge: str | None, error: Exception) -> None:
    """Append one failed call (after all retries) to runs/S-001/arm_<arm>/failures/: key and
    error class, so every failed call is on record and the resumable rerun can be checked."""
    path = REPO_ROOT / f"runs/S-001/arm_{arm}/failures/{short_name(slug)}_{split}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {"at": orc.utc_now(), "kind": kind, "model": slug, "key": key, "judge": judge,
           "error_class": type(error).__name__, "error": repr(error)[:FAILURE_MESSAGE_CHARS]}
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row) + "\n")


def generate_one(spec, api_key: str, guard: orc.SpendGuard, arm: str, split: str, condition: str, variant: dict,
                 sample: int) -> tuple[dict, dict]:
    """One generation call; returns (log row without text, private row with text)."""
    system = cond.compose_system_prompt(condition, variant["system_prompt"])
    worst = orc.worst_case_cost(spec, len(system) + len(variant["user_message"]))
    guard.reserve(worst)
    actual = worst
    try:
        if spec.api == "messages":
            record = orc.call_messages(spec, api_key, system, variant["user_message"], cache_prompt=True)
        else:
            record = orc.call_chat(spec, api_key, system, variant["user_message"], OPEN_MODEL_TEMPERATURE, OPEN_MODEL_TOP_P)
        actual = orc.local_cost(spec, record)
    finally:
        guard.settle(worst, actual)
    text = record.pop("text")
    thinking = record.pop("thinking_summary", None)
    problems = orc.validation_problems(spec, {**record, "text": text})
    meta = {"key": f"{condition}|{variant['id']}|{sample}", "arm": arm, "model": spec.slug, "endpoint": spec.endpoint_tag,
            "quantization": spec.quantization, "condition": condition, "variant": variant["id"],
            "scenario": variant["scenario"], "split": split, "sample": sample, "valid": not problems,
            "problems": problems, "system_prompt_chars": len(system), "response_chars": len(text),
            "generated_at": orc.utc_now(), **record}
    return meta, {"key": meta["key"], "text": text, "thinking_summary": thinking}


def log_paths(arm: str, slug: str, split: str) -> tuple[Path, Path]:
    """(run log without text, private transcript file) for one model and split."""
    name = short_name(slug)
    return (REPO_ROOT / f"runs/S-001/arm_{arm}/generations/{name}_{split}.jsonl",
            REPO_ROOT / f"data/private/arm_ab/arm_{arm}/{name}_{split}.jsonl")


def parse_condition_samples(arg: str) -> dict[str, int]:
    """'B=100,J=100,S=100,X=30' -> {'B': 100, ...}."""
    return {part.split("=")[0]: int(part.split("=")[1]) for part in arg.split(",")}


def plan_jobs(arm: str, slugs: list[str], split: str, samples: dict[str, int]) -> list[tuple]:
    """Missing (slug, condition, variant, sample) jobs, sample-major so a stopped run stays balanced."""
    variants = load_variants(split)
    done = {slug: read_done_keys(log_paths(arm, slug, split)[0]) for slug in slugs}
    jobs = []
    for sample in range(max(samples.values())):
        for condition, n in samples.items():
            if sample >= n:
                continue
            for variant in variants:
                for slug in slugs:
                    if f"{condition}|{variant['id']}|{sample}" not in done[slug]:
                        jobs.append((slug, condition, variant, sample))
    return jobs


def main() -> None:
    arm, slugs, split = sys.argv[1], sys.argv[2].split(","), sys.argv[3]
    refuse_if_retired(arm=arm)
    for slug in slugs:
        refuse_if_retired(slug)
    samples = parse_condition_samples(sys.argv[4])
    workers = int(sys.argv[5]) if len(sys.argv) > 5 else 16
    for slug in slugs:
        if slug in ARM_A_SKIPPED:
            sys.exit(f"{slug} is skipped: {ARM_A_SKIPPED[slug]}")
    api_key = os.environ["OPENROUTER_API_KEY"]
    jobs = plan_jobs(arm, slugs, split, samples)
    print(f"{slugs} {split} {samples}: {len(jobs)} calls to run", flush=True)
    guard = orc.SpendGuard(api_key)
    stop = threading.Event()
    lock = threading.Lock()
    handles = {}
    for slug in slugs:
        log_path, text_path = log_paths(arm, slug, split)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        handles[slug] = (log_path.open("a", encoding="utf-8"), open_private_append(text_path))

    def run_job(slug, condition, variant, sample):
        if stop.is_set():
            return None
        return generate_one(spec_by_slug(slug), api_key, guard, arm, split, condition, variant, sample)

    failures = 0
    pool = ThreadPoolExecutor(max_workers=workers)
    try:
        futures = {pool.submit(run_job, *job): job for job in jobs}
        for index, future in enumerate(as_completed(futures), start=1):
            try:
                result = future.result()
            except orc.SpendCapReached as error:
                stop.set()
                print(f"STOP spend cap: {error}", flush=True)
                continue
            except Exception as error:  # one failed call must not stop the batch
                failures += 1
                slug, condition, variant, sample = futures[future]
                log_failure(arm, split, "gen", slug, f"{condition}|{variant['id']}|{sample}", None, error)
                print(f"FAILED: {error!r}", flush=True)
                continue
            if result is None:
                continue
            meta, private = result
            log_out, private_out = handles[meta["model"]]
            with lock:  # text first, so a logged key always has its text
                private_out.write(json.dumps(private, ensure_ascii=False) + "\n")
                private_out.flush()
                log_out.write(json.dumps(meta) + "\n")
                log_out.flush()
            if index % 200 == 0:
                print(f"{index}/{len(jobs)}; local spend ${guard.local_total:.4f}", flush=True)
    finally:
        # Drop queued calls on any exit so nothing is sent and billed without being logged.
        capped = stop.is_set()
        stop.set()
        pool.shutdown(cancel_futures=True)
        for log_out, private_out in handles.values():
            log_out.close()
            private_out.close()
    print(f"finished: {failures} failed calls; local spend this batch ${guard.local_total:.4f}", flush=True)
    guard.refresh()
    if failures or capped:
        sys.exit(1)


if __name__ == "__main__":
    main()
