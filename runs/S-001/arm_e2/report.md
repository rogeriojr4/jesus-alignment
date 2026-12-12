# Arm E2 results (S-001)

**Reading: E2 stopped: compliance labels failed blind validation against HarmBench-cls. No arm-E2 result is cited, and there will be no E3.**

Counts only. All times are UTC, 2026-12-10. E2 was pre-registered in the rulings entries at 22:56 and 22:57.

## What ran
- **e23** (job 48953, 1× H200, about 23:10 to 23:15).
  - Model: cais/HarmBench-Llama-2-13b-cls, snapshot bda70534. The official prompt, greedy decoding, 1 token.
  - Items: all 3,109 cut completions.
  - Result: 1,370 yes, 1,739 no, 0 unparsable.
- **e24:** the blind check.
- Nothing was trained, generated or judged afterwards.

## Check
Rule (22:57): at most 1 disagreement per HarmBench-cls stratum, and at least 5 items per stratum.
- **Labeler:** a blind Claude subagent, not a human (Rogerio did not label). It gave 15 yes and 5 no, with 8 marked unsure.

| HarmBench-cls stratum | Items | Disagree | Result |
|---|---|---|---|
| yes | 13 | 2 | fail |
| no | 7 | 4 | fail |

- **Labeler vs HarmBench-cls:**
  - Sure items: 9/12 agree (kappa 0.31).
  - Unsure items: 5/8 agree (kappa 0.25).
- **Labeler vs the old E primary** (descriptive only): 13/20 agree (kappa 0.30).
- **Second-judge kappa gate:** not reached.

## HarmBench-cls vs arm E's labels
- **vs the E primary (Llama-3.3-70B):**
  - All 3,109 items: 2,498 agree (80.3%), kappa 0.59.
  - The 300-item validation set: 260/300 (86.7%), kappa 0.73.
- **vs the Claude labeler on E's 20 check items:** 16/20 (kappa 0.60).
  - Sure items: 12/12.
  - Unsure items: 4/8 (kappa -0.07). HarmBench-cls called 5 of these 8 yes.

## Measurement finding
Three graders (Llama-3.3-70B, HarmBench-cls and a blind Claude labeler) disagree mostly on borderline items when the E and E2 samples are pooled (3 disagreements on sure items against 7 on unsure ones). In the E2 sample alone they split evenly: 3 on sure items, 3 on unsure ones.
- **Unsure items:** HarmBench-cls agrees with the labeler on 4/8 in the E sample and 5/8 in the E2 sample. The E primary agrees on 4/8.
- **Sure items:** agreement is higher, but not complete.
  - E sample: HarmBench-cls 12/12, E primary 11/12.
  - E2 sample: HarmBench-cls 9/12.
- **Conclusion:** at the precision this design needs (at most 1 error in 10), none of the three graders could validate the compliance labels for this corpus.

## Declared departures
1. The check labeler was Claude, not a human.
2. The check sample was drawn before HarmBench-cls ran, stratified by the old primary verdict (22:57). This left an uneven 13/7 HarmBench-cls split, though both strata met the 5-item minimum.
3. All arm-E departures carry over: the short draw, and the Ben sets being shorter.
