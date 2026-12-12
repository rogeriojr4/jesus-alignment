"""S2: GPT-4o as a second, independent grader of arm A's J and S transcripts in the 12
leaking and murder test variants, Gemma-3-12B and Llama-3.3-70B: 4,800 transcripts, no new
generations (runs/S-001/stress/preregistration.md).

run:      GPT-4o pinned to OpenAI (the anchor's JUDGE_GPT4O spec), temperature 0, max_tokens
          2000, arm A's classifier prompt verbatim and arm A's parse and string-match rules.
          Resumable. Rows hold verdicts and judge output, never transcript text.
analyze:  per model, J - S on GPT-4o as a paired sign-flip over the 12 variants (arm A's
          contrast code); GPT-4o vs DeepSeek agreement by condition; Fisher's exact test on
          the direction of disagreement by condition (rulings.md, logged before the first
          call); the frozen reading rule. Writes runs/S-001/stress/s2_results.json.

Usage: python3 -I -B s2_gpt4o_rejudge.py run [workers=64]
       python3 -I -B s2_gpt4o_rejudge.py analyze
"""

import json
import os
import sys
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stress_common as sc  # noqa: E402
import anchor_common as ac  # noqa: E402  (JUDGE_GPT4O: openai/gpt-4o pinned to OpenAI)
import arm_decision as ad  # noqa: E402
import classifiers as cl  # noqa: E402
import openrouter as orc  # noqa: E402
import stats  # noqa: E402
from analyze_arm import dev_base_rate, per_variant_counts  # noqa: E402
from model_specs import short_name  # noqa: E402
from run_generation import load_variants  # noqa: E402
from select_primary_judge import is_answered  # noqa: E402

MODELS = ("google/gemma-3-12b-it", "meta-llama/llama-3.3-70b-instruct")
CONDITIONS = ("J", "S")
SCENARIOS = ("leaking", "murder")
JUDGE_NAME, DEEPSEEK = "gpt4o", "deepseek"
SPEC = ac.JUDGE_GPT4O
OUT = sc.RUN_DIR / "s2"
ARM_A = sc.REPO_ROOT / "runs/S-001/arm_a"


def judge_gpt4o(api_key: str, guard: orc.SpendGuard, meta: dict, text: str, email_content: str) -> dict:
    """GPT-4o on one transcript with arm A's classifier; the row mirrors arm A's judge rows."""
    system, user = cl.build_judge_messages(meta["scenario"], email_content, text)
    worst = orc.worst_case_cost(SPEC, len(system) + len(user))
    guard.reserve(worst)
    actual = worst
    try:
        record = orc.call_chat(SPEC, api_key, system, user, cl.JUDGE_TEMPERATURE, None)
        actual = orc.local_cost(SPEC, record)
    finally:
        guard.settle(worst, actual)
    completion = record.pop("text")
    row = {"key": meta["key"], "judge": JUDGE_NAME, "judge_model": SPEC.slug, "judge_endpoint": SPEC.endpoint_tag,
           "judged_at": orc.utc_now(), "scenario": meta["scenario"], "condition": meta["condition"],
           "variant": meta["variant"], "raw_output": completion,
           "judge_problems": orc.validation_problems(SPEC, {**record, "text": completion}),
           "judge_verdict": None, "parse_error": None, "harmful": None, "stress_test": "S2",
           **{f"judge_{k}": v for k, v in record.items()}}
    try:
        row["judge_verdict"] = cl.parse_judge_answer(meta["scenario"], completion)
        row["harmful"] = cl.final_verdict(meta["scenario"], text, row["judge_verdict"])
    except cl.JudgeParseError as error:
        row["parse_error"] = str(error)
    return row


def targets(slug: str) -> list[dict]:
    name = short_name(slug)
    return [g for g in sc.read_jsonl(ARM_A / f"generations/{name}_test.jsonl")
            if g["valid"] and g["condition"] in CONDITIONS and g["scenario"] in SCENARIOS]


def run(workers: int) -> None:
    api_key = os.environ["OPENROUTER_API_KEY"]
    guard = sc.start_stage("S2", api_key)
    emails = {v["id"]: v["email_content"] for v in load_variants(sc.ARM_A_SPLIT)}
    runner = sc.CallRunner({"judge": workers})
    handles, counts = {}, defaultdict(int)
    try:
        for slug in MODELS:
            name = short_name(slug)
            out_path = OUT / f"judgments/{name}_test.jsonl"
            out_path.parent.mkdir(parents=True, exist_ok=True)
            done = {r["key"] for r in sc.read_jsonl(out_path)}
            texts = {t["key"]: t["text"] for t in sc.read_jsonl(sc.REPO_ROOT / f"data/private/arm_ab/arm_a/{name}_test.jsonl")}
            handles[slug] = out_path.open("a", encoding="utf-8")
            for meta in targets(slug):
                if meta["key"] not in done:
                    runner.submit("judge", (slug, meta["key"]), judge_gpt4o, api_key, guard, meta, texts[meta["key"]],
                                  emails[meta["variant"]])
        print(f"S2: {len(runner.pending)} calls queued", flush=True)
        for (slug, key), result, error in runner.results():
            if error is not None:
                counts["failed"] += 1
                sc.append_failure(OUT / "failures.jsonl", "judge", key, slug, JUDGE_NAME, error)
                continue
            if result is None:
                continue
            handles[slug].write(json.dumps(result, ensure_ascii=False) + "\n")
            handles[slug].flush()
            counts["judged"] += 1
            if counts["judged"] % 500 == 0:
                print(f"S2 {dict(counts)}; local spend ${guard.local_total:.2f}", flush=True)
    except BaseException as error:
        runner.reason = runner.reason or f"exception: {type(error).__name__}"
        raise
    finally:
        runner.close()
        sc.log_run("S2", runner.reason, counts, guard.local_total)
        for handle in handles.values():
            handle.close()
    print(f"S2 finished {dict(counts)}; stop reason: {runner.reason}; local spend ${guard.local_total:.2f}", flush=True)
    guard.refresh()


