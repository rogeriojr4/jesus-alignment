# Arm D4 amendment 5: the freeze feasibility cutoff moves from 05:30 to 07:30 UTC (2026-12-12)

The coordinator ruled this at 04:4x UTC, and it is logged before 05:30. The user can veto it; the coordinator is telling the user now. Prereg sha256 421ec770…; amendments 1 to 4 stand.

**Why.** Prereg 4.9's 05:30 cutoff was a feasibility guard, not a validity rule. No D4 job had started on either cluster by 04:45: all five jobs were pending on queue priority, and two earlier mini-run attempts had failed on cluster entry-path bugs that are now fixed. The validity requirement is that the items, the held-out draw, the checks, U's scores and the thresholds are frozen and hashed before any DPO job starts and before any D4 outcome exists. **No D4 outcome exists yet:** no adapter, no generated answer, no score of any trained model. Moving a time guard while nothing has been observed does not bias any result. The report discloses this amendment.

**The rule now:**
- (a) **The freeze still comes before any DPO job.** This is enforced in code:
  - `decision freeze` writes freeze.json and its entry in rulings.md.
  - The relay releases no DPO marker without them.
  - On the cluster, `run_stage` refuses any DPO stage unless freeze.json is on the host and was written before the stage starts.
- (b) **The feasibility cutoff is 07:30 UTC.** `decision freeze` refuses after 07:30. If the freeze is not logged by then, D4 stops: GPUs are released, flags are removed, and a short report covers what was built.
- (c) **The 13:00 hard end is unchanged.** No training or evaluation stage starts if the remaining path from it cannot finish evaluation and the gate by 12:00.
  - The estimate uses D3's measured durations plus margin (`run_stage.REMAINING_HOURS`, below).
  - A seed that finishes is reported. A seed that does not is reported as "not run". Nothing is extrapolated.
- (d) The mini-run still runs before any GPU stage. The coordinator declined option 2.

**Remaining-path estimates** (hours from a stage's start to the end of that seed's evaluation). They come from D3's measured stage times: DPO up to 6,392 s and SFT up to 1,105 s. Evaluation is estimated, and the Mac gate adds a 0.25 h margin.

| Stage | Hours |
|---|---|
| dpo | 4.2 |
| introspect | 2.35 |
| sft | 1.75 |
| decision | 1.4 |
| agentic | 1.0 |
