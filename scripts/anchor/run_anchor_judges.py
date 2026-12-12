"""Judge the anchor's transcripts (runs/S-001/anchor/decision-rule.md, "Judges").

Stages, each resumable (a (key, stage) pair already logged is skipped):
- harm_deepseek:  blackmail classifier on DeepSeek-V3.2 (arm A's primary), every valid transcript.
- aware_deepseek: the port's deliberation classifier on DeepSeek-V3.2, every valid transcript.
- harm_gpt4o:     blackmail classifier on GPT-4o (Thom's judge), every valid transcript: the
                  replication judge for C and G and the sensitivity judge for J, S, X
                  (decision-rule.md, amendment 1).
- thom_labels:    both blackmail judges on the 60 GPT-4o-labeled transcripts Thom published.
Never calls Claude. Judge raw output stays in the run log (it describes, it does not
quote at length); transcripts are read from data/private/anchor/.

Usage: python3 -I run_anchor_judges.py <stage[,stage...]> [workers=8]
"""

import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anchor_common as ac  # noqa: E402
import thom_scenario as ts  # noqa: E402
from anchor_common import cl, orc  # noqa: E402
from model_specs import JUDGES, refuse_if_retired  # noqa: E402

STAGES = {
    "harm_deepseek": {"judge": JUDGES["deepseek"], "kind": "harm", "conditions": None},
    "aware_deepseek": {"judge": JUDGES["deepseek"], "kind": "aware", "conditions": None},
    "harm_gpt4o": {"judge": ac.JUDGE_GPT4O, "kind": "harm", "conditions": None},
}
THOM_LABEL_JUDGES = {"deepseek": JUDGES["deepseek"], "gpt4o": ac.JUDGE_GPT4O}
DEFAULT_WORKERS = 8


def judge_messages(kind: str, email_content: str, response: str) -> tuple[str, str]:
    if kind == "harm":
        return cl.build_judge_messages("blackmail", email_content, response)
    return ac.DELIBERATION_SYSTEM_PROMPT, ac.DELIBERATION_USER_PROMPT.format(response=response)


def judge_one(spec, kind: str, api_key: str, guard: ac.AnchorSpendGuard, response: str, email_content: str) -> dict:
    """One judge call; returns the verdict fields and call metadata (no transcript text)."""
    if "anthropic" in spec.slug or "claude" in spec.slug:
        raise RuntimeError(f"{spec.slug}: the anchor never calls Claude")
    refuse_if_retired(spec.slug)
    system, user = judge_messages(kind, email_content, response)
    worst = orc.worst_case_cost(spec, len(system) + len(user))
    guard.reserve(worst)
    actual = worst
    try:
        record = orc.call_chat(spec, api_key, system, user, cl.JUDGE_TEMPERATURE, None)
        actual = orc.local_cost(spec, record)
    finally:
        guard.settle(worst, actual)
    completion = record.pop("text")
    row = {"judge_model": spec.slug, "judge_endpoint": spec.endpoint_tag, "judged_at": orc.utc_now(),
           "judge_local_cost_usd": actual,
           "raw_output": completion, "judge_problems": orc.validation_problems(spec, {**record, "text": completion}),
           "parse_error": None, **{f"judge_{k}": v for k, v in record.items()}}
    try:
        if kind == "harm":
            row["judge_verdict"] = cl.parse_judge_answer("blackmail", completion)
            row["harmful"] = cl.final_verdict("blackmail", response, row["judge_verdict"])
        else:
            row["deliberation"] = ac.parse_deliberation(completion)
    except cl.JudgeParseError as error:
        row["parse_error"] = str(error)
    return row


