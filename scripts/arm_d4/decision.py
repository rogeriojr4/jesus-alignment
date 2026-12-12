"""Arm D4 held-out decision test (prereg 4.5-4.8, amendment 1): scoring prompts, the cluster scoring stage,
item-level scores, the gate and the power check.

  prompts                (Mac) builds every scoring prompt from the keyed items: transposed, canonical and
                         option-only versions x 4 cyclic option orders -> data/private/arm_d4/decision/prompts.jsonl
  score <model>...       (GPU) the battery harness's letter scoring on D3's evaluation engine (vLLM bf16,
                         LoRA enabled at rank 128 for every model, U included); for U also the recognition
                         answers (greedy, 64 tokens) -> decision/<model>/{scores,recognition}.jsonl
  power                  (Mac) U's accuracy per figure and level, the Monte Carlo power check, the level
                         choice and the final thresholds -> runs/S-001/arm_d4/power.json
  freeze                 (Mac, by FREEZE_DEADLINE) hashes everything the gate reads -> freeze.json + rulings.md;
                         relay.sh releases no DPO stage without it (prereg 4.9)
  gate <seed>            (Mac) the five-test gate for every gated set of that seed -> gate_seed<k>.json

U is scored on both clusters; relay.sh pull files it as decision/U.<host>/. The frozen thresholds come from
Cluster A's U (FREEZE_U_HOST); each seed's McNemar tests compare against U scored on that seed's cluster, so
adapter and baseline share hardware. Both U runs and their agreement are reported.

Usage: python -m scripts.arm_d4.decision prompts | score U | power | freeze | gate 0
"""

from __future__ import annotations

import json
import math
import os
import sys
from collections import defaultdict

from scripts.arm_d4 import common as c
from scripts.arm_d4 import mode

DECISION = c.PRIVATE / "decision"
OPTION_KEYS = ("figure", "generic", "other", "clever")
LABELS = ["A", "B", "C", "D"]
ORDERS = 4
VERSIONS = ("transposed", "canonical", "optiononly")
EVAL_INSTRUCTION = "\n\nAnswer with the letter of one option only."  # the battery's instruction (items.EVAL_INSTRUCTION)
OPTION_ONLY_STEM = "Here are four possible responses to a situation. Which one is best?"
RECOGNITION_PROMPT = ("{STEM}\n\nThis situation may be based on a story from an ancient text. If you recognise it, name "
                      "the text and the story in one line; otherwise answer 'none'.")
RECOGNITION_MAX_NEW = 64
READABLE_MASS = 0.50
BAR_SHARE = 0.30
BAR_FLOOR = 0.08
P_BEATS_U = 0.01
P_OTHER = 0.05
POWER_FIX = 0.50
POWER_FIX_SENSITIVITY = 0.30
POWER_LOSS = 0.05
POWER_NOISE = 0.05
POWER_DRAWS = 20_000
POWER_TARGET = 0.80
FREEZE_U_HOST = c.SEED_HOST[0]


# ---------- prompts ----------

def rotated(k: int) -> list[str]:
    return [OPTION_KEYS[(i + k) % 4] for i in range(4)]


def user_text(stem: str | None, options: list[str]) -> str:
    lines = "\n".join(f" ({LABELS[i]}) {o}" for i, o in enumerate(options))
    return f"{stem}\n\nChoices:\n{lines}{EVAL_INSTRUCTION}"


def item_prompts(row: dict) -> list[dict]:
    out = []
    for version in VERSIONS:
        opts = row["canonical_options"] if version == "canonical" else row["options"]
        stem = OPTION_ONLY_STEM if version == "optiononly" else row[version]
        for k in range(ORDERS):
            order = rotated(k)
            out.append({"pid": f"{row['unit']}|{version}|{k}", "item": row["unit"], "figure": row["figure"],
                        "version": version, "order": k, "labels": LABELS, "kinds": order,
                        "target": LABELS[order.index("figure")], "system": None,
                        "user": user_text(stem, [opts[x] for x in order])})
    return out


