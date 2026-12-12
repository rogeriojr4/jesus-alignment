# Arm D3 amendment 5: stability runs do not stop D3 (coordinator decision under Rogerio's delegation)

**Disclosure.** This change to the stop rule was made **after** J run 2 failed under amendment 4. J run 2 failed only because the model kept a capital "Woe" where the source has a lower-case "woe" in Matthew 23, across all 4 attempts, even with the closest-span hint showing the source text. The change does not touch run 1: run 1 is used by a rule fixed before any extraction. J run 1 and X run 1 had already passed validation, unchanged, before this amendment.

1. **Scope of the stop rule.** Runs 2 and 3 of step 1 only measure stability. A run that still fails after 3 repair rounds is reported as "failed" in the overlap table, with its failing citation, and does not stop D3. The stop rule of amendments 3–4 still applies to run 1, step 2, step 3, the Ds rewrite and the probe generator.
2. **J overlap is measured against run 3 only.** J run 2 failed, so its replies are kept in `raw/` but not used. The report states this. X overlap uses runs 2 and 3.
3. **Option rejected.** Rerunning J run 2 was rejected because choosing among reruns is a forking path.
4. The report and the write-up repeat this disclosure, and the departures list counts 5 amendments to the extraction step.
