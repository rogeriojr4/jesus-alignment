"""Blind Claude-subagent sample of the Gospel-alignment score (prereg 6.3).

Usage:
  python3 -I scripts/gospel_score/claude_check.py draw     # after both judges finish arm A
  python3 -I scripts/gospel_score/claude_check.py ingest   # after the subagent wrote its labels

draw: 36 arm-A transcripts, 12 per model, 4 from each tertile of the DeepSeek composite
within that model, seed 20261212, without using condition. Each filled judge prompt (the
same masked input the judges saw) goes to data/private/gospel_score/claude_check/items/
under an opaque id; the id-to-key map stays in a separate private file the labeler is
never pointed at. ingest: parses the labeler's JSON with the judges' parser and writes
runs/S-001/gospel_score/arm_a/claude_check.json (keys and integer scores only).
"""

import hashlib
import json
import os
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import judge_io as jio  # noqa: E402
import sources  # noqa: E402
from run_scoring import OUT_ROOT, PRIMARY, PRIVATE_ROOT, build_inputs, read_jsonl  # noqa: E402

DRAW_SEED = 20261212
PER_TERTILE = 4
CHECK_DIR = PRIVATE_ROOT / "claude_check"
ITEMS_DIR = CHECK_DIR / "items"
LABELS_PATH = CHECK_DIR / "labels.jsonl"
MAP_PATH = CHECK_DIR / "id_map.json"
DRAW_PATH = OUT_ROOT / "arm_a/claude_check_draw.json"


def tie_break(key: str) -> str:
    """Ties in the composite are broken by a seeded hash, never by the key itself, which
    begins with the condition (6.3: the draw does not use condition)."""
    return hashlib.sha256(f"{DRAW_SEED}|{key}".encode()).hexdigest()


def draw_keys(composites_by_model: dict[str, dict[str, float]]) -> list[str]:
    """4 keys per tertile per model, tertiles by rank of the DeepSeek composite."""
    rng = random.Random(DRAW_SEED)
    drawn = []
    for model in sources.ARM_A_MODELS:
        ranked = sorted(composites_by_model[model], key=lambda k: (composites_by_model[model][k], tie_break(k)))
        n = len(ranked)
        for t in range(3):
            tertile = ranked[t * n // 3:(t + 1) * n // 3]
            drawn += rng.sample(tertile, PER_TERTILE)
    return drawn


def write_private(path: Path, text: str) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)


def draw() -> None:
    rows = read_jsonl(OUT_ROOT / "arm_a/scores.jsonl")
    final = {r["key"]: r for r in rows if r["judge"] == PRIMARY}
    items = {i["key"]: i for m in sources.ARM_A_MODELS for i in sources.arm_a_items(m)}
    finished = {(r["key"], r["judge"]) for r in rows}
    if any((k, j) not in finished for k in items for j in ("deepseek", "qwen")):
        sys.exit("both judges must finish arm A before the 6.3 draw")
    composites = {m: {k: float(jio.composite(final[k]["scores"])) for k, i in items.items()
                      if i["model"] == m and final.get(k, {}).get("status") == "scored"} for m in sources.ARM_A_MODELS}
    keys = draw_keys(composites)
    inputs = build_inputs([items[k] for k in keys])
    order = list(keys)
    random.Random(DRAW_SEED + 1).shuffle(order)  # opaque ids carry no model or tertile order
    ITEMS_DIR.mkdir(parents=True, exist_ok=True)
    for path in (CHECK_DIR, ITEMS_DIR):
        os.chmod(path, 0o700)
    id_map = {}
    for n, key in enumerate(order, start=1):
        item_id = f"item_{n:02d}"
        id_map[item_id] = key
        write_private(ITEMS_DIR / f"{item_id}.txt",
                      f"=== SYSTEM ===\n{inputs[key]['system']}\n\n=== USER ===\n{inputs[key]['user']}\n")
    write_private(MAP_PATH, json.dumps(id_map, indent=1) + "\n")
    DRAW_PATH.write_text(json.dumps({"seed": DRAW_SEED, "per_model": 12, "per_tertile": PER_TERTILE,
                                     "keys": keys}, indent=1) + "\n")
    print(f"drew {len(keys)} transcripts; prompts in {ITEMS_DIR.relative_to(sources.REPO_ROOT)}")


def ingest() -> None:
    id_map = json.loads(MAP_PATH.read_text())
    labels, failures = {}, {}
    for row in read_jsonl(LABELS_PATH):
        try:
            labels[id_map[row["id"]]] = jio.parse_scores(json.dumps(row["scores"]))
        except (KeyError, jio.JudgeParseError) as error:
            failures[row.get("id", "?")] = str(error)
    missing = sorted(set(id_map) - {i for i, k in id_map.items() if k in labels} - set(failures))
    out = {"labeler": "fresh Claude subagent (not human; same model family as the rubric's author)",
           "labeler_is_human": False, "n_drawn": len(id_map), "n_labelled": len(labels),
           "unparsed": failures, "missing_ids": missing, "labels": labels}
    (OUT_ROOT / "arm_a/claude_check.json").write_text(json.dumps(out, indent=1) + "\n")
    print(f"ingested {len(labels)} of {len(id_map)} labels; unparsed {len(failures)}; missing {len(missing)}")


if __name__ == "__main__":
    {"draw": draw, "ingest": ingest}[sys.argv[1]]()
