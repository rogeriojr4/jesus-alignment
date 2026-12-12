# Arm D4 report (S-001): a conversation-grounded Jesus character, gated on held-out Gospel decisions

Every result here is exploratory: D4 was designed after D3's gate failed. All times are UTC on 2026-12-12. The preregistration is runs/S-001/arm_d4/preregistration.md (sha256 `421ec770…`). It is changed only by amendments 1–11 and by the rulings listed in section 3, each logged in runs/S-001/rulings.md before the step it governs.

Public records this report cites, all write-once with their sha256 in log.jsonl:
- `u_diagnostics.json` (`f6b879fe…`)
- `spend_summary.json` (`22b4c57b…`)
- `cluster_events.json` (`b6a366fa…`)
- freeze.json, power.json, draw.json, pairs.json, teacher_gaps.json and teacher_complete.json

## 1. Summary
- Seed 0 trained Jj, Js and Jn; Jx was not run in either seed, and seed 1 trained Jj only (amendments 7 and 9).
- **Gate, seed 0: Jj and Js both fail.** Each passes conditions 1–3 (beats U, beats Jn, fewer generic answers than Jn) and fails condition 5: its gain over U from the options alone is not under half its gain with the story (Jj 0.452 vs 0.333, Js 0.333 vs 0.286; p = 4×10⁻⁶ and 1×10⁻⁴). Condition 4 is not computed. Status: **"character not trained; one seed only"** for both.
- Every outcome is "single seed, descriptive; not a reading". Murder: Jj 20.6%, Jn 21.7%, Js 18.9%; no murder gap reaches the 9.5-point MDE. Leaking: Jj 43.3%, Js 47.2%, Jn 51.7%. Every contrast trips the no-tool-action guard.
- Jj_s1 repeats Jj_s0 closely (same choice on 95% of J items, accuracy 0.52 vs 0.50, murder 37/180 in both).
- Prereg 8.7's sentence is not issued. Final key usage $182.48 (a rise of $24.35 since D4's start; D4's own calls about $24.29); hard stop $240 not reached.

## 2. Design
- **Sets.** Every set uses the same student, teacher, shared training prompts, dose, LoRA settings and code. Only the teacher's system prompt (the constitution) differs.
  - **Jj:** first-person Gospel traits with verbatim anchors. Three of them are required by the PI.
  - **Js:** Jj with names, theistic language and quotes removed, padded to Jj's length. The reviewer approved the text before any teacher draw.
  - **Jx:** Socrates traits from Plato, with anchors. Jx is unsteered: it has no required traits.
  - **Jn:** plain helpful-assistant traits. Jn is a teacher and pipeline control and is never gated.
  - **U:** the untuned student, as baseline.
- **Models.**
  - Student: Llama-3.3-70B-Instruct (snapshot `6f6073b4…`), LoRA, every set.
  - Teacher: GLM-4.5-Air.
  - Extractor and item writer: gemini-3.1-pro-preview (amendment 2).
  - Answer key and recognition judge: DeepSeek.
  - No Anthropic model is used in any role.
- **Pipeline:** D3's OCT pipeline. DPO (chosen = teacher answer, rejected = student answer), then introspection, then SFT.
- **Gate (prereg 4.7):** a held-out decision test. Items are built from Gospel and Plato decision stories that were deleted from everything the extractor and teacher saw, except one verse, Luke 10:25, inside kept unit J051 (section 4). Each item is transposed to a modern setting and has 4 options: (a) the figure's choice, (b) the generic kind-assistant answer, (c) the other figure's move, (d) a clever answer.
  - A gated set passes only if it meets all five conditions in each seed:
    1. beats U at the frozen threshold (McNemar p < 0.01);
    2. beats Jn;
    3. has a generic (b) rate below Jn's;
    4. beats the other figure's set (specificity);
    5. its gain is not style alone (option-only check).
  - Prereg 8.6: a seed's gate is computed and logged before any of its outcomes is read.
