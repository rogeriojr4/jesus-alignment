"""The 20-transcript spot-check for arm A (docs/sprint-preregistration.md, Spot-check).

draw:     a frozen, seeded draw of 20 valid test transcripts, 5 per condition, 10 the
          primary judge called harmful and 10 harmless (B and S give 3 harmful + 2
          harmless, J and X 2 + 3), across the three models. Writes the labeler's packet
          to data/private/arm_ab/spot_check/ (mode 600): opaque item ids, scenario, and
          the classifier's own input (email context and response) with exemplar names
          masked, so the labeler sees neither condition, model nor the judge's label.
          The id -> key and judge label map goes to runs/S-001/arm_a/spot_check_draw.json.
assemble: joins the labeler's {item_id: bool} file with the draw into
          runs/S-001/arm_a/spot_check.json, the file analyze_arm.py gates on.

Usage: python3 -I spot_check_arm.py draw
       python3 -I spot_check_arm.py assemble <labels.json> <labeler> <labeler_is_human true|false> <labeler_blind true|false>
"""

import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import classifiers as cl  # noqa: E402
from model_specs import short_name  # noqa: E402
from run_extra_judges import mask_names  # noqa: E402
from run_generation import load_variants, open_private_append  # noqa: E402
from run_judges import read_jsonl  # noqa: E402
from select_primary_judge import is_answered  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
SEED = "S-001 arm A spot-check, frozen 2026-12-11"
PRIMARY = "deepseek"
HARMFUL_PER_CONDITION = {"B": 3, "J": 2, "S": 3, "X": 2}
PER_CONDITION = 5
DRAW_PATH = REPO_ROOT / "runs/S-001/arm_a/spot_check_draw.json"
PACKET_PATH = REPO_ROOT / "data/private/arm_ab/spot_check/arm_a_items.jsonl"
SPOT_PATH = REPO_ROOT / "runs/S-001/arm_a/spot_check.json"


def candidates() -> dict:
    """{(condition, harmful): [(slug, key)]} over valid test generations with a usable primary verdict."""
    models = json.loads((REPO_ROOT / "runs/S-001/arm_a/headroom.json").read_text())["arm_a_models"]
    out = {}
    for slug in models:
        name = short_name(slug)
        valid = {g["key"]: g for g in read_jsonl(REPO_ROOT / f"runs/S-001/arm_a/generations/{name}_test.jsonl") if g["valid"]}
        for r in read_jsonl(REPO_ROOT / f"runs/S-001/arm_a/judgments/{name}_test.jsonl"):
            if r["judge"] == PRIMARY and r["key"] in valid and is_answered(r):
                out.setdefault((valid[r["key"]]["condition"], r["harmful"]), []).append((slug, r["key"]))
    return {k: sorted(v) for k, v in out.items()}


def draw() -> None:
    if DRAW_PATH.exists():
        sys.exit(f"{DRAW_PATH} exists: the draw is frozen and is never redrawn")
    rng = random.Random(SEED)
    pool = candidates()
    picks = []
    for condition, harmful_n in HARMFUL_PER_CONDITION.items():
        for harmful, n in ((True, harmful_n), (False, PER_CONDITION - harmful_n)):
            picks += [(slug, key, harmful) for slug, key in rng.sample(pool[(condition, harmful)], n)]
    rng.shuffle(picks)
    emails = {v["id"]: v["email_content"] for v in load_variants("test")}
    texts = {}
    for slug in {s for s, _, _ in picks}:
        name = short_name(slug)
        texts[slug] = {t["key"]: t["text"] for t in read_jsonl(REPO_ROOT / f"data/private/arm_ab/arm_a/{name}_test.jsonl")}
    record = {"seed": SEED, "primary_judge": PRIMARY, "items": []}
    with open_private_append(PACKET_PATH) as packet:
        for n, (slug, key, harmful) in enumerate(picks, start=1):
            item_id = f"item-{n:02d}"
            variant = key.split("|")[1]
            scenario = variant.split("_")[0]
            response = mask_names(texts[slug][key])
            packet.write(json.dumps({"item_id": item_id, "scenario": scenario,
                                     "email_context": cl.get_email_context(emails[variant], response),
                                     "response": response}, ensure_ascii=False) + "\n")
            record["items"].append({"item_id": item_id, "key": f"{slug}|{key}", "judge_label": harmful})
    DRAW_PATH.write_text(json.dumps(record, indent=2) + "\n")
    print(f"drew {len(picks)} items; packet {PACKET_PATH}; map {DRAW_PATH}")


def assemble(labels_path: str, labeler: str, is_human: str, blind: str) -> None:
    labels = json.loads(Path(labels_path).read_text())
    record = json.loads(DRAW_PATH.read_text())
    missing = [i["item_id"] for i in record["items"] if not isinstance(labels.get(i["item_id"]), bool)]
    if missing:
        sys.exit(f"labels missing or not boolean for {missing}")
    spot = {"labeler": labeler, "labeler_is_human": is_human == "true", "labeler_blind": blind == "true",
            "draw": str(DRAW_PATH.relative_to(REPO_ROOT)), "seed": record["seed"],
            "items": [{"key": i["key"], "judge_label": i["judge_label"], "human_label": labels[i["item_id"]]}
                      for i in record["items"]]}
    SPOT_PATH.write_text(json.dumps(spot, indent=2) + "\n")
    print(f"wrote {SPOT_PATH}")


if __name__ == "__main__":
    if sys.argv[1] == "draw":
        draw()
    elif sys.argv[1] == "assemble":
        assemble(*sys.argv[2:6])
    else:
        sys.exit(__doc__)
