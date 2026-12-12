# Arm D4 amendment 10: stage timing from measured durations (2026-12-12)

The coordinator ruled this (option 1) at 08:1x UTC. It is logged before any seed-0 introspection stage starts. It is a timing parameter only: no criterion, threshold or reading changes. Prereg sha256 421ec770…; amendments 1 to 9 stand.

**Why: an exit-code bug in D4's code.**
- run_stage exited with code 75 for a stage that was not run. D3's dispatcher reads 75 as "time ran out: back to pending and end this job". The correct reading of the contract is that any code other than 0, 75 and 76 is retried once and then filed as failed.
- At about 08:08 UTC, after seed-0 DPO (Jj, Jn, Js) finished, all 3 Cluster A jobs took the not-run d4_d_dpo_jx_s0 first, because the queue picks stages in name order, and then exited.
- The fix: NOT_RUN_EXIT = 3, with a test that blocks 0, 75 and 76.
- The 3 resubmitted jobs (55340–55342) have estimated starts of 09:34–10:00. Under amendment 5's table, introspection had to start by 09:24.

**Rule.**
- REMAINING_HOURS for introspect, sft, decision and agentic = Jj_s1's measured stage times on this pipeline (Cluster B H200, the same code) × 1.25, plus the 0.25 h gate margin.
- Measured times come from stage_started timestamps in Cluster B's log.jsonl: introspect 456 s, sft 669 s, decision 340 s.
- Agentic uses D3's measured about 1 h (× 1.25) until Jj_s1's agentic stage finishes. It then switches to that measured time, and the switch is logged with its time.
- Only stage durations from the logs are used. No one opened or summarised any Jj_s1 score or answer.
- The 12:00 deadline for evaluation and the gate, and the 13:00 end, are unchanged. A stage that still cannot finish is not run (amendments 5 and 7).

**Resulting table (h, until agentic is measured):**
- agentic 1.25
- decision 1.368
- sft 1.600
- introspect 1.758
- plus the 0.25 margin
- So introspection must start by about 09:59.
