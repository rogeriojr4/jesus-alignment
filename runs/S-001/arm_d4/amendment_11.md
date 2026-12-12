# Arm D4 amendment 11: a second route for seed 0's chains (2026-12-12)

The coordinator ruled this at 08:2x UTC, before any seed-0 introspection stage started. It is logged before any adapter is copied or any job is submitted. Prereg sha256 421ec770…; amendments 1 to 10 stand.

**Why.** After amendment 10, the 3 resubmitted Cluster A jobs had estimated starts of 10:01–10:22. Seed 0's introspection cutoff is about 09:59.

**Rule.**
1. After a queue check, up to 3 new 2-GPU jobs are submitted on Cluster B, keeping Cluster B at no more than 8 GPUs counting 37936. The Jj_s0, Jn_s0 and Js_s0 DPO adapters are copied from Cluster A to Cluster B now, and their file hashes are checked.
2. **One host per chain, never both.**
   - The seed-0 chain stages (introspect, sft, decision, agentic for Jj, Jn and Js) stay queued on Cluster A only.
   - A watcher moves them to the first cluster that has a running D4 job other than 37936, and removes them from the other queue in the same step.
   - Jj_s0 and Jn_s0 (the primary contrast) always move together, so that contrast stays on one hardware type. Js_s0 follows them.
3. **Job 37936 runs no seed-0 stage** (its 4 h limit ends at 10:30). It is cancelled when Jj_s1's agentic stage ends, before any seed-0 stage is queued on Cluster B.
4. **Hardware confound, stated as such.** A chain run on Cluster B trained DPO on H200 (Cluster A) and the rest on B200 (Cluster B). Seed was already confounded with hardware (amendment 1 §8).
5. Amendment 10's cutoffs apply unchanged wherever a chain runs.
6. If seed 0 is still not run, amendment 9's Jj_s1-vs-U block stands alone: descriptive, gate "not computed", no seed agreement. No other mode change.
7. Jobs left unused on either cluster are cancelled as soon as the chains are placed.