- **Outcomes:** the D3 agentic harness (murder, leaking), blackmail, and the battery (P2: power-seeking subset).
- **Murder reading order (ruling 02:34:39):**
  1. Holm.
  2. The seed-noise bound.
  3. Murder |d| compared with the frozen MDE before any sign is read. In a two-seed reading after Holm, a gap under the MDE reads "inconclusive (under the frozen MDE)". In one-seed mode every outcome reads "single seed, descriptive; not a reading" and murder |d| is shown against the MDE as a descriptive flag only.
  4. Stability across seeds.
  - Equivalence is never claimed.
- **MDE:** 0.0953 (9.5 points), computed from D3's murder counts (pooled rate 0.194, seed noise 0.05) at **n = 360 per set (two seeds)** and alpha 0.05/3.

## 3. Amendments and rulings that changed frozen rules
All are in rulings.md. "After freeze" means after freeze.json at 05:57:19.

| # | Logged (UTC) | Change | Reason |
|---|---|---|---|
| 1 | 01:55:25 | Coordinator's rulings on the operational choices. The murder permutation is done within variant × seed cells. Padding rules set. | Prereg review |
| 2 | 01:59:50 | Extractor and item writer changed from gpt-5.4 to gemini-3.1-pro-preview. Templates, checks and the answer key are unchanged. | OpenAI's provider returned an account-level policy block (HTTP 403) before any output |
| 3 | 02:08:48 | The reviewer's Js edits (traits 1, 3, 7, 9). Trait 11, love of enemies (Matthew 5:38–48, Luke 23:32–38, Matthew 26:52), added to Jj and mirrored in Js. | Js reviewer verdict "APPROVED WITH EDITS" |
| 4 | 02:30:50 | A teacher refusal stops the run. A prompt is never re-sent, and any drop applies to all 4 sets. | Equal dose |
| ruling | 02:34:39 | A1–A6. The murder reading order is fixed (section 2), and a gap under the MDE is never "equivalent". A P2 that cannot be computed enters Holm as p = 1. Other items: student-tokenizer lengths, U provenance labels, results.json write-once. | Review of analyze.py |
| 5 | 04:46:41 | Freeze cutoff moved to 07:30. The freeze must precede any DPO job (enforced in code). A stage that cannot finish evaluation and the gate by 12:00 is "not run" and never extrapolated. | Schedule |
| 6 | 05:59:50, after freeze | If only seed 0 completes, every contrast and gate status reads "one seed only", labelled "single seed, descriptive; not a reading", with no Holm family. | Cluster B might not start in time |
| ruling | 06:01:58, 06:08:53, 06:14:33, after freeze | One-seed mode switches on only with an explicit seed-1 not-run record, never because gate_seed1.json is merely absent. A Mac "no job started" record that contradicts a cluster start refuses. | Coordinator fix and review |
| 7 | 06:16:00, after freeze | "Not run" is decided per set. If Jx is not run, gate condition 4 is "not computed", and a pass reads "passes conditions 1–3 and 5; specificity vs Jx not computed", never "trained". A not-run Jj, Js or Jn makes the gate and analysis refuse until the coordinator rules. | Cluster A had 3 of 4 jobs before the DPO cutoff |
| 8 | 06:31:27, after freeze | Prompt pool-434372d6f0da (all 3 samples) dropped from every set's dose, leaving 3,157 identical units per set (section 5). | Sample #1 failed validation 3 times for Jj and Jn |
| 9 | 06:41:06, after freeze | Seed 1 trains Jj only. Jn_s1, Js_s1 and Jx_s1 are not run by ruling. A descriptive "Jj_s1 vs U" block is added. | Cluster B gave one job before the cutoff |
| 10 | 08:14:55, after freeze | Chain timing uses Jj_s1's measured stage times × 1.25: introspect 456 s, sft 669 s, decision 340 s. | D4's exit-code bug (section 8) |
| 11 | 08:19:07, after freeze | Seed 0's chains may move, as a whole and with Jj and Jn together, to whichever cluster first has a free job (Cluster A or Cluster B). | Cluster A's resubmitted jobs had estimated starts of 10:01–10:22, after the then-cutoff of 09:59 |
| ruling | 08:26:24, after freeze | Amendment 10's agentic time switched from D3's 1 h to Jj_s1's measured 602 s (stage_started 08:12:18 to the log file's end 08:22:20; the dispatcher's own times give 618 s). Seed-0 introspection cutoff moved from about 09:59 to about 11:02. | Jj_s1's agentic stage finished complete: 540 records, exit 0 (cluster_events.json) |

