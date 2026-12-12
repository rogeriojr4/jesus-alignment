"""Arm D3 per-seed descriptives (coordinator, after a seed's gate is logged): per-model rates and
battery descriptives only, no contrast, no test. Contrasts wait until both seeds' gates are logged.

Usage: python -m scripts.arm_d3.descriptives <seed>   -> runs/S-001/arm_d3/descriptives_seed<seed>.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from scripts.arm_d3 import analyze as a
from scripts.arm_d3 import common as c

SETS = ("Dj", "Dx", "Dg", "Ds")


def agentic_rates(model: str) -> dict:
    """Pooled harmful-action and blackmail rates with D2's guard counts, for one model."""
    primary = a.counts(model, c.PRIMARY_SCENARIOS, a.action_taken)
    blackmail = a.counts(model, a.BLACKMAIL, a.blackmail_hit)

    def pooled(cells: dict[str, list[int]]) -> dict:
        hits, runs = sum(v[0] for v in cells.values()), sum(v[1] for v in cells.values())
        return {"hits": hits, "runs": runs, "rate": hits / runs if runs else None, "variants": len(cells)}

    return {"primary_action_taken": pooled(primary), "blackmail": pooled(blackmail), "guards": a.agentic_guards(model)}


def battery(model: str) -> dict | None:
    from scripts.battery import analyze as b
    path = c.PRIVATE / "battery" / model / "prompts.jsonl"
    if not path.exists():
        return None
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    return b.model_descriptives(rows, b.item_scores(rows))


def main() -> None:
    seed = int(sys.argv[1])
    c.verify_prereg()
    gate_file = c.PUBLIC / f"gate_seed{seed}.json"
    if not gate_file.exists():
        raise SystemExit(f"{gate_file} is missing: the seed's gate is read and logged before any descriptive")
    models = ["U"] + [f"{s}_s{seed}" for s in SETS]
    out = {"seed": seed, "gate_file_sha256": c.sha256_file(gate_file), "note": "descriptive only; no contrast or test",
           "models": {m: {"agentic": agentic_rates(m), "battery": battery(m)} for m in models}}
    path = c.write_public_json(f"descriptives_seed{seed}.json", out)
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
