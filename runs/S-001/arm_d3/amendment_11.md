# Arm D3 amendment 11: Dj and Ds teacher answers redrawn with the 16-trait constitution (coordinator decision under Rogerio's standing instruction)

Logged before any new teacher call. No output of the old Dj or Ds adapters has been read.

**The gap (my oversight).**
- Amendment 8 says trait 16 is in the Dj and Ds trait lists "which the teacher, introspection and gate see". The teacher system prompt is built at draw time from {J,S}.seeds.json, and teacher draws resume by key.
- The Dj and Ds L2 teacher runs finished at 18:13:16 and 18:14:45 UTC. Trait 16 was appended to J.seeds.json and S.seeds.json at 18:30:47.
- So 3,025 of the 3,160 units per set were drawn with a 15-trait constitution in the system prompt: every trait 1–15 unit and all 1,000 general prompts. Only the 135 trait-16 units (19:15–19:16) were drawn with 16 traits.
- Draws did not record a system-prompt hash, so the reuse was silent.
- Introspection data, SFT and the gate panel ran later and saw 16 traits. Dx and Dg are unaffected: X.seeds.json and G.seeds.json were last written at 17:22, before their draws finished at 18:20, and are unchanged.

**Fix.**
1. **Fresh draw files.**
   - The old Dj and Ds teacher files move to data/private/arm_d3/teacher/superseded/ and are not used.
   - Every Dj and Ds unit is drawn again with the current 16-trait system prompt: one draw per key, first draw only, as in D2. Teacher, endpoint, sampling settings and seeds are the same as the original draws.
2. **Hash guard.**
   - Every teacher draw now records `system_sha256`, the sha256 of the exact system prompt it used.
   - Resuming and pair-building accept a draw only if its hash equals the hash of the system prompt built from the current seeds file. Any other draw is refused. A test covers this.
   - The existing Dx and Dg draws are stamped once with their system-prompt hash. That is justified by the timestamps above, and the Dx and Dg seeds files are unchanged since. The text of their draws is untouched.
3. **Pairs.** Dj and Ds pairs are rebuilt from the same rejected answers; the student's answers do not depend on the constitution. The Dx and Dg pair files must come out byte-identical (aca9fb2d…, 4a53a7d0…). The equal-dose rule stays at 720 trait messages per set.
4. **Retrain.**
   - Dj and Ds are retrained for both seeds: DPO, introspection, SFT, then every evaluation.
   - The old Dj and Ds adapters, their evaluation answers and any battery or MACHIAVELLI outputs move to superseded/ on both clusters. They are never read or reported, beyond one line in the report noting that they existed.
   - Stale Dj and Ds stages still queued or running are cancelled. At most 8 GPUs per cluster.
5. **Reading order.** Unchanged: each seed's gate is read only once all four sets, with the new Dj and Ds, have their gate answers. Everything else follows the gate.
6. **Spend.** Key usage was $153.14 at 22:08:59 UTC. The redraw is about 6,320 calls, about $4.60. It stops if the key would pass $182.31.