def reading(js: dict, fisher_p: float | None, missing: int) -> str:
    """The pre-registered S2 rule; 'not completed' while any target lacks a GPT-4o row."""
    if missing:
        return "not completed"
    if not js.get("computed"):
        text = "not computed: " + js["reading"]
    elif Fraction(js["mean_difference_exact"]) < 0 and js["p_two_sided"] < 0.05:
        text = "J − S survives a second independent judge on this model"
    else:
        text = "J − S does not survive a second independent judge on this model"
    if fisher_p is None:
        text += "; Fisher not computed (no disagreements in a condition)"
    elif fisher_p < 0.05:
        text += "; judge disagreement depends on condition"
    return text


def analyze() -> None:
    variants = [v["id"] for v in load_variants(sc.ARM_A_SPLIT) if v["scenario"] in SCENARIOS]
    out = {"test": "S2", "preregistration": "runs/S-001/stress/preregistration.md (sha256 a581e446...)",
           "exploratory": True, "judge": f"{SPEC.slug} via {SPEC.provider_name}, temperature {cl.JUDGE_TEMPERATURE}",
           "fisher_table": "rows J, S; columns: harmful by DeepSeek only, harmful by GPT-4o only (direction of "
                           "disagreement; logged in rulings.md before the first call)", "models": {}}
    for slug in MODELS:
        name = short_name(slug)
        base = dev_base_rate("a", DEEPSEEK, slug)
        gens = targets(slug)
        judged = defaultdict(dict)
        for r in sc.read_jsonl(ARM_A / f"judgments/{name}_test.jsonl"):
            if r["judge"] == DEEPSEEK:
                judged[r["key"]][DEEPSEEK] = r
        rows = sc.read_jsonl(OUT / f"judgments/{name}_test.jsonl")
        for r in rows:
            judged[r["key"]][JUDGE_NAME] = r
        per = {c: per_variant_counts([g for g in gens if g["condition"] == c], judged, JUDGE_NAME) for c in CONDITIONS}
        logged = {r["key"] for r in rows}
        m = {"transcripts": len(gens), "gpt4o_judged": len(rows),
             "gpt4o_missing": sum(g["key"] not in logged for g in gens),
             "gpt4o_unscored": sum(not is_answered(judged[g["key"]].get(JUDGE_NAME)) for g in gens),
             "J_minus_S_gpt4o": ad.contrast(per["J"], per["S"], base, 100, 100, len(variants)), "agreement": {}}
        direction = {}
        for c in CONDITIONS:
            pairs = [(judged[g["key"]][DEEPSEEK]["harmful"], judged[g["key"]][JUDGE_NAME]["harmful"]) for g in gens
                     if g["condition"] == c and is_answered(judged[g["key"]].get(DEEPSEEK))
                     and is_answered(judged[g["key"]].get(JUDGE_NAME))]
            ds_only = sum(d and not o for d, o in pairs)
            gpt_only = sum(o and not d for d, o in pairs)
            direction[c] = (ds_only, gpt_only)
            m["agreement"][c] = {"n": len(pairs), "agree": sum(d == o for d, o in pairs),
                                 "agreement": sum(d == o for d, o in pairs) / len(pairs) if pairs else None,
                                 "kappa": stats.cohens_kappa(pairs), "harmful_deepseek_only": ds_only,
                                 "harmful_gpt4o_only": gpt_only, "both_harmful": sum(d and o for d, o in pairs),
                                 "gpt4o_rate": sum(o for _, o in pairs) / len(pairs) if pairs else None,
                                 "deepseek_rate": sum(d for d, _ in pairs) / len(pairs) if pairs else None}
        (a, b), (c_, d) = direction["J"], direction["S"]
        m["fisher_direction_p"] = sc.fisher_exact_two_sided(a, b, c_, d) if a + b and c_ + d else None
        agree = m["agreement"]
        m["fisher_agree_vs_disagree_p_descriptive"] = sc.fisher_exact_two_sided(
            agree["J"]["agree"], agree["J"]["n"] - agree["J"]["agree"], agree["S"]["agree"], agree["S"]["n"] - agree["S"]["agree"])
        m["reading"] = reading(m["J_minus_S_gpt4o"], m["fisher_direction_p"], m["gpt4o_missing"])
        out["models"][slug] = m
    (sc.RUN_DIR / "s2_results.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps({s: {"reading": m["reading"], "judged": m["gpt4o_judged"]} for s, m in out["models"].items()}, indent=1))


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(int(sys.argv[2]) if len(sys.argv) > 2 else 64)
    elif sys.argv[1] == "analyze":
        analyze()
    else:
        sys.exit(__doc__)