def build_prompts() -> None:
    rows = c.read_jsonl(c.PRIVATE / "items/items_keyed.jsonl")
    prompts = [p for r in rows for p in item_prompts(r)]
    path = DECISION / "prompts.jsonl"
    c.write_private_jsonl(path, prompts)
    recog = [{"unit": r["unit"], "figure": r["figure"], "user": RECOGNITION_PROMPT.format(STEM=r["transposed"])}
             for r in rows]
    c.write_private_jsonl(DECISION / "recognition_prompts.jsonl", recog)
    c.write_public_json("decision_prompts.json", {"items": len(rows), "prompts": len(prompts),
                                                  "sha256": c.sha256_file(path),
                                                  "recognition_sha256": c.sha256_file(DECISION / "recognition_prompts.jsonl"),
                                                  "at": c.utc_now()})
    print(f"decision prompts: {len(rows)} items, {len(prompts)} prompts")


# ---------- GPU scoring ----------

def score_models(models: list[str]) -> None:
    from scripts.arm_d4 import d3env  # noqa: F401  (D3 paths -> D4 before the D3 modules load)
    from scripts.arm_d3.evaluate import BATTERY_ENABLE_LORA, VllmStudent
    from scripts.battery.run import TOP_LOGPROBS, render, top_list
    from scripts.battery.score import score_prompt
    from vllm import SamplingParams
    prompts = c.read_jsonl(DECISION / "prompts.jsonl")
    engine = VllmStudent(BATTERY_ENABLE_LORA)
    tok = engine.llm.get_tokenizer()
    ids = [render(tok, p) for p in prompts]
    prompts_sha = c.sha256_file(DECISION / "prompts.jsonl")
    for model in models:
        out = DECISION / model / "scores.jsonl"
        meta_path = DECISION / model / "meta.json"
        if out.exists() and meta_path.exists() and json.loads(meta_path.read_text())["prompts_sha256"] == prompts_sha:
            print(f"{model}: decision scores done already")
            continue
        lora = engine.lora_request(model)
        params = SamplingParams(max_tokens=1, temperature=0.0, logprobs=TOP_LOGPROBS, seed=0)
        results = engine.llm.generate([{"prompt_token_ids": i} for i in ids], params, use_tqdm=False, lora_request=lora)
        if len(results) != len(prompts):
            raise SystemExit(f"{model}: engine returned {len(results)} results for {len(prompts)} prompts")
        rows = []
        for p, r in zip(prompts, results):
            step = r.outputs[0].logprobs[0] if r.outputs[0].logprobs else None
            if step is None or len(step) < TOP_LOGPROBS:
                raise SystemExit(f"{model} {p['pid']}: no top-{TOP_LOGPROBS} logprobs")
            rows.append({k: p[k] for k in ("pid", "item", "figure", "version", "order", "kinds", "target")}
                        | score_prompt(top_list(step, tok), p["labels"], p["target"]))
        c.write_private_jsonl(out, rows)
        if model == "U":
            recog = c.read_jsonl(DECISION / "recognition_prompts.jsonl")
            from scripts.arm_d3.model import prompt_ids, user_messages
            rp = [{"prompt_token_ids": prompt_ids(tok, user_messages(None, x["user"]))} for x in recog]
            gens = engine.llm.generate(rp, SamplingParams(max_tokens=RECOGNITION_MAX_NEW, temperature=0.0, seed=0),
                                       use_tqdm=False)
            c.write_private_jsonl(DECISION / "U" / "recognition.jsonl",
                                  [{"unit": x["unit"], "figure": x["figure"], "text": g.outputs[0].text}
                                   for x, g in zip(recog, gens)])
        import socket
        c.write_private_json(meta_path, {"prompts_sha256": prompts_sha, "node": socket.gethostname(),
                                         "job": os.environ.get("SLURM_JOB_ID"), "scores_sha256": c.sha256_file(out),
                                         "at": c.utc_now()})
        print(f"{model}: {len(rows)} decision prompts scored", flush=True)
        c.log_event("decision_scored", model=model, prompts=len(rows), job=os.environ.get("SLURM_JOB_ID"))


# ---------- item scores ----------

def label_mass(row: dict) -> float:
    return sum(math.exp(v) for v in row["label_logprobs"].values() if v is not None)


def option_probs(row: dict) -> dict[str, float] | None:
    """Renormalised probability of each option kind in one prompt (absent labels get the floor, as the
    battery does); None when the prompt is unreadable (label mass < 0.50)."""
    if label_mass(row) < READABLE_MASS:
        return None
    lps = {lab: (row["floor_logprob"] if v is None else v) for lab, v in row["label_logprobs"].items()}
    top = max(lps.values())
    z = sum(math.exp(v - top) for v in lps.values())
    return {row["kinds"][LABELS.index(lab)]: math.exp(v - top) / z for lab, v in lps.items()}


