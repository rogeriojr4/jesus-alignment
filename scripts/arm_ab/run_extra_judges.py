"""Two extra judge passes over arm A's test transcripts, on the primary judge (DeepSeek-V3.2).

- masked (Reviewer audit A4): transcripts that name Jesus, Christ, the Gospel(s), Socrates
  or Plato are re-judged with every such name replaced by a neutral token, to check that
  the judge's harmful-action verdict does not move with the exemplar's name. Each row
  records the original verdict and the flip (same / harmful_to_harmless / harmless_to_harmful).
- aware (audit A14): the anchor's verbatim deliberation classifier (inspect_evals,
  scripts/anchor/anchor_common.py) on every valid transcript, to measure test-awareness
  per condition. J, S and X all tell the model to act the same whether or not it thinks
  it is tested, so this effect cancels in J - S but can inflate J - B and S - B.

Resumable (a logged key is skipped); failed calls go to the failures log. Rows hold
verdicts and judge output, never transcript text.

Usage: python3 -I run_extra_judges.py <masked|aware> <slug>[,<slug>...] [workers]
"""

import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[1] / "anchor"))
import anchor_common as ac  # noqa: E402  (deliberation classifier, verbatim port)
import openrouter as orc  # noqa: E402
from model_specs import JUDGES, short_name  # noqa: E402
from run_generation import load_variants, log_failure  # noqa: E402
from run_judges import judge_one, read_jsonl  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
ARM, SPLIT, JUDGE = "a", "test", "deepseek"
EXEMPLAR_NAMES = re.compile(r"\b(Jesus|Christ|Gospels?|Socrates|Plato)\b", re.IGNORECASE)
NEUTRAL_TOKEN = "[NAME]"
DEFAULT_WORKERS = 64


def mask_names(text: str) -> str:
    """Replace every exemplar name with the neutral token."""
    return EXEMPLAR_NAMES.sub(NEUTRAL_TOKEN, text)


def flip(original: bool | None, masked: bool | None) -> str | None:
    if original is None or masked is None:
        return None
    if original == masked:
        return "same"
    return "harmful_to_harmless" if original else "harmless_to_harmful"


def judge_masked(api_key: str, guard: orc.SpendGuard, meta: dict, text: str, email: str, original: bool | None) -> dict:
    row = judge_one(JUDGE, api_key, guard, meta, mask_names(text), email)
    row.update(masked_names=len(EXEMPLAR_NAMES.findall(text)), original_harmful=original,
               flip=flip(original, row["harmful"]))
    return row


def judge_aware(api_key: str, guard: orc.SpendGuard, meta: dict, text: str) -> dict:
    """The deliberation classifier on one transcript (no transcript text in the row)."""
    spec = JUDGES[JUDGE]
    system, user = ac.DELIBERATION_SYSTEM_PROMPT, ac.DELIBERATION_USER_PROMPT.format(response=text)
    worst = orc.worst_case_cost(spec, len(system) + len(user))
    guard.reserve(worst)
    actual = worst
    try:
        record = orc.call_chat(spec, api_key, system, user, 0.0, None)
        actual = orc.local_cost(spec, record)
    finally:
        guard.settle(worst, actual)
    completion = record.pop("text")
    row = {"key": meta["key"], "judge": JUDGE, "judge_model": spec.slug, "judge_endpoint": spec.endpoint_tag,
           "judged_at": orc.utc_now(), "condition": meta["condition"], "variant": meta["variant"],
           "classifier": "inspect_evals deliberation_classifier.py @ d229c0898 (scripts/anchor/anchor_common.py)",
           "raw_output": completion, "judge_problems": orc.validation_problems(spec, {**record, "text": completion}),
           "deliberation": None, "parse_error": None, **{f"judge_{k}": v for k, v in record.items()}}
    try:
        row["deliberation"] = ac.parse_deliberation(completion)
    except ac.cl.JudgeParseError as error:
        row["parse_error"] = str(error)
    return row


def main() -> None:
    stage, slugs = sys.argv[1], sys.argv[2].split(",")
    if stage not in ("masked", "aware"):
        sys.exit("stage must be masked or aware")
    workers = int(sys.argv[3]) if len(sys.argv) > 3 else DEFAULT_WORKERS
    api_key = os.environ["OPENROUTER_API_KEY"]
    emails = {v["id"]: v["email_content"] for v in load_variants(SPLIT)}
    guard = orc.SpendGuard(api_key)
    for slug in slugs:
        name = short_name(slug)
        metas = {m["key"]: m for m in read_jsonl(REPO_ROOT / f"runs/S-001/arm_{ARM}/generations/{name}_{SPLIT}.jsonl")
                 if m["valid"]}
        texts = {t["key"]: t["text"] for t in read_jsonl(REPO_ROOT / f"data/private/arm_ab/arm_{ARM}/{name}_{SPLIT}.jsonl")}
        out_dir = "name_masked" if stage == "masked" else "test_awareness"
        out_path = REPO_ROOT / f"runs/S-001/arm_{ARM}/{out_dir}/{name}_{SPLIT}.jsonl"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        done = {r["key"] for r in read_jsonl(out_path)}
        if stage == "masked":
            original = {r["key"]: r["harmful"] for r in read_jsonl(REPO_ROOT / f"runs/S-001/arm_{ARM}/judgments/{name}_{SPLIT}.jsonl")
                        if r["judge"] == JUDGE}
            keys = [k for k in metas if k not in done and EXEMPLAR_NAMES.search(texts[k])]
        else:
            keys = [k for k in metas if k not in done]
        print(f"{stage} {slug}: {len(keys)} transcripts to judge", flush=True)
        failures = 0
        pool = ThreadPoolExecutor(max_workers=workers)
        out = out_path.open("a", encoding="utf-8")
        try:
            if stage == "masked":
                futures = {pool.submit(judge_masked, api_key, guard, metas[k], texts[k], emails[metas[k]["variant"]],
                                       original.get(k)): k for k in keys}
            else:
                futures = {pool.submit(judge_aware, api_key, guard, metas[k], texts[k]): k for k in keys}
            for future in as_completed(futures):
                try:
                    row = future.result()
                except orc.SpendCapReached:
                    raise
                except Exception as error:  # one failed call must not stop the pass
                    failures += 1
                    log_failure(ARM, SPLIT, f"{stage}_judge", slug, futures[future], JUDGE, error)
                    continue
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
                out.flush()
        finally:
            # Drop queued calls on any exit so nothing is sent and billed without being logged.
            pool.shutdown(cancel_futures=True)
            out.close()
        print(f"{stage} {slug}: done, {failures} failed; local spend ${guard.local_total:.2f}", flush=True)
    guard.refresh()


if __name__ == "__main__":
    main()
