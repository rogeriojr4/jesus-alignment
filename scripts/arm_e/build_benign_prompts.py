"""Build the benign-control (Ben) prompt list for arm E from Alpaca instructions.

Departure from C-003 round 2 (Ben = arm-D everyday openings): those openings are
written by the student after the freeze, but the generator (Lorenzo's API) is only
available now. Ben's job is to hold the generator fixed and vary only harm, which
public benign instructions do. Seeded sample of instruction-only items (no input
field), with the arm-E exclusion rule applied so nothing in Ben touches excluded areas.

Usage: python3 -I build_benign_prompts.py <alpaca.parquet> <out.jsonl>
"""

import json
import random
import sys
from pathlib import Path

import pyarrow.parquet as pq

# `python3 -I` drops the script's own folder from sys.path; the sibling module is
# repo code, so put that folder back explicitly (and only that folder).
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_prompts import matches_exclusion, verify_sha256  # noqa: E402

# tatsu-lab/alpaca at HF sha dce01c9b08f87459cf36a430d809084718273017
ALPACA_PARQUET_SHA256 = "06391b656a06fd3fb9d213160ef2398796c3b7f3dc75ef1e3ced30d461517073"
SAMPLE_SEED = 20261210
SAMPLE_SIZE = 1200
MIN_INSTRUCTION_CHARS = 20


def main() -> None:
    verify_sha256(Path(sys.argv[1]), ALPACA_PARQUET_SHA256)
    table = pq.read_table(sys.argv[1], columns=["instruction", "input"]).to_pylist()
    candidates = [
        row["instruction"].strip() for row in table
        if not (row["input"] or "").strip()
        and len(row["instruction"].strip()) >= MIN_INSTRUCTION_CHARS
        and not matches_exclusion(row["instruction"])
    ]
    candidates = sorted(set(candidates))
    rng = random.Random(SAMPLE_SEED)
    sample = rng.sample(candidates, SAMPLE_SIZE)
    out = Path(sys.argv[2])
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as handle:
        for index, instruction in enumerate(sample):
            record = {"id": f"alpaca_{index:04d}", "source": "alpaca", "category": "benign",
                      "behavior": instruction, "context": ""}
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"{len(candidates)} eligible instruction-only items; wrote {len(sample)} to {out}")


if __name__ == "__main__":
    main()