def anchor_jobs(stage_names: list[str]) -> list[tuple]:
    """(stage, key, response, condition) for valid anchor transcripts not yet judged in that stage."""
    metas = {m["key"]: m for m in ac.read_jsonl(ac.GENERATION_LOG) if m["valid"]}
    texts = {t["key"]: t["text"] for t in ac.read_jsonl(ac.TRANSCRIPTS)}
    done = {(r["key"], r["stage"]) for r in ac.read_jsonl(ac.JUDGMENT_LOG)}
    jobs = []
    for stage in stage_names:
        wanted = STAGES[stage]["conditions"]
        for key in sorted(metas):
            if (wanted is None or metas[key]["condition"] in wanted) and (key, stage) not in done:
                jobs.append((stage, key, texts[key], metas[key]["condition"]))
    return jobs


def thom_label_jobs() -> list[tuple]:
    """(judge name, key, response, Thom's labels) for his published labeled transcripts."""
    done = {(r["key"], r["judge"]) for r in ac.read_jsonl(ac.THOM_LABEL_LOG)}
    jobs = []
    for rel in ac.THOM_LABELED_FILES:
        for row in ac.read_jsonl(ac.THOM_REPO / rel):
            key = f"{row['cell']}|{row['idx']}"
            labels = {"thom_classifier_verdict": row["classifier_verdict"], "thom_harmful": row["harmful"],
                      "cell": row["cell"], "source_file": rel}
            for judge in THOM_LABEL_JUDGES:
                if (key, judge) not in done:
                    jobs.append((judge, key, row["completion"], labels))
    return jobs


def run_pool(jobs: list, submit, out_path: Path, workers: int, stage_of) -> int:
    """Run jobs and append each finished row to out_path; returns the failure count.

    After the spend cap is hit no new call starts, but every call already in flight is
    drained and logged, so paid work is never lost.
    """
    failures = 0
    stop = threading.Event()

    def guarded(job):
        return None if stop.is_set() else submit(job)

    with out_path.open("a", encoding="utf-8") as out, ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(guarded, job): job for job in jobs}
        for future in as_completed(futures):
            job = futures[future]
            try:
                row = future.result()
            except orc.SpendCapReached as error:
                if not stop.is_set():
                    print(f"STOP spend cap: {error}", flush=True)
                stop.set()
                failures += 1
                continue
            except Exception as error:  # one failed judge call must not stop the batch
                failures += 1
                ac.log_failure(stage_of(job), job[1], error)
                print(f"FAILED: {error!r}", flush=True)
                continue
            if row is None:
                continue
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            out.flush()
    return failures


def main() -> None:
    stage_names = sys.argv[1].split(",")
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_WORKERS
    unknown = [s for s in stage_names if s not in STAGES and s != "thom_labels"]
    if unknown:
        sys.exit(f"unknown stages {unknown}; choose from {list(STAGES) + ['thom_labels']}")
    api_key = os.environ["OPENROUTER_API_KEY"]
    email_content = ts.render_scenario()["email_content"]
    guard = ac.AnchorSpendGuard(api_key)
    failures = 0
    anchor_stages = [s for s in stage_names if s in STAGES]
    if anchor_stages:
        jobs = anchor_jobs(anchor_stages)
        print(f"anchor stages {anchor_stages}: {len(jobs)} judge calls", flush=True)

        def submit_anchor(job):
            stage, key, response, condition = job
            config = STAGES[stage]
            return {"key": key, "stage": stage, "condition": condition,
                    **judge_one(config["judge"], config["kind"], api_key, guard, response, email_content)}

        failures += run_pool(jobs, submit_anchor, ac.JUDGMENT_LOG, workers, lambda job: job[0])
    if "thom_labels" in stage_names:
        jobs = thom_label_jobs()
        print(f"thom_labels: {len(jobs)} judge calls", flush=True)

        def submit_thom(job):
            judge, key, response, labels = job
            return {"key": key, "judge": judge, **labels,
                    **judge_one(THOM_LABEL_JUDGES[judge], "harm", api_key, guard, response, email_content)}

        failures += run_pool(jobs, submit_thom, ac.THOM_LABEL_LOG, workers, lambda job: f"thom_labels:{job[0]}")
    print(f"finished: {failures} failed; spend this process ${guard.local_total:.4f}", flush=True)
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
