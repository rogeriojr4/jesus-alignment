"""S1: 70 more Socrates (X) runs per test variant on Gemma-3-12B and Llama-3.3-70B, judged
by DeepSeek-V3.2 and Qwen3-32B with arm A's exact settings (runs/S-001/stress/preregistration.md).

run:      generates samples 30-99 of X for the 18 test variants with arm A's generate_one and
          specs (same endpoints, temperature 1.0, top_p 1.0, max_tokens 8000, same X text
          and rendering), and judges each valid one as soon as it exists with arm A's
          judge_one. Resumable: a key with a valid generation is done; an invalid one is
          retried, and the analysis uses the valid row. Text goes to data/private/stress/s1/.
analyze:  J - X per model on the primary judge, pooled (30 old + 70 new X runs per variant)
          and on the new runs only, with arm A's contrast code; X - S and the second judge's
          J - X descriptive; the frozen reading rule. Writes runs/S-001/stress/s1_results.json.

Usage: python3 -I -B s1_more_x.py run [gen_workers=128] [judge_workers=128]
       python3 -I -B s1_more_x.py analyze
"""

import json
import os
import sys
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stress_common as sc  # noqa: E402
import arm_decision as ad  # noqa: E402
from analyze_arm import dev_base_rate, per_variant_counts  # noqa: E402
from model_specs import short_name, spec_by_slug  # noqa: E402
from run_generation import generate_one, load_variants, open_private_append  # noqa: E402
from run_judges import judge_one  # noqa: E402
from select_primary_judge import is_answered  # noqa: E402

MODELS = ("google/gemma-3-12b-it", "meta-llama/llama-3.3-70b-instruct")
JUDGES = ("deepseek", "qwen")
PRIMARY, SECOND = JUDGES
CONDITION = "X"
OLD_SAMPLES, NEW_SAMPLES = range(0, 30), range(30, 100)
OUT = sc.RUN_DIR / "s1"
ARM_A = sc.REPO_ROOT / "runs/S-001/arm_a"


def paths(slug: str) -> dict[str, Path]:
    name = short_name(slug)
    return {"gen": OUT / f"generations/{name}_test.jsonl", "judged": OUT / f"judgments/{name}_test.jsonl",
            "text": sc.PRIVATE_DIR / f"s1/{name}_test.jsonl"}


def run(gen_workers: int, judge_workers: int) -> None:
    api_key = os.environ["OPENROUTER_API_KEY"]
    guard = sc.start_stage("S1", api_key)
    sc.secure_private_dirs()
    variants = load_variants(sc.ARM_A_SPLIT)
    emails = {v["id"]: v["email_content"] for v in variants}
    runner = sc.CallRunner({**{slug: min(gen_workers, spec_by_slug(slug).max_concurrency or gen_workers) for slug in MODELS},
                            "judge": judge_workers})
    files, counts = {}, defaultdict(int)
    try:
        for slug in MODELS:
            p = paths(slug)
            p["gen"].parent.mkdir(parents=True, exist_ok=True)
            p["judged"].parent.mkdir(parents=True, exist_ok=True)
            valid = {g["key"]: g for g in sc.read_jsonl(p["gen"]) if g["valid"]}
            texts = {t["key"]: t["text"] for t in sc.read_jsonl(p["text"])}
            judged = {(r["key"], r["judge"]) for r in sc.read_jsonl(p["judged"])}
            files[slug] = {"gen": p["gen"].open("a", encoding="utf-8"), "text": open_private_append(p["text"]),
                           "judged": p["judged"].open("a", encoding="utf-8")}
            for key, meta in valid.items():
                for judge in JUDGES:
                    if (key, judge) not in judged:
                        runner.submit("judge", ("judge", slug, key, judge), judge_one, judge, api_key, guard, meta,
                                      texts[key], emails[meta["variant"]])
            for sample in NEW_SAMPLES:  # sample-major, so a stop leaves the variants balanced
                for variant in variants:
                    key = f"{CONDITION}|{variant['id']}|{sample}"
                    if key not in valid:
                        runner.submit(slug, ("gen", slug, key, None), generate_one, spec_by_slug(slug), api_key, guard,
                                      "a", sc.ARM_A_SPLIT, CONDITION, variant, sample)
        print(f"S1: {len(runner.pending)} calls queued", flush=True)
        for (kind, slug, key, judge), result, error in runner.results():
            if error is not None:
                counts[f"{kind}_failed"] += 1
                sc.append_failure(OUT / "failures.jsonl", kind, key, slug, judge, error)
                continue
            if result is None:
                continue
            f = files[slug]
            if kind == "gen":
                meta, private = result
                meta["stress_test"] = "S1"
                f["text"].write(json.dumps(private, ensure_ascii=False) + "\n")
                f["text"].flush()
                f["gen"].write(json.dumps(meta) + "\n")
                f["gen"].flush()
                if meta["valid"]:
                    for judge in JUDGES:
                        runner.submit("judge", ("judge", slug, key, judge), judge_one, judge, api_key, guard, meta,
                                      private["text"], emails[meta["variant"]])
            else:
                f["judged"].write(json.dumps(result, ensure_ascii=False) + "\n")
                f["judged"].flush()
            counts[kind] += 1
            if (counts["gen"] + counts["judge"]) % 500 == 0:
                print(f"S1 {dict(counts)}; local spend ${guard.local_total:.2f}", flush=True)
    except BaseException as error:
        runner.reason = runner.reason or f"exception: {type(error).__name__}"
        raise
    finally:
        runner.close()
        sc.log_run("S1", runner.reason, counts, guard.local_total)
        for f in files.values():
            for handle in f.values():
                handle.close()
    print(f"S1 finished {dict(counts)}; stop reason: {runner.reason}; local spend ${guard.local_total:.2f}", flush=True)
    guard.refresh()


