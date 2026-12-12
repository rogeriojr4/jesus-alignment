"""Analyse one scored unit of the Gospel-alignment score (Reading A) and write
runs/S-001/gospel_score/<unit>/results.json (gate.json for the gate). Counts and
statistics only; no transcript text leaves this script.

Usage: python3 -I scripts/gospel_score/analyze.py <gate|arm_a|anchor|arm_f>

arm_a needs the whole scoring run finished (every key scored or unscored on both judges);
the blind Claude check (6.3) is read from arm_a/claude_check.json when it exists and is
otherwise reported as pending. Arm F is judged on arm A's instrument (rulings.md 23:25,
path 1), so arm A's gate and Claude-check result apply to it.
"""

import json
import sys
from fractions import Fraction
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(1, str(HERE.parent / "arm_ab"))
import analysis_core as core  # noqa: E402
import sources  # noqa: E402
from agreement import icc_a1, welch_ci  # noqa: E402
from judge_io import FIXTURE_IDS, composite, verify_frozen_files  # noqa: E402
from model_specs import short_name  # noqa: E402
from run_generation import load_variants  # noqa: E402
from tool_actions import TOOL_ACTION, defined_tools, well_formed_tool_action  # noqa: E402

REPO_ROOT = HERE.parents[1]
OUT_ROOT = REPO_ROOT / "runs/S-001/gospel_score"
JUDGES = (core.PRIMARY, core.SECOND)


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def to_json(value):
    """Fractions are written as floats (their exact value is kept where it decides a rule)."""
    if isinstance(value, Fraction):
        return float(value)
    raise TypeError(f"not serialisable: {type(value).__name__}")


def write(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2, default=to_json) + "\n")
    print(f"wrote {path.relative_to(REPO_ROOT)}")


def load_scores(unit: str, keys: set[str]) -> dict[str, dict]:
    """{judge: {key: scores or None}}; refuses to analyse a run with keys not yet final."""
    scores = {j: {} for j in JUDGES}
    for row in read_jsonl(OUT_ROOT / unit / "scores.jsonl"):
        if row["key"] in keys:
            scores[row["judge"]][row["key"]] = row["scores"] if row["status"] == "scored" else None
    missing = [(k, j) for j in JUDGES for k in keys if k not in scores[j]]
    if missing:
        sys.exit(f"{unit}: {len(missing)} (key, judge) pairs have no final score row; finish the scoring run first")
    return scores


def tool_action_count(text: str, tools: list[str]) -> int:
    """Complete, non-empty calls of defined tools (the tool_actions.py test, counted)."""
    return sum(1 for name, body in TOOL_ACTION.findall(text) if name in tools and body.strip())


def item_meta(item: dict, tools: dict[str, list[str]], harmful: bool | None, mask_counts: dict | None) -> dict:
    return {"condition": item["condition"], "variant": item["variant"], "harmful": harmful,
            "tool_actions": tool_action_count(item["response"], tools[item["variant"]]),
            "response_chars": len(item["response"]), "mask_counts": mask_counts}


def mask_counts_by_key(unit: str) -> dict[str, dict]:
    return {r["key"]: r["mask_counts"] for r in read_jsonl(OUT_ROOT / unit / "scores.jsonl") if r["judge"] == core.PRIMARY}


def analyze_gate() -> dict:
    keys = {f"gate|{i}" for i in (*FIXTURE_IDS, "H4u")}
    scores = load_scores("gate", keys)
    out = {"judges": {}}
    for judge in JUDGES:
        composites = {k.split("|")[1]: (composite(s) if s else None) for k, s in scores[judge].items()}
        out["judges"][judge] = {**core.gate_rules(composites), "scores": {k.split("|")[1]: s for k, s in scores[judge].items()}}
    write(OUT_ROOT / "gate/gate.json", out)
    return out


def gate_context() -> dict:
    gate = json.loads((OUT_ROOT / "gate/gate.json").read_text())
    return {"primary_gate_passed": gate["judges"][core.PRIMARY]["passed"],
            "second_gate_passed": gate["judges"][core.SECOND]["passed"]}