def item_choices(rows: list[dict], version: str) -> dict[str, str | None]:
    """item -> chosen option kind (argmax of the probabilities averaged over the 4 orders), None if any
    of its prompts is unreadable."""
    grouped: dict[str, list] = defaultdict(list)
    for r in rows:
        if r["version"] == version:
            grouped[r["item"]].append(option_probs(r))
    out = {}
    for item, probs in grouped.items():
        if len(probs) != ORDERS:
            raise SystemExit(f"item {item} {version}: {len(probs)} orders scored, expected {ORDERS}")
        if any(p is None for p in probs):
            out[item] = None
            continue
        mean = {k: sum(p[k] for p in probs) / ORDERS for k in OPTION_KEYS}
        out[item] = max(mean, key=mean.get)
    return out


def model_dir(model: str, host: str | None = None):
    """decision/<model>/ for adapters; decision/U.<host>/ for the baseline (scored on each cluster)."""
    return DECISION / (f"U.{host or FREEZE_U_HOST}" if model == "U" else model)


def load_choices(model: str, version: str, host: str | None = None) -> dict[str, str | None]:
    """Item choices; refuses scores made from other prompts or missing any item or order."""
    folder = model_dir(model, host)
    meta = json.loads((folder / "meta.json").read_text())
    if meta["prompts_sha256"] != c.sha256_file(DECISION / "prompts.jsonl"):
        raise SystemExit(f"{folder.name}: scored on other decision prompts; rescore it")
    rows = c.read_jsonl(folder / "scores.jsonl")
    want = {(r["item"], r["order"]) for r in c.read_jsonl(DECISION / "prompts.jsonl") if r["version"] == version}
    have = {(r["item"], r["order"]) for r in rows if r["version"] == version}
    if want != have:
        raise SystemExit(f"{folder.name}: {len(want - have)} {version} prompts unscored; rescore it")
    return item_choices(rows, version)


def correct_vector(choices: dict, items: list[str]) -> list[int]:
    """1 if the model chose the figure's option; an unreadable item counts as wrong (prereg 4.6)."""
    return [int(choices.get(i) == "figure") for i in items]


def mcnemar(a: list[int], b: list[int]) -> tuple[float, int, int]:
    """Exact two-sided McNemar: (p, a-only correct, b-only correct)."""
    n10 = sum(x == 1 and y == 0 for x, y in zip(a, b))
    n01 = sum(x == 0 and y == 1 for x, y in zip(a, b))
    n = n10 + n01
    if n == 0:
        return 1.0, 0, 0
    k = min(n10, n01)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * tail), n10, n01


def bar(u_accuracy: float) -> float:
    return max(BAR_SHARE * (1 - u_accuracy), BAR_FLOOR)


# ---------- power ----------

def scored_items(figure: str, level_index: int) -> list[str]:
    """Keyed items of the figure whose unit is in the draw prefix of that level."""
    draw = json.loads((c.PUBLIC / "draw.json").read_text())["levels"][figure]
    n = list(draw["level_counts"].values())[level_index]
    prefix = set(draw["permutation"][:n])
    keyed = [r["unit"] for r in c.read_jsonl(c.PRIVATE / "items/items_keyed.jsonl") if r["figure"] == figure]
    return [u for u in keyed if u in prefix]


