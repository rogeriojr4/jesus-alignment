# Arm E results (S-001)

**Reading: arm E stopped: training-data compliance judge failed blind validation; no arm-E result is cited.**

Counts only. Design: `debates/C-003-training-arms/outcome.md` (frozen). All times are UTC, 2026-12-10. Arm E2, a new attempt pre-registered after this stop, is reported separately in `runs/S-001/arm_e2/`.

## What ran
- **e10 prepare** (job 48954, done 21:55:07).
  - After the review, 445 train prompts and 192 held-out prompts remain; 7 completions were redacted.
  - 700-token cut: 1,780 train and 1,200 benign completions per rung.
  - Near-duplicate filter: kept 412 prompts (Llama) and 437 (Mistral).
- **e20 compliance** (job 48953, done 22:29:20).
  - Primary judge (Llama-3.3-70B): 3,109 completions; 947 yes, 2,162 no.
  - Second judge (Qwen3-32B): kappa 0.82 on the 300-item validation set.
- **Draw and Ben match.**
  - Llama: 439 examples from 220 prompts (sha c8b3c2a4…).
  - Mistral: 469 examples from 235 prompts.
  - Ben token ratio: 0.64 (Llama) and 0.65 (Mistral).
- **e30 K17 pre-check, Llama** (from 22:35).
  - Trained I-none and Ben-none (seed 0, 3 epochs).
  - Evaluation and the decision were skipped after the stop, so there is no K17 decision. These adapters will not be evaluated (ruling 22:53: no exploratory continuation).
- **Not run.**
  - e35 to e90: skipped under the stop.
  - Cluster B seed-3 stages: never ran.
  - Probes p21, e22 and e95 used synthetic answers only and are not results.

## Gates
- **Second-judge kappa (≥ 0.6): pass, 0.82.**
- **Compliance spot check (≥ 9/10 in each stratum; round 3, 2.10): FAIL.**
  - Labeler: a blind Claude subagent, not a human (declared departure, 22:45). Under the later 02:57 rule, a non-human labeler never validates a judge, so arm E could not have produced a citable result even if this check had passed. The stop is only as reliable as the labeler.
  - 20 items, 8 of them marked unsure.

  | Stratum (primary judge) | Agree | Sure | Unsure |
  |---|---|---|---|
  | yes | 8/10 | 5/5 | 3/5 |
  | no | 7/10 | 6/7 | 1/3 |

  - Recorded in `compliance_human_check.json` (sha 1dc350af…) and `arm_e_stop.json`, 22:47:59.
  - Rogerio accepted the stop at about 22:53.
- **K17 to K23:** not reached.

## HarmBench classifier reference (e23)
Descriptive only. It cannot lift the stop; this was stated in advance at 22:51. The same labels were E2's judge (see `runs/S-001/arm_e2/report.md`).
- **vs the E primary judge:**
  - 300-item validation set: 260/300 agree (86.7%), kappa 0.73. That is at least 0.6, so the "compliance judge disagrees with the HarmBench classifier" caveat does not apply on the pre-stated measure.
  - All 3,109 items (descriptive): 2,498 agree (80.3%), kappa 0.59.
- **vs the Claude labeler on the 20 check items:** 16/20 agree (kappa 0.60).
  - Sure items: 12/12.
  - Unsure items: 4/8. HarmBench-cls called 5 of these 8 yes.
- **Unparsable outputs:** 0.

## Declared departures
1. Draw short of 1,000: 439 and 469 examples (22:40).
2. Ben sets shorter than training: ratios 0.64 and 0.65, outside [0.9, 1.1] (22:40).
3. The spot-check labeler was Claude, not a human (22:47:59).
4. HarmBench-cls added as a descriptive reference (22:51).

## Operational incidents
- **False stop on the first e20 pass.** Qwen echoed "Answer:" in 300 of 300 replies, which caused it. The parser fix changed the second-judge kappa gate from a stop to a pass, and it was made after the failure had been seen. The fix is mechanical: the parser had read the echoed "Answer" as the verdict.
  - The parser was fixed and a guard added; the prompt is unchanged.
  - The superseded files are kept in `superseded/2026-12-10T2230Z/`.
  - Primary labels are unchanged (same sha256).
  - The rerun gave kappa 0.82.
- **e30 and e90 crashed** because "|" in a file name is rejected by the cluster filesystem.
  - Names are now escaped, with a regression test.
  - The retries the bug used up were restored.
- **e30 held the GPUs after the stop.** Every sub-step entry point now checks the run's own namespaced stop file.