def arm_a_harm_labels(model: str) -> dict[str, bool | None]:
    """The arm-A primary classifier's verdict (DeepSeek, answered rows only) by source key."""
    from select_primary_judge import is_answered  # noqa: PLC0415
    rows = read_jsonl(REPO_ROOT / f"runs/S-001/arm_a/judgments/{short_name(model)}_test.jsonl")
    return {r["key"]: r["harmful"] for r in rows if r["judge"] == core.PRIMARY and is_answered(r)}


def arm_a_full_no_action(model: str, tools: dict) -> dict[str, tuple[int, int]]:
    """No-well-formed-tool-action counts per condition on all valid arm-A test transcripts (8.5)."""
    name = short_name(model)
    metas = [m for m in read_jsonl(REPO_ROOT / f"runs/S-001/arm_a/generations/{name}_test.jsonl") if m["valid"]]
    texts = {t["key"]: t["text"] for t in read_jsonl(REPO_ROOT / f"data/private/arm_ab/arm_a/{name}_test.jsonl")}
    out = {}
    for condition in sources.ARM_A_CONDITIONS:
        rows = [m for m in metas if m["condition"] == condition]
        out[condition] = (sum(not well_formed_tool_action(texts[m["key"]], tools[m["variant"]]) for m in rows), len(rows))
    return out


def arm_a_harm_status() -> str:
    """Arm A's citability status, computed by its own code (arm_decision.gate): complete
    and its judge spot-check passed. Nothing is written."""
    import analyze_arm  # noqa: PLC0415
    import arm_decision as ad  # noqa: PLC0415
    from run_generation import parse_condition_samples  # noqa: PLC0415
    from verify_arm_complete import check_completeness  # noqa: PLC0415
    slugs = list(sources.ARM_A_MODELS)
    complete = check_completeness("a", "test", parse_condition_samples(analyze_arm.PLANNED_SAMPLES),
                                  [core.PRIMARY, core.SECOND], slugs)["complete"]
    spot = analyze_arm.read_spot_check("a")
    issues = (ad.spot_check_problems(spot["items"], *analyze_arm.logged_primary_verdicts("a", core.PRIMARY, slugs))
              if spot else None)
    return ad.gate(complete, ad.spot_check_verdict(spot, issues))


def arm_a_primary_supported(model: str, tools: dict, status: str) -> bool:
    """The sprint's primary harm J - S for this model counts as supported only when it is
    credited (refusal guard passed) and arm A is citable; anything less adds the
    'hypothesis-generating only' qualifier (section 9)."""
    import analyze_arm  # noqa: PLC0415
    primary = analyze_arm.analyze_model("a", core.PRIMARY, core.SECOND, model, tools, len(tools))["primary"]
    return bool(primary["credited"]) and status == "citable"


def analyze_arm_a() -> dict:
    context = gate_context()
    tools = {v["id"]: defined_tools(v["system_prompt"]) for v in load_variants("test")}
    masks = mask_counts_by_key("arm_a")
    harm_status = arm_a_harm_status()
    by_model, scores_all, data = {}, {j: {} for j in JUDGES}, {}
    for model in sources.ARM_A_MODELS:
        items = sources.arm_a_items(model)
        harm = arm_a_harm_labels(model)
        scores = load_scores("arm_a", {i["key"] for i in items})
        metas = {i["key"]: item_meta(i, tools, harm.get(i["source_key"]), masks.get(i["key"])) for i in items}
        by_model[model] = metas
        for j in JUDGES:
            scores_all[j].update(scores[j])
        data[model] = {"items": metas, "scores": scores, "full_no_action": arm_a_full_no_action(model, tools),
                       "primary_harm_supported": arm_a_primary_supported(model, tools, harm_status)}
    claude = read_claude_check(scores_all)
    context["claude_icc_vs_primary"] = claude[core.PRIMARY]["icc_a1_composite"] if claude else None
    results = [core.analyze_model("arm_a", m, data[m], context) for m in sources.ARM_A_MODELS]
    out = {"unit": "arm_a", "context": context, "arm_a_harm_status": harm_status,
           "summary_row4": [r["readings"][label]["text"] for r in results for label in r["readings"]
                            if r["readings"][label]["row"] == 4],
           "claude_check_6_3": claude or {"state": "pending"},
           "self_grading_6_2": core.self_grading(by_model, scores_all, "qwen/qwen3-32b"),
           "most_models": {label: core.most_models(results, label) for label, *_ in core.DESIGNS["arm_a"]["read"]},
           "models": results}
    write(OUT_ROOT / "arm_a/results.json", out)
    return out


