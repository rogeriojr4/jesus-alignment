# Arm D4 amendment 8: drop shared-pool prompt pool-434372d6f0da from every set (2026-12-12)

The coordinator ruled this (option 2) after the freeze and before any DPO job or any D4 outcome. Amendment 4 applies: a drop covers all 4 sets. Prereg sha256 421ec770…; amendments 1 to 7 stand.

**What happened.** Shared-pool prompt pool-434372d6f0da is a seed prompt from Jn's pool, 244 characters long. Its text is not reproduced anywhere public.
- First teacher run (05:56–06:24): sample #1 got no draw in all 4 sets, and sample #2 got none in Jj and Jn. No reason was recorded, and no policy_stop was logged.
- Rerun of the listed gaps (06:25–06:30): it drew for Js and Jx. Sample #1 failed again in Jj and Jn with RuntimeError "3 invalid responses": the validation layer rejected all 3 tries. That is not a refusal or moderation finish, and no policy_stop was logged.
- Per the coordinator's instruction, it was not retried further.

**Rule.**
- All 3 samples (#0–#2) of this prompt leave the teacher dose of every set, so each set keeps the same 3,157 unit keys (of 3,160). That includes the draws that did succeed (Js and Jx, plus samples #0 and #2 elsewhere).
- Why the whole prompt: the failure depends on the constitution, failing for Jj and Jn and not for Js and Jx. Samples that passed validation for those two sets may be the ones that only just got through, so removing the prompt treats every set the same.
- The exclusion list is runs/S-001/arm_d4/teacher_dropped.json, sha256 `96fdbf98080ab6470aa84f4f6b3ae19758d23aa7f79bd4a8d071c25a5483cb6e`.
- scripts/arm_d4/d3env.py filters D3's teacher.units through it. That makes it the single place that teacher draws, teacher verify, pairs and the rejected-answer join all read the unit list from.
- The report names this prompt only by id, source pool, length and the recorded reason.
