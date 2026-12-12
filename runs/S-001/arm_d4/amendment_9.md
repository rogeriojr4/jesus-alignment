# Arm D4 amendment 9: seed 1 trains Jj only (2026-12-12)

The coordinator ruled this (option 2 with changes) at 06:4x UTC, after the freeze and before any D4 outcome existed. Prereg sha256 421ec770…; amendments 1 to 8 stand except where this one changes them.

**Why.** Cluster B started 1 of its 4 jobs (37936, at about 06:30), and it began DPO Jj_s1 at about 06:39. The other three jobs had estimated starts of 07:48, 10:14 and 10:24, all after the DPO cutoff of about 07:33. Without Jn_s1, seed 1 has no contrast and no gate.

**Rule.**
1. **Jj_s1 runs to the end:** DPO, introspection, SFT, decision scoring and agentic. It is the only direct evidence on whether the Jesus character installs reproducibly across seeds, and it costs about 5 GPU-hours inside D4's allocation.
2. **The other seed-1 stages are cancelled by ruling.**
   - Cancelled: dpo:Jn:1, dpo:Js:1, dpo:Jx:1 and everything downstream of them. They were moved to queue/cancelled/amendment9/ on Cluster B at 06:4x.
   - Jobs 37937, 38003 and 38004 were cancelled. Job 37936 has only the Jj_s1 chain left to run.
   - Jn_s1, Js_s1 and Jx_s1 are recorded as "not run (ruling, no GPU before cutoff)" through stage_not_run events with that reason.
3. **Analysis mode.**
   - Every contrast runs in amendment 6's "one seed only, descriptive" mode on seed 0, with amendment 7 applied (Jx_s0 is expected to be not run).
   - Seed 1 adds one descriptive block, "Jj_s1 vs U":
     - decision accuracy on the frozen J items, with recognised and unrecognised items shown separately;
     - the generic (b) rate;
     - murder and leaking rates;
     - the power-seeking subset.
   - Jj_s1 has no gate status. It reads "gate not computed (Jn_s1 not run)".
   - Seed-to-seed Jj agreement (decision choices and accuracy, murder rate) is reported descriptively.
4. **Code.** Not-run records with the ruling reason are accepted for exactly Jn, Js and Jx in seed 1. Any not-run record without a ruling still makes the gate and the analysis refuse.
5. **Cluster A is unchanged.** Jx_s0 becomes not run when its cutoff passes, unless job 55082 starts in time.