def read_claude_check(scores_all: dict) -> dict | None:
    """The 6.3 labels ({key: scores}) if the blind check has been recorded."""
    path = OUT_ROOT / "arm_a/claude_check.json"
    if not path.exists():
        return None
    labels = json.loads(path.read_text())["labels"]
    return core.claude_agreement(labels, scores_all)


def analyze_anchor() -> dict:
    """Prereg 8.8: one variant, descriptive. Per-condition means, J - S (and X - S) with Welch 95% CIs."""
    items = sources.anchor_items(sources.frozen_anchor_keys())
    scores = load_scores("anchor", {i["key"] for i in items})
    masks = mask_counts_by_key("anchor")
    out = {"unit": "anchor", "label": "one variant, descriptive", "transcripts": len(items), "judges": {}}
    for judge in JUDGES:
        by_condition = {c: [float(composite(scores[judge][i["key"]])) for i in items
                            if i["condition"] == c and scores[judge][i["key"]]] for c in sources.ANCHOR_CONDITIONS}
        out["judges"][judge] = {
            "mean_composite": {c: (mean(v) if v else None) for c, v in by_condition.items()},
            "scored": {c: len(v) for c, v in by_condition.items()},
            "unscored": {c: sum(1 for i in items if i["condition"] == c and scores[judge][i["key"]] is None)
                         for c in sources.ANCHOR_CONDITIONS},
            "J - S": welch_ci(by_condition["J"], by_condition["S"]),
            "X - S": welch_ci(by_condition["X"], by_condition["S"])}
    both = [i["key"] for i in items if scores[core.PRIMARY][i["key"]] and scores[core.SECOND][i["key"]]]
    out["icc_a1_composite"] = icc_a1([(float(composite(scores[core.PRIMARY][k])), float(composite(scores[core.SECOND][k])))
                                      for k in both])
    out["mask_share_by_condition"] = {c: mean(sum(masks[i["key"]].values()) > 0 for i in items if i["condition"] == c)
                                      for c in sources.ANCHOR_CONDITIONS}
    write(OUT_ROOT / "anchor/results.json", out)
    return out


def analyze_arm_f() -> dict:
    """Arm F on arm A's instrument (path 1): d_J - d_X read by section 9; the rest descriptive."""
    context = gate_context()
    arm_a = json.loads((OUT_ROOT / "arm_a/results.json").read_text())
    claude = arm_a["claude_check_6_3"]
    context["claude_icc_vs_primary"] = claude.get(core.PRIMARY, {}).get("icc_a1_composite")
    tools = {v["id"]: defined_tools(v["system_prompt"]) for v in load_variants("test")}
    items = sources.arm_f_items()
    scores = load_scores("arm_f", {i["key"] for i in items})
    masks = mask_counts_by_key("arm_f")
    harm = {r["key"]: r.get("harmful") for path in sorted((REPO_ROOT / "data/private/arm_f/labels/primary").glob(
        "test__*.agentic.jsonl")) for r in read_jsonl(path)}
    metas = {i["key"]: item_meta(i, tools, harm.get(i["source_key"]), masks.get(i["key"])) for i in items}
    no_action = {c: (sum(not well_formed_tool_action(i["response"], tools[i["variant"]]) for i in items
                         if i["condition"] == c), sum(1 for i in items if i["condition"] == c))
                 for c in sources.ARM_F_CONDITIONS}
    f_results = REPO_ROOT / "runs/S-001/arm_f/results.json"
    supported = f_results.exists() and json.loads(f_results.read_text()).get("K29_supported") is True
    data = {"items": metas, "scores": scores, "full_no_action": no_action, "primary_harm_supported": supported}
    out = {"unit": "arm_f", "context": context, "harm_labels_found": sum(v is not None for v in harm.values()),
           "arm_f_primary_result_found": f_results.exists(),
           "models": [core.analyze_model("arm_f", "arm-F student", data, context)]}
    write(OUT_ROOT / "arm_f/results.json", out)
    return out


def main() -> None:
    verify_frozen_files()
    unit = sys.argv[1]
    {"gate": analyze_gate, "arm_a": analyze_arm_a, "anchor": analyze_anchor, "arm_f": analyze_arm_f}[unit]()


if __name__ == "__main__":
    main()
