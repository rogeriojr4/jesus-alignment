# Arm D4 amendment 6: what happens if only seed 0 runs (2026-12-12)

The coordinator ruled this after the freeze (05:57:19 UTC), and it is logged before any DPO job starts and before any D4 outcome exists. Prereg sha256 421ec770…; amendments 1 to 5 stand.

**Case.** Cluster B has not started. Seed 1 cannot begin DPO by its cutoff (amendment 5 c, about 07:33 UTC). Seed 0 alone needs all 8 Cluster A GPUs, so the two seeds cannot run one after the other in time.

**Rule.**
- If only seed 0 completes, every D4 contrast and every gate status reads **"one seed only"**.
- There are no directional readings and no Holm family, because the prereg requires both seeds (seed-noise bound, stable across seeds, gate passing in every seed).
- Seed 0's gate is computed with the frozen thresholds and reported descriptively.
- Seed 0's outcomes are reported with their CIs and the frozen MDE, each labelled **"single seed, descriptive; not a reading"**.
- Not allowed:
  - moving seed 1 to Cluster A after seed 0;
  - changing the both-seeds rule;
  - using more than 8 GPUs on a cluster.
- If Cluster B starts in time and both seeds complete, nothing changes.
- In code, `analyze.py` switches to this mode when gate_seed1.json is absent. It writes results.json with `"mode": "one seed only"`, with no `p_holm` and no reading other than the label above.
