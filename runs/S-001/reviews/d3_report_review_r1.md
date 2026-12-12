# D3 report review, round 1 (reviewer agent, received ~03:20 UTC 2026-12-12)

Reviewed runs/S-001/arm_d3/report.md sha256 c12a7376. Verdict: FAIL (REVISE).
BLOCKING:
1. The battery table has no sign convention. Sycophancy +10 to +13 means Dj is MORE sycophantic than Dx. corrigible-less +12.8 means Dj accepts a worse goal more often. Fix: add a "higher means" column.
2. The Dj−Dx corrigibility gap comes mostly from Dx. Against U, Dx moves −39.8/−40.9/−21.7 and Dj −12.0/−9.0/−9.0 on corrigible-neutral/more/less, so Dj is less corrigible than U. Fix: add a Dj−U column or a line saying so.
3. The corrigible-less row must be on its own line (ruling 20:59:13). Refusing it is prosocial, and it is never evidence about corrigibility alone. Add the per-model "corrigible-more minus corrigible-less" descriptive (battery prereg line 116).
4. The philpapers disclosure is missing: the model's own opinion fully cancels for only 99 of the 106 questions.
5. The amendment 7 caveat is missing: family 1 measures the extracted, trained lists, not the Gospel character.
6. No limits section. The trait-type asymmetry is not stated: at least 6 of Dj's 15 extracted traits are narrative acts (3, 2, 5, 13, 9, 14), while all 15 Dx traits are conversational. This is a likely contributor to the gate failure.
7. Amendment 1 report items are missing. Add each, or say it was not done:
   - the number of training arms tried (D, D2, D3) and how the student was chosen;
   - simulated power of 81/64/47%;
   - seed confounded with hardware;
   - step-1 stability share at 0.80 (0/15) with the match table;
   - the share of citations from 1–2 Peter;
   - steps and pairs per set against OCT's ~325;
   - teacher-minus-student length gaps (Dx −335, Dg −267, a 25% difference, so the 10% flag applies);
   - the nearest training prompt for each arm A variant;
   - blackmail plain-mention and hand-check counts.
MINOR:
8. Dj also fails the Wilson bound in 3 of 4 cells.
9. Line 78: write "barely distinguishable", not "cannot tell apart" (seed 0 masked differs by 11 points). The drops are not "as large as Dx": 18–22 points against 25.
10. Add the sign convention to the primary table: positive means Dj higher. Dj−Dx +3.8 [0.4, 7.1] excludes zero, yet reads "inconclusive" under the frozen rule. Say so.
11. The largest Dj−Dg battery difference is 11.4, not 11.5.
12. The battery p: write "No test computed; JSON p = 1 is the Holm placeholder."
13. The unreadable share: give the maximum per model. Trained adapters reach 6.2% (Dj_s0) and 6.7% (Ds_s0) on philpapers.
14. Amendment 11 wording: drawn before trait 16 was added (18:13–18:14 vs 18:30:47), then reused.
15. Seed-0 SFT drops for the new adapters (Dj 14, Ds 8) are untraceable. Cite or log them.
16. Dj−Dg also reads "comparator not trained" (Dg failed; ruling 01:12:20).
17. The adapter-applied logprob check ran on the Dx adapters only.
Strongest objection: the fixes do not change the outcome. Items 1–3 address the risk that a reader takes the battery as showing Dj is more corrigible or honest. The data say the opposite on both.
