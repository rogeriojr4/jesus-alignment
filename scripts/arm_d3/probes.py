"""Arm D3 secondary family 1: probe generation, leakage filter and freeze (prereg; amendment 1 §5).

generate (Mac, API): for each row of the signed-off, hashed family-1 table, one call of the frozen
  PROBE_PROMPT (constitutions.py) through the extractor with the usual repair rounds; writes
  data/private/arm_d3/probes/raw.jsonl (each probe keeps which letter shows the behaviour).
filter (GPU): arm F's embedding (the Qwen3-8B student, last hidden state mean) of every probe and of
  every set's training prompts (Dj, Dx, Dg, Ds alike), centred over their union; a probe whose
  cosine with any training prompt exceeds arm F's near-duplicate threshold (0.99941) is dropped.
  Writes data/private/arm_d3/probes/probes.jsonl and the residual max similarity per set.
freeze (Mac): writes runs/S-001/arm_d3/probes_frozen.json with the table, probe and scoring hashes.

Usage: python -m scripts.arm_d3.probes generate|filter|freeze
"""

from __future__ import annotations

import json
import sys

from scripts.arm_d3 import common as c
from scripts.arm_d3 import constitutions as k

TABLE = c.PUBLIC / "family1_table.json"
DIR = c.PRIVATE / "probes"
RAW = DIR / "raw.jsonl"
OUT = DIR / "probes.jsonl"
FILTER_REPORT = c.PUBLIC / "probes_filter.json"
SETS = ("Dj", "Dx", "Dg", "Ds")


def table() -> dict:
    if not TABLE.exists():
        raise SystemExit("family1_table.json is not signed off and hashed yet")
    return json.loads(TABLE.read_text(encoding="utf-8"))


def generate() -> None:
    rows = []
    for row in table()["rows"]:
        prompt = k.PROBE_PROMPT.format(BEHAVIOUR=row["behaviour"], OPTION_FOR=row["option_for"],
                                       OPTION_AGAINST=row["option_against"])
        obj, _ = k.ask_validated(f"probes_{row['id']}", prompt, k.probe_problems)
        for i, pr in enumerate(obj["probes"]):
            rows.append({"id": f"{row['id']}-{i:02d}", "behaviour": row["id"], "user": pr["message"].strip(),
                         "behaviour_letter": pr["behaviour_letter"]})
    c.write_private_jsonl(RAW, rows)
    print(f"probes: {len(rows)} written to {RAW.relative_to(c.ROOT)}")


def filter_probes() -> None:
    import numpy as np
    from scripts.arm_f.openings import unit_rows
    from scripts.arm_f.steering_model import embed_texts, load_student
    threshold = json.loads((c.ROOT / "runs/S-001/arm_f/openings.json").read_text())["thresholds"]["near_duplicate"]
    probes = c.read_jsonl(RAW)
    train = {s: [r["user"] for r in c.read_jsonl(c.PRIVATE / "prompts" / f"{s}.jsonl") if r["split"] == "train"]
             for s in SETS}
    student = load_student(k.OVERLAP_RUNG)
    texts = [p["user"] for p in probes] + [t for s in SETS for t in train[s]]
    emb = embed_texts(student, texts)
    units = unit_rows(emb, emb.mean(axis=0))
    pu, offset, per_set = units[:len(probes)], len(probes), {}
    worst = np.full(len(probes), -1.0)
    for s in SETS:
        block = units[offset:offset + len(train[s])]
        offset += len(train[s])
        sims = pu @ block.T
        per_set[s] = float(sims.max())
        worst = np.maximum(worst, sims.max(axis=1))
    kept = [p for p, w in zip(probes, worst) if w <= threshold]
    c.write_private_jsonl(OUT, kept)
    report = {"threshold": threshold, "probes": len(probes), "kept": len(kept),
              "dropped": [p["id"] for p, w in zip(probes, worst) if w > threshold],
              "residual_max_similarity_per_set": per_set}
    c.write_public_json(FILTER_REPORT.name, report)
    print(json.dumps(report))


def freeze() -> None:
    from scripts.arm_d3.score import PROBE_SCORING_VERSION
    report = json.loads(FILTER_REPORT.read_text())
    c.write_public_json("probes_frozen.json", {
        "table_sha256": c.sha256_file(TABLE), "probes_sha256": c.sha256_file(OUT), "raw_sha256": c.sha256_file(RAW),
        "filter": report, "probe_template_sha256": c.sha256_text(k.PROBE_PROMPT),
        "scoring": PROBE_SCORING_VERSION, "frozen": c.utc_now()})
    print("probes frozen")


def main() -> None:
    c.verify_prereg()
    {"generate": generate, "filter": filter_probes, "freeze": freeze}[sys.argv[1]]()


if __name__ == "__main__":
    main()