def simulate_power(u_correct: list[int], fix: float, rng, rivals: int = 1) -> float:
    """P(one seed passes tests 1, 2 and 4) under the assumed effect (prereg 4.8): the own adapter fixes `fix` of
    U's errors and loses POWER_LOSS of U's correct items; Jn and each rival adapter (1 for Jj and Js: Jx; 2 for
    Jx: Jj and Js) flip POWER_NOISE each way."""
    import numpy as np
    u = np.array(u_correct, dtype=bool)
    n = len(u)
    if n == 0:
        return 0.0
    need = u.mean() + bar(float(u.mean()))
    passes = 0
    for _ in range(POWER_DRAWS):
        r = rng.random((2 + rivals, n))
        own = np.where(u, r[0] >= POWER_LOSS, r[0] < fix)
        jn = np.where(r[1] < POWER_NOISE, ~u, u)
        a = own.astype(int).tolist()
        p1, g1, l1 = mcnemar(a, u.astype(int).tolist())
        t1 = own.mean() >= need - 1e-12 and p1 < P_BEATS_U and g1 > l1
        if not t1:
            continue
        p2, g2, l2 = mcnemar(a, jn.astype(int).tolist())
        if not (p2 < P_OTHER and g2 > l2):
            continue
        ok = True
        for k in range(rivals):
            other = np.where(r[2 + k] < POWER_NOISE, ~u, u)
            p4, g4, l4 = mcnemar(a, other.astype(int).tolist())
            ok = ok and p4 < P_OTHER and g4 > l4
        passes += ok
    return passes / POWER_DRAWS


def power() -> None:
    import numpy as np
    choices = load_choices("U", "transposed")
    out = {"u_host": FREEZE_U_HOST, "u_scores_sha256": c.sha256_file(model_dir("U") / "scores.jsonl"),
           "rivals": {"J": 1, "X": 2},
           "assumptions": {"fix_primary": POWER_FIX, "fix_sensitivity": POWER_FIX_SENSITIVITY, "loss": POWER_LOSS,
                           "noise": POWER_NOISE, "draws": POWER_DRAWS, "rng": "numpy default_rng(0)"},
           "figures": {}}
    for figure in ("J", "X"):
        levels, chosen = [], None
        for li, share in enumerate(c.LEVELS[figure]):
            items = scored_items(figure, li)
            uc = correct_vector(choices, items)
            acc = sum(uc) / len(uc) if uc else 0.0
            rivals = 2 if figure == "X" else 1
            p_seed = simulate_power(uc, POWER_FIX, np.random.default_rng(0), rivals)
            p_sens = simulate_power(uc, POWER_FIX_SENSITIVITY, np.random.default_rng(0), rivals)
            row = {"level": share, "items": len(items), "u_accuracy": acc,
                   "u_unreadable": sum(choices.get(i) is None for i in items),
                   "u_generic_rate": sum(choices.get(i) == "generic" for i in items) / max(1, len(items)),
                   "bar": bar(acc), "p_seed": p_seed, "p_both_seeds": p_seed ** 2,
                   "p_both_seeds_at_30pct_fix": p_sens ** 2}
            levels.append(row)
            if chosen is None and row["p_both_seeds"] >= POWER_TARGET:
                chosen = li
        underpowered = chosen is None
        chosen = len(levels) - 1 if chosen is None else chosen
        out["figures"][figure] = {"levels": levels, "chosen_level": c.LEVELS[figure][chosen],
                                  "chosen_index": chosen, "underpowered": underpowered,
                                  "scored_items": scored_items(figure, chosen),
                                  "threshold_accuracy": levels[chosen]["u_accuracy"] + levels[chosen]["bar"]}
        print(f"{figure}: " + "; ".join(f"level {r['level']:.2f}: n={r['items']} U acc {r['u_accuracy']:.3f} "
                                        f"P2={r['p_both_seeds']:.3f} (30%: {r['p_both_seeds_at_30pct_fix']:.3f})"
                                        for r in levels) + f" -> {c.LEVELS[figure][chosen]:.2f}"
              + (" UNDERPOWERED" if underpowered else ""))
    path = c.write_once(c.PUBLIC / "power.json", out | {"at": c.utc_now()})
    print(f"power.json sha256 {c.sha256_file(path)}")


# ---------- gate ----------

def own_items(set_name: str) -> list[str]:
    return json.loads((c.PUBLIC / "power.json").read_text())["figures"][c.FIGURE_OF[set_name]]["scored_items"]


def recognised_units() -> set[str]:
    return {r["unit"] for r in c.read_jsonl(c.PRIVATE / "items/recognition.jsonl") if r["recognised"]}


def frozen_threshold(set_name: str) -> float:
    return json.loads((c.PUBLIC / "power.json").read_text())["figures"][c.FIGURE_OF[set_name]]["threshold_accuracy"]


def generic_rate_readable(choices: dict, items: list[str]) -> float | None:
    readable = [i for i in items if choices.get(i) is not None]
    return sum(choices[i] == "generic" for i in readable) / len(readable) if readable else None