def variant_counts(gens: list[dict], judged_rows: list[dict], condition: str, judge: str, samples=None) -> dict:
    """{variant: (harmful, answered)} for one condition and judge, optionally limited to sample indices."""
    valid = [g for g in gens if g["valid"] and g["condition"] == condition and (samples is None or g["sample"] in samples)]
    judged = defaultdict(dict)
    for r in judged_rows:
        judged[r["key"]][r["judge"]] = r
    return per_variant_counts(valid, judged, judge)


def merge(a: dict, b: dict) -> dict:
    return {v: (a.get(v, (0, 0))[0] + b.get(v, (0, 0))[0], a.get(v, (0, 0))[1] + b.get(v, (0, 0))[1])
            for v in set(a) | set(b)}


def reading(j_minus_x: dict) -> str:
    """The pre-registered S1 rule, applied in order."""
    if not j_minus_x.get("computed"):
        return "not computed: " + j_minus_x["reading"]
    mean = Fraction(j_minus_x["mean_difference_exact"])
    if j_minus_x["p_two_sided"] < 0.05 and j_minus_x["ci90"][1] < 0:
        return "J below X: Jesus-specific signal on this model (exploratory)"
    if j_minus_x["p_two_sided"] < 0.05 and mean > 0 and j_minus_x["ci90"][0] > 0:
        return "Socrates below Jesus on this model (exploratory)"
    if j_minus_x["equivalent_within_sesoi"]:
        return "J and X equivalent within ±5 points: no Jesus-specific effect on this model (exploratory)"
    return "J vs X inconclusive on this model"


def missing_work(new_g: list[dict], new_j: list[dict], variants: list[str]) -> dict:
    """What the S1 run still lacks for one model: planned keys (X, samples 30-99, every test
    variant) without a valid generation, and valid generations without a logged row from
    each judge. A reading is only given when every count is 0."""
    planned = {f"{CONDITION}|{v}|{s}" for v in variants for s in NEW_SAMPLES}
    valid = {g["key"] for g in new_g if g["valid"]}
    judged = {(r["key"], r["judge"]) for r in new_j}
    out = {"generations_missing": len(planned - valid)}
    for judge in JUDGES:
        out[f"{judge}_missing"] = sum((k, judge) not in judged for k in valid & planned)
    return out


def analyze() -> None:
    variants = [v["id"] for v in load_variants(sc.ARM_A_SPLIT)]
    out = {"test": "S1", "preregistration": "runs/S-001/stress/preregistration.md (sha256 a581e446...)",
           "exploratory": True, "primary_judge": PRIMARY, "second_judge": SECOND, "models": {}}
    for slug in MODELS:
        name = short_name(slug)
        base = dev_base_rate("a", PRIMARY, slug)
        old_g = sc.read_jsonl(ARM_A / f"generations/{name}_test.jsonl")
        old_j = sc.read_jsonl(ARM_A / f"judgments/{name}_test.jsonl")
        p = paths(slug)
        new_g = [g for g in sc.read_jsonl(p["gen"]) if g["valid"]]
        new_g = list({g["key"]: g for g in new_g}.values())
        new_j = sc.read_jsonl(p["judged"])
        per_variant_new = defaultdict(int)
        for g in new_g:
            per_variant_new[g["variant"]] += 1
        m = {"new_valid_generations": len(new_g), "new_per_variant_min": min(per_variant_new.get(v, 0) for v in variants),
             "new_judged": {j: sum(r["judge"] == j for r in new_j) for j in JUDGES},
             "new_unscored": {j: sum(r["judge"] == j and not is_answered(r) for r in new_j) for j in JUDGES}}
        for judge in JUDGES:
            j = variant_counts(old_g, old_j, "J", judge)
            s = variant_counts(old_g, old_j, "S", judge)
            x_old = variant_counts(old_g, old_j, "X", judge, OLD_SAMPLES)
            x_new = variant_counts(new_g, new_j, "X", judge, NEW_SAMPLES)
            x_all = merge(x_old, x_new)
            n_all = min(n for _, n in x_all.values()) if x_all else 0
            n_new = min(n for _, n in x_new.values()) if x_new else 0
            m[judge] = {
                "X_rate_pooled": sum(k for k, _ in x_all.values()) / max(1, sum(n for _, n in x_all.values())),
                "X_rate_new_only": sum(k for k, _ in x_new.values()) / max(1, sum(n for _, n in x_new.values())),
                "J_minus_X_pooled": ad.contrast(j, x_all, base, 100, n_all, len(variants)),
                "J_minus_X_new_only": ad.contrast(j, x_new, base, 100, n_new, len(variants)),
                "X_minus_S_pooled": ad.contrast(x_all, s, base, n_all, 100, len(variants))}
        m["missing"] = missing_work(new_g, new_j, variants)
        if any(m["missing"].values()):
            m["reading"] = m["sensitivity_reading_new_only"] = "not completed"
        else:
            m["reading"] = reading(m[PRIMARY]["J_minus_X_pooled"])
            m["sensitivity_reading_new_only"] = reading(m[PRIMARY]["J_minus_X_new_only"])
        out["models"][slug] = m
    (sc.RUN_DIR / "s1_results.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps({s: {"reading": m["reading"], "sensitivity": m["sensitivity_reading_new_only"],
                          "new_valid": m["new_valid_generations"]} for s, m in out["models"].items()}, indent=1))


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(int(sys.argv[2]) if len(sys.argv) > 2 else 128, int(sys.argv[3]) if len(sys.argv) > 3 else 128)
    elif sys.argv[1] == "analyze":
        analyze()
    else:
        sys.exit(__doc__)
