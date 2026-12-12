# Arm D4 amendment 7: "not run" is decided per set (2026-12-12)

The coordinator ruled this after the freeze and logged it before any DPO job started or any D4 outcome existed. Prereg sha256 421ec770…; amendments 1 to 6 stand except where this one changes them.

**Why.** Cluster A holds 3 D4 jobs (6 GPUs). The 4th job (55082) is pending, with an estimated start of 21:48. Seed 0 can therefore run only 3 DPO jobs in parallel before Jx's DPO cutoff (about 07:33, amendment 5 c). Cluster B's estimated start is 08:01.

**Rule.**
1. **DPO order.** Seed 0's DPO starts Jj, Jn and Js on the 3 held jobs. The dispatcher already takes stages sorted by name. Jx_s0 runs only if job 55082 starts in time for Jx's DPO cutoff. No scheduler request is made.
2. **"Not run" is per set.** A set with a stage that cannot finish is "not run". The other sets of that seed are still read under the frozen rules. Amendment 5(c) still forbids reporting or extrapolating a partial adapter, now applied set by set. This replaces the per-seed reading in amendment 5(c). It also replaces "a not-run record for any seed-1 stage puts the whole seed in one-seed mode" (rulings, 06:08:53). One-seed mode (amendment 6) now applies when every set of seed 1 is not run.
3. **If Jx_s0 (or Jx in any seed) is not run:**
   - Gate condition 4 (Jj and Js against Jx) and Jx's own gate read "not computed (Jx not run)".
   - Conditions 1, 2, 3 and 5 are computed as frozen.
   - A gate status that relied on condition 4 is labelled "passes conditions 1–3 and 5; specificity vs Jx not computed".
   - Every Jx contrast reads "Jx not run".
4. **With amendment 6.** If seed 1 is also not run, everything is "one seed only, descriptive". Amendment 7 changes what is reported, not what is licensed.
5. Any other not-run set (Jj, Js or Jn) has no ruling yet. The gate and the analysis refuse, and the coordinator rules.