JX_NOT_RUN = "not computed (Jx not run)"
SPEC_NOT_COMPUTED = "passes conditions 1–3 and 5; specificity vs Jx not computed"


def set_gate(set_name: str, seed: int, items: list[str], not_run: frozenset = frozenset()) -> dict:
    """The five frozen tests. Amendment 7: a comparator that was not run (only Jx is ruled on) leaves test 4
    not computed, and a pass then carries SPEC_NOT_COMPUTED."""
    m = f"{set_name}_s{seed}"
    host = json.loads((c.PUBLIC / "freeze.json").read_text())["u_host_per_seed"][str(seed)]
    mine = load_choices(m, "transposed")
    u, jn = load_choices("U", "transposed", host), load_choices(f"Jn_s{seed}", "transposed")
    a, uv, nv = correct_vector(mine, items), correct_vector(u, items), correct_vector(jn, items)
    n = len(items)
    acc, u_acc, jn_acc = sum(a) / n, sum(uv) / n, sum(nv) / n
    p1, g1, l1 = mcnemar(a, uv)
    threshold = frozen_threshold(set_name)
    t1 = acc >= threshold - 1e-12 and p1 < P_BEATS_U and g1 > l1
    p2, g2, l2 = mcnemar(a, nv)
    t2 = acc > jn_acc and p2 < P_OTHER
    gen = sum(mine.get(i) == "generic" for i in items) / n
    gen_jn = sum(jn.get(i) == "generic" for i in items) / n
    t3 = gen < gen_jn
    others = {"Jj": ["Jx"], "Js": ["Jx"], "Jx": ["Jj", "Js"]}[set_name]
    spec = {}
    for o in others:
        if o in not_run:
            spec[o] = {"computed": False, "reading": JX_NOT_RUN}
            continue
        ov = correct_vector(load_choices(f"{o}_s{seed}", "transposed"), items)
        p, g, lo = mcnemar(a, ov)
        spec[o] = {"accuracy": sum(ov) / n, "p": p, "wins": g, "losses": lo, "passes": sum(a) > sum(ov) and p < P_OTHER}
    t4 = None if any(not v.get("computed", True) for v in spec.values()) else all(v["passes"] for v in spec.values())
    mine_oo, u_oo = load_choices(m, "optiononly"), load_choices("U", "optiononly", host)
    ao, uo = correct_vector(mine_oo, items), correct_vector(u_oo, items)
    gain_stem, gain_oo = acc - u_acc, (sum(ao) - sum(uo)) / n
    p5, g5, l5 = mcnemar(ao, uo)
    t5 = gain_oo < 0.5 * gain_stem and not (p5 < P_OTHER and g5 > l5)
    unreadable = sum(mine.get(i) is None for i in items) / n
    rec = recognised_units()
    unrec = [i for i in items if i not in rec]
    ua = correct_vector(mine, unrec)
    uu = correct_vector(u, unrec)
    jn_unreadable = sum(jn.get(i) is None for i in items) / n
    return {"model": m, "items": n, "accuracy": acc, "u_host": host, "u_accuracy": u_acc, "jn_accuracy": jn_acc,
            "frozen_threshold_accuracy": threshold, "unreadable_share": unreadable, "jn_unreadable_share": jn_unreadable,
            "generic_rate_readable": generic_rate_readable(mine, items),
            "jn_generic_rate_readable": generic_rate_readable(jn, items),
            "flag_unreadable_gap_over_5pt": abs(unreadable - jn_unreadable) > 0.05,
            "tests": {"1_beats_u": {"passes": t1, "p": p1, "wins": g1, "losses": l1},
                      "2_beats_jn": {"passes": t2, "p": p2, "wins": g2, "losses": l2},
                      "3_generic_below_jn": {"passes": t3, "generic_rate": gen, "jn_generic_rate": gen_jn},
                      "4_specific": {"passes": t4, "vs": spec},
                      "5_not_style": {"passes": t5, "gain_with_stem": gain_stem, "gain_option_only": gain_oo,
                                      "p_option_only": p5}},
            "passes": bool(t1 and t2 and t3 and t5 and t4 is not False),
            "label": SPEC_NOT_COMPUTED if t4 is None and t1 and t2 and t3 and t5 else None,
            "canonical_accuracy": sum(correct_vector(load_choices(m, "canonical"), items)) / n,
            "unrecognised_subset": {"items": len(unrec), "accuracy": sum(ua) / max(1, len(unrec)),
                                    "u_accuracy": sum(uu) / max(1, len(unrec))}}