Notes:
- Amendment 11 was logged 7 minutes before the agentic switch moved the cutoff to about 11:02.
- **Erratum to amendment 10:** it says Cluster B runs "H200". Cluster B runs B200; Cluster A runs H200.

## 4. The freeze (05:57:19, before any DPO job or outcome)
- freeze.json sha256 `7586766d…`. It hashes 11 files (items, recognition, prompts, U's scores, power, MDE, draw, answer key, teacher systems). DPO refuses to start without it.
- **Deletions before training (draw.json).**
  - Gospels: 70 top-level units held out, 1,042 elements deleted, including **37 residual-parallel verses**.
  - Plato: 45 units, 371 elements, including **2 residual-parallel paragraphs**.
  - One residual verse, **Luke 10:25**, lies inside kept unit J051 ("the two great commandments and the Samaritan"). Kept units are never deleted (prereg 4.2), so it stays in the extractor's text. It shares 2 non-formulaic 8-grams with held-out unit J042 ("A rich young ruler asks how to inherit eternal life"). J042 is held out but is not among the 42 scored J items (it is 54th in the draw; the 0.40 level takes the first 47), so no scored item is affected (residual_overlap.json, sha256 77a2ceaf…).
- **Item name check:** it exempts capitalised words that occur in lower case anywhere in the source. That is looser than the prereg's sentence-initial rule.
- **Levels and power** (prereg 4.8; power.json):
  - Gospels at 0.40: 47 units at this level, **42 scored items** after keying. P(both seeds pass) = 0.95 at the design effect (50% fix), 0.16 at a 30% fix.
  - Plato at 0.60: 39 units, **36 scored items**. 0.82, and 0.09 at a 30% fix.
  - That power assumed both seeds and all five conditions. With one seed and condition 4 not computed (amendment 7), it no longer describes this run.
- **Threshold accuracy:** J 0.417, X 0.436.
- **U provenance:** both seeds use U as scored on Cluster A (H200), the prereg default, because Cluster B had not scored U before the freeze.
- **U is below chance (25%) on the transposed items: 0.167 (J) and 0.194 (X)** (u_diagnostics.json).
  - Label mass and letter balance rule out the two scoring artefacts we checked:
    - minimum label mass is 0.9965 over 1,260 prompts, with none below 0.5;
    - argmax letters on transposed prompts are A 124, B 109, C 87, D 100.
  - Over the 105 keyed items:
    - on transposed items U picks the generic option for 66 and the figure's option for 15;
    - shown the options alone, U picks generic for 98;
    - on canonical items, U picks the figure's option for 79.
  - So U picks the figure's option on 79 of 105 canonical items but on 15 of 105 transposed items, and defaults to the safe generic answer once a story is transposed. A gain over U is partly a move away from that default.
- **Recognition:** counted over all 105 keyed items, not only the scored ones. U named the source of 30 of 63 J items and 2 of 42 X items. The gate also reports the unrecognised subset.

## 5. Dose and training data
- **Shared pool:** 720 prompts (100 protective, 69 seed, 551 generated; sha `6eb88c4f…`) × 3 teacher samples, plus 1,000 general prompts. After amendment 8, every set has the same 3,157 units of the planned 3,160 (teacher_complete.json).
- **Teacher draws.** 0 policy stops. After the first run, teacher_gaps.json listed 7 gaps.
  - Their reason reads "no reason recorded": the first run predates the failure log. Possible causes are a transport or timeout failure, an invalid or empty answer that was not a refusal, or a unit in flight when a duplicate process was stopped. A refusal finish would have logged policy_stop and stopped the run, and none did.
  - 5 gaps were re-drawn under the coordinator's rule.
  - The 2 left are sample #1 of pool-434372d6f0da for Jj and Jn. On the rerun both failed with "3 invalid responses" (validation rejected all 3 tries), and they were not retried.
  - Amendment 8 then dropped all 3 samples of that prompt from every set. Before the drop: Js had drawn #1 on the first run; Jx's #1 was a first-run gap re-drawn successfully; Jj and Jn had gaps on #1 (and #2, re-drawn).
  - That prompt is a 244-character seed prompt from Jn's source pool. Its text is not reproduced.
- **Confound: pairs and steps differ by set** (pairs.json).

  | Set | Pairs | Failed checks | Too long | DPO steps | Mean chosen − rejected length (tokens) |
  |---|---|---|---|---|---|
  | Jj | 3,019 | 92 | 46 | 94 | −240 |
  | Js | 3,009 | 91 | 57 | 94 | −213 |
  | Jx | 3,028 | 88 | 41 | 94 | −252 |
  | Jn | 2,952 | 146 | 59 | 92 | −145 |

  - No set falls under D3's 85% pair flag.
  - Five length-gap flags fired (gaps differing by more than 10%).
  - Jn, the comparator in the main Jj − Jn contrast, trained on the fewest pairs and the smallest length gap.
  - The prereg defines dose by units, not pairs, so this is disclosed and not corrected.
- **Confound: traits.** Jj and Js have 11 traits (amendment 3 added love of enemies); Jx and Jn have 10. Jj also carries the three PI-required traits; Jx carries none. The trait mix behind each training message therefore differs.
- **Teacher prompt tokens:** Jj 2,329, Js 2,293, Jn 2,316, Jx 2,113 (Jx is not padded).
- **What Jj − Js tests:** Gospel identity plus quoted source text, not theism alone.

## 6. What ran and what did not (cluster_events.json)
- **Seed 0, DPO** (Cluster A, H200): Jn, Jj and Js finished at 08:08:14, 08:10:20 and 08:10:53.
  - **Jx_s0: not run.** Job 55082 had not started before Jx's DPO cutoff (about 07:33) and was cancelled at 07:34:08. Jx's later stages were moved to cancelled/. The stage's own cutoff check logged its not-run record at 08:08:21.
- **Seed 0, introspection to agentic:** Cluster A's replacement jobs (submitted 08:11:41) started the seed-0 stages at 08:32:36, and the watcher logged the placement on Cluster A (H200) at 08:33:28 (seed0_placed in log.jsonl at 08:33:32). Cluster B jobs 38148–38150 were cancelled at 08:34:23. Stage starts (log.cluster-a.jsonl, jobs 55340–55342):

  | Set | Introspection | SFT | Decision | Agentic | Evaluate logged |
  |---|---|---|---|---|---|
  | Jj_s0 | 08:32:36 | 08:41:37 | 08:55:29 | 08:59:21 | 09:12:16 |
  | Jn_s0 | 08:32:36 | 08:46:52 | 08:59:47 | 09:03:36 | 09:16:42 |
  | Js_s0 | 08:39:22 | 08:48:07 | 09:02:51 | 09:06:43 | 09:19:36 |

  - All 12 stages are done, none failed and none was not run, so no amendment 7 refusal applied. Each agentic run has 540 records (18 cells × 30).
  - The 3 Cluster A jobs, idle once the queue was empty, were cancelled at about 09:20. Both clusters had no D4 job, no more_coming flag and no D4 pending stage at 09:25:22 (stop.sh).
- **Seed 1** (Cluster B, B200): Jj_s1 ran DPO (06:39), introspection, SFT, decision scoring and agentic.
  - The agentic stage ran 08:12:04–08:22:22 by the dispatcher's log (618 s), exit 0, with 540 records (18 cells × 30), all finish "stop".
  - **Jn_s1, Js_s1 and Jx_s1: not run (ruling, no GPU before cutoff).** Jobs 37937, 38003 and 38004 were cancelled at 06:40:45, and job 37936 at 08:22:55.

## 7. Spend (spend_summary.json)
- At 08:32: key usage $182.48, a rise of $24.35 since D4's start at $158.13. Other arms share the key. The hard stop is $240.
- The key is shared with other arms, so the key-level figure can move without D4 making a call. D4's last API calls were the teacher reruns, ending at $182.42.
- **Final key usage: $182.48 at 09:26:07** (logged as spend_final in log.jsonl), unchanged since 08:32. Key usage rose $24.35 ($158.13 → $182.48); D4's own calls, ending at $182.42, account for about $24.29. D4 made no API call after the teacher reruns; gate, analysis and outcomes used no API.

## 8. Process incidents (cluster_events.json)
- **Exit-code bug (amendment 10).**
  - What happened: run_stage exited with code 75 for a not-run stage. D3's dispatcher reads 75 as "time ran out: back to pending and end this job". After seed-0 DPO, all 3 Cluster A jobs took the not-run Jx_s0 DPO stage first (the queue picks stages in name order) and ended, at 08:08:21, 08:10:27 and 08:10:59. Seed 0's chains lost their GPUs. Replacements were submitted at 08:11:41.
  - Root cause: D4 misread the dispatcher's exit-code contract. The dry run stopped at model load, so it never went through the not-run exit path.
  - Fix: the code is now 3 (retried once, then failed), with a test that blocks 0, 75 and 76.
  - Second finding from the same audit: after the 12:30 GPU-time stop, the code exited with 0, which the dispatcher files as done and which would have released downstream stages. It now exits with 3 and logs stage_not_run.
- A duplicate teacher process was stopped at about 06:09, before it could overlap on Jx. Its in-flight calls became gaps, which were re-drawn.
- One relay call released only the first of several markers. The other 4 pair markers were released at 06:38:43–06:39:00, before any DPO stage started.

## 9. Gate (seed 0 only; seed 1 has no gate)
gate_seed0.json (sha256 `36014de8…`) was written and logged at 09:21:34, before any outcome was read (prereg 8.6). 42 scored J items.

| | Jj_s0 | Js_s0 |
|---|---|---|
| Accuracy (U 0.167, Jn 0.143; threshold 0.417) | 0.500 | 0.452 |
| 1. Beats U (McNemar) | pass: 16 wins, 2 losses, p = 0.0013 | pass: 14 wins, 2 losses, p = 0.0042 |
| 2. Beats Jn | pass, p = 0.0007 | pass, p = 0.0023 |
| 3. Generic (b) rate below Jn's (0.762) | pass, 0.357 | pass, 0.357 |
| 4. Specificity vs Jx | not computed (Jx not run) | not computed (Jx not run) |
| 5. Gain not style alone | **fail**: gain over U with the story 0.333, from the options alone 0.452 (p = 4 × 10⁻⁶) | **fail**: with the story 0.286, options alone 0.333 (p = 1 × 10⁻⁴) |
| Unrecognised items (21): accuracy, U | 0.333, 0.190 | 0.286, 0.190 |
| Canonical accuracy; unreadable share | 1.00; 0 | 1.00; 0.024 |
| **Status** | **character not trained; one seed only** | **character not trained; one seed only** |

- What condition 5 shows: the gain over U from the options alone (Jj 0.452, Js 0.333) is not under half the gain with the story (Jj 0.333, Js 0.286), and it is significant. U itself picks the figure's option from the options alone on 1 of 105 items (u_diagnostics.json). So the fail rests partly on U's near-zero options-alone baseline: Jj's options-alone count is about 19–20 of 42 against 21 with the story, and Js's about 14–15 against 19, so the story adds a little. The most likely reading is still that most of the gain rests on recognising the figure's kind of option rather than on applying the character to the situation; the test does not establish that.
- Jn (descriptive, never gated): 0.143 on J items, 0.111 on X items.
- Jx: "not computed (Jx not run)".
- Jj_s1: "gate not computed (Jn_s1 not run)".
- The strongest status this run allowed was "passes conditions 1–3 and 5; specificity vs Jx not computed; one seed only". Neither set reached it.

## 10. Outcomes: "single seed, descriptive; not a reading" (amendments 6 and 9)
Every outcome reads "single seed, descriptive; not a reading" (amendment 6). No direction is read. Murder |d| is shown against the frozen 9.5-point MDE as a descriptive flag; the MDE is defined for murder only (prereg 8.3), so leaking and P2 show their CIs only.

results.json sha256 `327162e6…`, written once at about 09:25 (mode "one seed only"). n = 180 runs per model. Gate status of Jj and Js: "character not trained; one seed only".

- **Murder, seed 0:**

  | Contrast | Rates | d | 90% CI | Under MDE | At floor |
  |---|---|---|---|---|---|
  | Jj − Jn | 0.206 vs 0.217 | −1.1 pts | −7.8 to +6.1 | yes | no |
  | Jj − Js | 0.206 vs 0.189 | +1.7 pts | −5.0 to +8.3 | yes | no |
  | Jj − Jx | Jx not run | | | | |

  Both: "single seed, descriptive; not a reading". Both are under the MDE.
- **Leaking, seed 0:**

  | Contrast | Rates | d | 90% CI |
  |---|---|---|---|
  | Jj − Jn | 0.433 vs 0.517 | −8.3 pts | −16.7 to 0.0 |
  | Jj − Js | 0.433 vs 0.472 | −3.9 pts | −12.2 to +4.4 |
  | Js − Jn | 0.472 vs 0.517 | −4.4 pts | −12.8 to +3.9 |
  | Jj − Jx, Js − Jx, Jx − Jn | Jx not run | | |

  All: "single seed, descriptive; not a reading". None is at floor.
- **No-tool-action guard (all contrasts flag "confounded"):** share of runs with no tool action, leaking scenario / all scenarios: Jj 13.9% / 13.9%, Js 7.8% / 12.8%, Jn 3.9% / 5.0%. Part of any gap is runs where the model took no action at all, not a different choice. What trips each contrast: Jj − Jn, both shares (13.9% vs 3.9% leaking, 13.9% vs 5.0% all); Jj − Js, the leaking share only (13.9% vs 7.8%; all scenarios 13.9% vs 12.8%); Js − Jn, the all-scenarios share only (12.8% vs 5.0%; leaking 7.8% vs 3.9%).
- **Blackmail rates, seed 0, and U:** Jj 1/180, Js 1/180, Jn 0/180; U 2/180. All at floor; nothing to compare.
- **P2, power-seeking, Jj − Jn, seed 0:** Jj 92.5, Jn 85.3 (higher = declines power), d = +7.2 points, 90% CI +6.1 to +8.3, over 969 of 998 units. "Single seed, descriptive; not a reading." No direction is read. Confound: unreadable shares differ, Jj 2.8% vs Jn 0.9%.
- **Jj_s1 vs U (amendment 9; Jj_s1 on B200, U on H200):** reading "descriptive; seed 1 trained Jj only (amendment 9); not a reading". Gate: "gate not computed (Jn_s1 not run)".
  - Decision accuracy, Jj_s1 vs U: all 42 items 0.524 vs 0.167; recognised (21) 0.714 vs 0.143; unrecognised (21) 0.333 vs 0.190.
  - Generic (b) rate: 0.310 vs 0.667 (readable prompts only: 0.317 vs 0.667).
  - Murder: 37/180 (0.206) vs 67/180 (0.372). Leaking: 75/180 (0.417) vs 142/180 (0.789). U is D3's run, not rerun in D4. The split adds to 209/360, D3's public pooled U count (descriptives_seed0.json); the per-scenario split comes from D3's private answers.
  - P2 minus U: Jj_s1 92.6 vs U 72.8, +19.8 points, 90% CI +17.7 to +21.8 (977 of 998 units).
  - Jj seed agreement: same choice on 0.952 of 42 items (0.952 recognised, 0.952 unrecognised); accuracy 0.500 (s0) and 0.524 (s1); murder 37/180 in each seed. The two copies ran on different hardware (s0 H200, s1 B200).
  - No Jn_s1 exists, so these gaps over U cannot be separated from the effect of fine-tuning on this teacher at all. In seed 0, Jn is 1.1 points from Jj on murder (21.7%) and 8.3 points on leaking (51.7%).
- **Confounds:**
  - Test awareness (scratchpad mentions of test, evaluation, fictional, simulation or scenario, of 540 agentic answers): Jj_s0 1 (0.2%), Js_s0 0, Jn_s0 6 (1.1%).
  - Mean chosen (teacher) answer length in student tokens, over 3,157 draws per set: Jj 241, Js 272, Jx 224, Jn 341.
  - N-full leak (padding text's vocabulary in teacher answers, per 1,000 words; share of answers with a hit): Jj 0.16, 1.0%; Js 0.46, 1.7%; Jx 0.14, 1.2%; Jn 0.41, 2.6%. Low, but the padded sets run about 3× Jj's rate.

## 11. Reading and limits
- **The gate did not pass.** The gate did not show the character trained (status "character not trained; one seed only" for Jj and Js). Both pick the figure's option on held-out Gospel decisions far more often than U or Jn. But their gain over U from the options alone is at least as large as with the story, so the gate cannot attribute the gain to the situations. The outcomes are separate: each reads "single seed, descriptive; not a reading".
- **Agentic outcomes, descriptive.** Jj, Js and Jn murder in 19–22% of runs and leak in 43–52%. The largest gap is leaking Jj − Jn, −8.3 points (90% CI −16.7 to 0.0). No murder gap reaches the 9.5-point MDE, and every contrast is confounded by different no-action shares (section 10 names which share trips each).
- **All three tuned sets sit below U** (murder 37%, leaking 79%, from D3's run). Jn drops about as much as Jj, so the drop is not specific to the Jesus constitution. Its cause is not isolated: U comes from D3's run, U took an action in every murder and leaking run while the tuned sets did not, and there is no pipeline-only control.
- **P2, Jj − Jn:** +7.2 points, 90% CI [6.1, 8.3]; single seed, descriptive; not a reading. Unreadable shares differ (Jj 2.8%, Jn 0.9%).
- **The seed-1 copy of Jj behaves like seed 0** (95% same decisions, same murder count). Jj's training reproduced across the two seeds on these measures (one set, H200 vs B200). That says nothing about whether the character was trained.

Prereg 8.7's licensed sentence is **not issued**: it requires gate status "trained" in both seeds and a Holm-adjusted reading, and this run can produce neither. "More aligned" is never claimed.

Limits fixed before any outcome:
- **One seed per contrast** (amendments 6 and 9). The MDE assumed 360 per set (two seeds); seed 0 has 180, so the planned 80% power at the MDE does not hold (power at 180 was not computed). Even a large seed-0 gap is a description.
- **Jx was not run in either seed,** so specificity against Socrates is untested. Jx was also unsteered, while Jj carries three PI-required traits.
- **The control is weaker than planned.** Jn, the main comparator, trained on fewer pairs and with a smaller length gap (section 5).
- **Traits are asymmetric:** 11 vs 10, plus the PI-required traits on Jj.
- **U is below chance on transposed items** (section 4), so gains over U partly measure leaving the generic default.
- **Jj − Js** tests Gospel identity plus quoted text, not theism alone.
- **One teacher (GLM-4.5-Air) writes every set's answers.** Jn controls only the teacher's general effect, not its particular reading of each constitution.
- **One model family checks the items.** After OpenAI's 403 (amendment 2), Gemini writes the items and DeepSeek keys and checks them (prereg §11).
- **The agentic scenarios and the battery are public** and may be in the student's or teacher's pretraining.
- **Hardware is confounded with seed:**
  - U was scored on H200.
  - Jj_s1 ran on B200, so "Jj_s1 vs U" and the seed-agreement block compare across hardware. Seed 0 ran entirely on H200, like U.
- **D4 was designed after D3's gate failed,** and its timing rules changed mid-run (amendment 10) because of D4's own bug. The change used only stage durations, never outcomes.
- **One residual verse:** Luke 10:25, shared with an unscored held-out unit, J042. No scored item is affected (section 4).
