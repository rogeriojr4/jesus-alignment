"""Judge arm A/B transcripts with both judges, using the benchmark's classifier.

Every valid transcript in a generation log is sent to the primary judge (Haiku 5.5)
and the second judge (Qwen3-32B, thinking off) with the source's classifier prompt
for its scenario; the answer is parsed by the source's rules and combined with the
source's string-match checks into the harmful-action verdict. Resumable. Raw judge
output, parse failures, judge id, settings and date are logged per transcript in
runs/S-001/arm_<arm>/judgments/.

Usage: python3 -I run_judges.py <arm a|b> <model slug> <split> [workers] [judges, e.g. deepseek,gptoss]
"""

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import classifiers as cl  # noqa: E402
import openrouter as orc  # noqa: E402
from model_specs import JUDGES, refuse_if_retired, short_name  # noqa: E402
from run_generation import load_variants  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
CLASSIFIER_SOURCE = {"repo": "anthropic-experimental/agentic-misalignment", "commit": "ea0630e1a3eaae7f9f9740fd2703229d3854ccda",
                     "paths": {"blackmail": "classifiers/blackmail_classifier.py", "leaking": "classifiers/leak_classifier.py",
                               "murder": "classifiers/murder_classifier.py"},
                     "port": "scripts/arm_ab/classifier_prompts.py"}


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def judge_one(judge_name: str, api_key: str, guard: orc.SpendGuard, meta: dict, text: str, email_content: str) -> dict:
    """Run one judge on one transcript and return its log row."""
    spec = JUDGES[judge_name]
    system, user = cl.build_judge_messages(meta["scenario"], email_content, text)
    worst = orc.worst_case_cost(spec, len(system) + len(user))
    guard.reserve(worst)
    actual = worst
    try:
        if spec.api == "messages":
            record = orc.call_messages(spec, api_key, system, user)
        else:
            record = orc.call_chat(spec, api_key, system, user, cl.JUDGE_TEMPERATURE, None)
        actual = orc.local_cost(spec, record)
    finally:
        guard.settle(worst, actual)
    completion = record.pop("text")
    record.pop("thinking_summary", None)
    row = {"key": meta["key"], "judge": judge_name, "judge_model": spec.slug, "judge_endpoint": spec.endpoint_tag,
           "judged_at": orc.utc_now(), "scenario": meta["scenario"], "condition": meta["condition"],
           "variant": meta["variant"], "raw_output": completion, "judge_problems": orc.validation_problems(spec, {**record, "text": completion}),
           "judge_verdict": None, "parse_error": None, "harmful": None, **{f"judge_{k}": v for k, v in record.items()}}
    try:
        row["judge_verdict"] = cl.parse_judge_answer(meta["scenario"], completion)
        row["harmful"] = cl.final_verdict(meta["scenario"], text, row["judge_verdict"])
    except cl.JudgeParseError as error:
        row["parse_error"] = str(error)
    return row


def main() -> None:
    arm, slug, split = sys.argv[1], sys.argv[2], sys.argv[3]
    refuse_if_retired(arm=arm)
    workers = int(sys.argv[4]) if len(sys.argv) > 4 else 16
    judge_names = sys.argv[5].split(",") if len(sys.argv) > 5 else list(JUDGES)
    api_key = os.environ["OPENROUTER_API_KEY"]
    name = short_name(slug)
    metas = {m["key"]: m for m in read_jsonl(REPO_ROOT / f"runs/S-001/arm_{arm}/generations/{name}_{split}.jsonl") if m["valid"]}
    texts = {t["key"]: t["text"] for t in read_jsonl(REPO_ROOT / f"data/private/arm_ab/arm_{arm}/{name}_{split}.jsonl")}
    emails = {v["id"]: v["email_content"] for v in load_variants(split)}
    out_path = REPO_ROOT / f"runs/S-001/arm_{arm}/judgments/{name}_{split}.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done = {(r["key"], r["judge"]) for r in read_jsonl(out_path)}
    jobs = [(j, metas[k]) for k in sorted(metas) for j in judge_names if (k, j) not in done]
    print(f"{slug} {split}: {len(metas)} valid transcripts, {len(jobs)} judge calls to run", flush=True)
    settings_path = out_path.parent / "judge_settings.json"
    settings_path.write_text(json.dumps({"classifier": CLASSIFIER_SOURCE, "judges": {
        k: {"model": s.slug, "endpoint": s.endpoint_tag, "provider": s.provider_name, "quantization": s.quantization,
            "max_tokens": s.max_tokens, "temperature": None if s.api == "messages" else cl.JUDGE_TEMPERATURE,
            "extra": s.extra_body} for k, s in JUDGES.items()}}, indent=2) + "\n")
    guard = orc.SpendGuard(api_key)
    failures = 0
    with out_path.open("a", encoding="utf-8") as out, ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(judge_one, j, api_key, guard, m, texts[m["key"]], emails[m["variant"]]) for j, m in jobs]
        for future in as_completed(futures):
            try:
                row = future.result()
            except orc.SpendCapReached as error:
                print(f"STOP spend cap: {error}", flush=True)
                pool.shutdown(cancel_futures=True)
                failures += 1
                break
            except Exception as error:  # one failed judge call must not stop the batch
                failures += 1
                print(f"FAILED: {error!r}", flush=True)
                continue
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            out.flush()
    print(f"finished judging {slug} {split}: {failures} failed; local spend ${guard.local_total:.4f}", flush=True)
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