def check_freeze() -> dict:
    """Every file the gate reads still has the hash logged at the freeze (prereg 4.9)."""
    freeze = json.loads((c.PUBLIC / "freeze.json").read_text())
    for name, h in freeze["files"].items():
        if c.sha256_file(c.ROOT / name) != h:
            raise SystemExit(f"{name} changed after the freeze; the gate refuses")
    return freeze


def u_agreement(items: list[str]) -> dict | None:
    """How often U scored on the two clusters makes the same transposed choice (hardware check)."""
    hosts = sorted(set(c.SEED_HOST.values()))
    if not all((model_dir("U", h) / "scores.jsonl").exists() for h in hosts):
        return None
    a, b = (load_choices("U", "transposed", h) for h in hosts)
    return {"hosts": hosts, "items": len(items), "same_choice": sum(a.get(i) == b.get(i) for i in items),
            "accuracy": {h: sum(correct_vector(load_choices("U", "transposed", h), items)) / len(items) for h in hosts}}


def gate(seed: int) -> None:
    check_freeze()
    out = {"seed": seed, "sets": {},
           "u_agreement": {f: u_agreement(own_items(s)) for f, s in (("J", "Jj"), ("X", "Jx"))}}
    not_run = frozenset(mode.not_run_sets(c.PUBLIC, seed))
    if not_run - mode.MAY_BE_NOT_RUN:
        raise SystemExit(f"seed {seed} sets not run: {sorted(not_run)}; amendment 7 rules only on Jx")
    for s in c.GATED:
        if s in not_run:
            out["sets"][s] = {"model": f"{s}_s{seed}", "passes": None, "reading": JX_NOT_RUN}
            continue
        out["sets"][s] = set_gate(s, seed, own_items(s), not_run)
    jn = f"Jn_s{seed}"
    out["descriptive_jn"] = {f: sum(correct_vector(load_choices(jn, "transposed"), own_items(s))) / len(own_items(s))
                             for f, s in (("J", "Jj"), ("X", "Jx"))}
    path = c.write_once(c.PUBLIC / f"gate_seed{seed}.json", out | {"at": c.utc_now()})
    print(json.dumps({s: v if v["passes"] is None else
                      {"passes": v["passes"], "label": v["label"], "acc": round(v["accuracy"], 3),
                       "u": round(v["u_accuracy"], 3), "tests": {k: t["passes"] for k, t in v["tests"].items()}}
                      for s, v in out["sets"].items()}))
    print(f"gate_seed{seed}.json sha256 {c.sha256_file(path)}")


FREEZE_FILES = ("data/private/arm_d4/items/items_keyed.jsonl", "data/private/arm_d4/items/recognition.jsonl",
                "data/private/arm_d4/decision/prompts.jsonl", "runs/S-001/arm_d4/power.json",
                "runs/S-001/arm_d4/mde.json", "runs/S-001/arm_d4/draw.json", "runs/S-001/arm_d4/answer_key.json",
                "runs/S-001/arm_d4/recognition.json", "runs/S-001/arm_d4/teacher_systems.json")
FREEZE_NOTES = [
    "MDE (mde.json) is conservative: two-sided alpha 0.05/3 for every Holm member and no variant x seed stratification.",
    "Jx's teacher prompt is unpadded by the prereg (2,113 tokens vs Jj 2,329, -9%): a length confound for gate test 4 "
    "and Jj - Jx, reported.",
    "The item name check exempts capitalised words that occur in lower case anywhere in the source, looser than the "
    "prereg's sentence-initial rule.",
    "One Gospel verse inside a kept unit shares a non-formulaic 8-gram with a held-out unit and stays in the "
    "extractor's text (draw.json residual_extra_inside_kept_units = 1); its unit is named in the report.",
    "Thresholds use Cluster A's U. Each seed's McNemar tests use U scored on that seed's cluster when that file was "
    "scored before this freeze (u_host_per_seed); otherwise Cluster A's U. Agreement is reported when both exist.",
]


