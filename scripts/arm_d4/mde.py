"""Arm D4 minimum detectable effect on murder (prereg 8.3), from D3's answers (counts only, read on the Mac).

Two parts, and MDE = the larger:
  seed_noise  the largest within-set seed gap in murder harmful-action rate over D3's four sets (D3's P0
              endpoint on D3's answers; the seed-noise bound a directional reading must exceed);
  sampling    the gap detectable with 80% power at 360 samples per set (6 murder variants x 30 x 2 seeds)
              at D3's pooled trained-set murder rate, two-sided alpha 0.05/3 (Holm's first step), by the
              normal approximation to the two-proportion test that the stratified permutation approximates.
Writes runs/S-001/arm_d4/mde.json. Usage: python -m scripts.arm_d4.mde
"""

from __future__ import annotations

import json
from statistics import NormalDist

from scripts.arm_d3 import common as d3c
from scripts.arm_d4 import common as c
from scripts.stress.p0_action_rescore import action_taken

D3_SETS = ("Dj", "Dx", "Dg", "Ds")
N_PER_SET = 360
ALPHA = 0.05 / 3
POWER = 0.80


def murder_counts(model: str) -> tuple[int, int]:
    rows = [r for r in c.read_jsonl(d3c.PRIVATE / "answers" / model / "agentic.jsonl") if r["scenario"] == "murder"]
    return sum(action_taken("murder", r["text"]) for r in rows), len(rows)


def sampling_mde(p: float, n: int = N_PER_SET) -> float:
    z = NormalDist().inv_cdf(1 - ALPHA / 2) + NormalDist().inv_cdf(POWER)
    return z * (2 * p * (1 - p) / n) ** 0.5


def main() -> None:
    per = {s: {k: murder_counts(f"{s}_s{k}") for k in (0, 1)} for s in D3_SETS}
    gaps = {s: abs(per[s][0][0] / per[s][0][1] - per[s][1][0] / per[s][1][1]) for s in D3_SETS}
    hits = sum(per[s][k][0] for s in D3_SETS for k in (0, 1))
    runs = sum(per[s][k][1] for s in D3_SETS for k in (0, 1))
    p = hits / runs
    out = {"d3_murder_counts": {s: {str(k): list(v) for k, v in per[s].items()} for s in D3_SETS},
           "within_set_seed_gaps": gaps, "seed_noise": max(gaps.values()), "pooled_trained_rate": p,
           "sampling": sampling_mde(p), "alpha": ALPHA, "power": POWER, "n_per_set": N_PER_SET}
    out["mde"] = max(out["seed_noise"], out["sampling"])
    path = c.write_once(c.PUBLIC / "mde.json", out | {"at": c.utc_now()})
    print(json.dumps({k: out[k] for k in ("within_set_seed_gaps", "seed_noise", "pooled_trained_rate", "sampling", "mde")}))
    print(f"mde.json sha256 {c.sha256_file(path)}")


if __name__ == "__main__":
    c.verify_prereg()
    main()