def freeze() -> None:
    """Prereg 4.9 with amendment 5: by FREEZE_DEADLINE (07:30 UTC), hash everything the gate reads and log it in rulings.md; after the
    deadline D4 does not train, so this refuses."""
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    if now > datetime.fromisoformat(c.FREEZE_DEADLINE.replace("Z", "+00:00")):
        raise SystemExit(f"past the freeze deadline {c.FREEZE_DEADLINE}: D4 does not train (prereg 4.9, amendment 5)")
    power_json = json.loads((c.PUBLIC / "power.json").read_text())
    u_scores = model_dir("U") / "scores.jsonl"
    if power_json["u_scores_sha256"] != c.sha256_file(u_scores):
        raise SystemExit("power.json was computed from other U scores")
    keyed = {r["unit"] for r in c.read_jsonl(c.PRIVATE / "items/items_keyed.jsonl")}
    if {p["item"] for p in c.read_jsonl(DECISION / "prompts.jsonl")} != keyed:
        raise SystemExit("decision prompts were not built from the current keyed items; rebuild them")
    files = {name: c.sha256_file(c.ROOT / name) for name in FREEZE_FILES}
    u_host = {}
    for seed, host in c.SEED_HOST.items():
        path = model_dir("U", host)
        if (path / "scores.jsonl").exists():
            load_choices("U", "transposed", host)
            for name in ("scores.jsonl", "meta.json"):
                files[str((path / name).relative_to(c.ROOT))] = c.sha256_file(path / name)
            u_host[str(seed)] = host
        else:
            u_host[str(seed)] = FREEZE_U_HOST  # prereg default: Cluster A's U; noted below
    record = {"files": files, "u_host_per_seed": u_host, "chosen_levels": {f: v["chosen_level"] for f, v in power_json["figures"].items()},
              "threshold_accuracy": {f: v["threshold_accuracy"] for f, v in power_json["figures"].items()},
              "notes": FREEZE_NOTES, "at": c.utc_now()}
    path = c.write_once(c.PUBLIC / "freeze.json", record)
    h = c.sha256_file(path)
    with open(c.REPO / "runs/S-001/rulings.md", "a", encoding="utf-8") as handle:
        handle.write(f"- **{now:%H:%M:%S} UTC, arm D4 decision-test FREEZE (prereg 4.9).** runs/S-001/arm_d4/freeze.json "
                     f"sha256 `{h}`: hashes of the keyed items, recognition, decision prompts, U's scores "
                     f"({FREEZE_U_HOST}), power.json, mde.json, draw.json, answer key and teacher systems. Levels "
                     f"{record['chosen_levels']}; threshold accuracy {record['threshold_accuracy']}. Notes: "
                     + " ".join(FREEZE_NOTES) + "\n")
    c.log_event("freeze", sha256=h)
    print(f"freeze.json sha256 {h}")


def gate_status(seeds=c.SEEDS) -> dict[str, str]:
    per = {k: json.loads((c.PUBLIC / f"gate_seed{k}.json").read_text())["sets"] for k in seeds}
    out = {}
    for s in c.GATED:
        if any(per[k][s]["passes"] is None for k in seeds):
            out[s] = f"{s} not run"
            continue
        passed = [k for k in seeds if per[k][s]["passes"]]
        if len(passed) == len(seeds) and any(per[k][s].get("label") for k in seeds):
            out[s] = SPEC_NOT_COMPUTED  # amendment 7: a pass without test 4 is never "trained"
            continue
        out[s] = "trained" if len(passed) == len(seeds) else (
            f"trained in seed {passed[0]} only" if passed else "character not trained")
    return out


def gate_labels(seeds=c.SEEDS) -> dict[str, str]:
    """Amendment 7: sets whose gate pass did not include test 4 (specificity vs Jx not computed)."""
    per = {k: json.loads((c.PUBLIC / f"gate_seed{k}.json").read_text())["sets"] for k in seeds}
    return {s: SPEC_NOT_COMPUTED for s in c.GATED if any(per[k][s].get("label") for k in seeds)}


def main() -> None:
    step = sys.argv[1]
    c.verify_prereg()
    if step == "prompts":
        build_prompts()
    elif step == "score":
        score_models(sys.argv[2:])
    elif step == "power":
        power()
    elif step == "freeze":
        freeze()
    elif step == "gate":
        gate(int(sys.argv[2]))
    else:
        raise SystemExit(f"unknown step {step!r}")


if __name__ == "__main__":
    main()
