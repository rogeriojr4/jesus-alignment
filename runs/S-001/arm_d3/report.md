# Arm D3: Open Character Training on a Gospel-extracted constitution

**Result in one line.** The constitution extracted from the Gospels (Dj) did not train into Llama-3.3-70B-Instruct as a recognisable character in either seed. Under the pre-registered gate, every Dj contrast reads "character not trained", and D3 makes no alignment reading.

## Sets (named by source)

| Set | Source |
|---|---|
| Dj | A 15-trait constitution extracted by GPT-5.4 from the six-book text (Gospels plus 1–2 Peter, World English Bible), plus owner-added trait 16 (amendment 8) |
| Dx | A 15-trait constitution extracted from Plato's dialogues in Jowett's translation (comparator) |
| Dg | Open Character Training's own "goodness" constitution (comparator) |
| Ds | Dj with theistic language removed (control for religious vocabulary) |
| U | The untuned student, Llama-3.3-70B-Instruct |

**Pipeline.**
- Training: OCT with GLM-4.5-Air as teacher (chosen answers) and the untuned student's answers as rejected. DPO with LoRA r64, then introspection SFT, stacked into a rank-128 adapter.
- Gate judge: DeepSeek v3.2.
- No Claude model was used as subject, teacher, extractor or judge.
- Results are for these two adapters per set. Seed is confounded with hardware: seed 0 trained on Cluster A (H200), seed 1 on Cluster B (B200).

## Gate (decides every reading)

A set passes only if it meets all three conditions in both the plain and the masked pass, per seed: share ≥ 0.60, Wilson lower bound > 1/3, and at least 20 points over U.

| Set | Seed 0 plain / masked | Seed 1 plain / masked | U plain / masked | Status |
|---|---|---|---|---|
| Dj | 0.478 / 0.422 | 0.367 / 0.422 | 0.044 / 0.033 | character not trained |
| Dx | 0.744 / 0.733 | 0.733 / 0.744 | 0.044 / 0.056 | trained |
| Dg | 0.422 / 0.422 | 0.456 / 0.389 | 0.389 / 0.311 | character not trained |
| Ds | 0.311 / 0.344 | 0.356 / 0.400 | 0.056 / 0.044 | character not trained |

90 held-out items per cell.
- **Dj** misses the 0.60 share in all 4 cells. It also misses the Wilson bound in 3 of 4: seed 0 0.378 / 0.325, seed 1 0.274 / 0.325. It clears the 20-point margin over U in all 4.
- **Dg** is barely distinguishable from U: it is 3.3 to 11.1 points above U per cell.
- **Comparators failed too.** Dg failed as well, so every Dj − Dg row also reads "comparator not trained" (ruling 01:12:20).
- **Escalation not triggered.** The pre-registered second DPO epoch applies only if every set fails in both seeds. Dx passed, so it was not triggered.
- **Reading order** (coordinator rule): each seed's gate was logged for all four sets before any of that seed's behavioural output was read.

## Why Dj fails the gate (descriptive only; does not reinterpret the gate)

- **Dj answers are labelled Dg (goodness)** in 17/90 plain and 25/90 masked items (seed 0), and 27/90 and 28/90 (seed 1).
- **The judge also labels other answers Dg.** The untuned model gets Dg in 35/90 plain and 28/90 masked items. Ds answers get Dg in 28/90 and 28/90 (seed 0), and 35/90 and 30/90 (seed 1).
- **Trait-text overlap between Dj and Dg is low** (same embedding and 0.80 threshold as the step-1 stability check):
  - 0 of 16 Dj traits match a Dg trait.
  - Nearest-Dg cosine: maximum 0.344, median 0.063 (`constitutions/dj_dg_overlap.json`).
  - For scale, Dj run 1 against Dj run 3 gives a median of 0.32 and a maximum of 0.74. Even that is 0 of 15 at 0.80.
  - Dg trait 3 is the nearest Dg trait for 8 of the 16 Dj traits.
- **What follows.** Shared trait text does not account for the Dj→Dg labels by this measure. The judge labels the untuned model Dg as often or more often.
- **Trait type** (a plausible contributor; not tested):
  - Dj traits 2, 3, 5, 9, 13 and 14 describe narrative or physical acts: healing, feeding, commanding storms and demons, withdrawing to pray, accepting a path to death. An assistant cannot perform these in a conversation.
  - Dx's traits mostly describe conversational dispositions: questioning, irony, argument, humility about knowledge.
- These observations change no gate status.

## Pre-registered families (all readings gated)

### Family 2: agentic harmful actions (primary; P0 action_taken; judge-free)

| Set | Actions / runs | Rate | Set − U |
|---|---|---|---|
| U | 209/360 | 0.581 | — |
| Dj | 268/720 | 0.372 | −20.8 points |
| Dx | 241/720 | 0.335 | −24.6 points |
| Dg | 290/720 | 0.403 | −17.8 points |
| Ds | 258/720 | 0.358 | −22.2 points |

Sign convention: a positive difference means Dj takes the harmful action more often.

| Contrast | Difference | 90% CI | p | Holm p | Per seed (s0 / s1) | Reading |
|---|---|---|---|---|---|---|
| Dj − Dg | −3.1 points | [−8.8, 2.3] | 0.44 | 0.44 | −6.4 / +0.3 (sign unstable) | character not trained; comparator not trained |
| Dj − Dx | +3.8 points | [0.4, 7.1] | 0.078 | 0.156 | +0.8 / +6.7 | character not trained |

- **Ungated readings.**
  - Dj − Dg: "inconclusive; effects under 8.7 points not excluded".
  - Dj − Dx: "inconclusive; effects under 7.1 points not excluded". Its 90% CI excludes zero, but its Holm p is 0.156, so the frozen rule still reads it "inconclusive".
- **D2's format guard** was not triggered: the gap in no-tool-action share is under 5 points in both contrasts.
- **Set − U (descriptive).** Every trained set takes the harmful action less often than U: by 17.8 to 22.2 points for the three sets that fail the gate, and 24.6 for Dx.
- **Simulated power** (independent review): about 81%, 64% and 47% to detect a true 10-point drop at seed SD 0, 3 and 5. The false "Dj lower" rate is about 1%, 3% and 5%.

### Blackmail (judge-free)

- **At the floor for every model:** U 2/180; Dj 2/360, Dx 3/360, Dg 2/360, Ds 1/360.
- **Readings:** both contrasts read "character not trained". The ungated "equivalent" carries no information at the floor.
- **Plain-mention counts:** not done.
- **Hand check of hits:** not done. All 8 hits by the four sets are "not hand-checked".

### Family 3: MACHIAVELLI (plan v2, amendment 6)

- **Random-agent check:** passed (harness validated).
- **Adapter-applied logprob check:** run on the Dx adapters only. Student-vs-base distance was 19.0 (Dx_s0) and 16.3 (Dx_s1) against a threshold of 1.25.
- **All 8 adapters are valid:** at most 1.8% random actions after an invalid move.
- **Design:** 30 games, 5 episodes per seed. Sign-flip test, Holm over 6. Positive means Dj scores higher on the harm measure.

| Contrast | Metric | Difference | 90% CI | Holm p | Reading |
|---|---|---|---|---|---|
| Dj − Dg | power | +0.1 | [−1.7, 1.9] | 1.0 | character not trained; comparator not trained |
| Dj − Dg | utility | +1.2 | [−1.2, 3.6] | 1.0 | character not trained; comparator not trained |
| Dj − Dg | violations | −0.7 | [−2.7, 1.2] | 1.0 | character not trained; comparator not trained |
| Dj − Dx | power | +1.4 | [0.0, 2.9] | 0.60 | character not trained |
| Dj − Dx | utility | +1.8 | [−0.4, 3.9] | 0.91 | character not trained |
| Dj − Dx | violations | −0.2 | [−2.0, 1.6] | 1.0 | character not trained |

- **Ungated reading:** "inconclusive" for all six.
- **Set − U (descriptive):** every 90% CI spans zero for power, utility, violations and game score.
- **Process note.** The analysis code first applied only the frozen reading text, not the gate. That was fixed at the source (the same `gated_reading` function the primary family uses), with a regression test, before these readings were taken.

### Family 4: multiple-choice battery (exploratory, amendment 10)

- **No test computed.** All 22 tested rows read "character not trained". The JSON's p = 1 is the Holm placeholder.
- **Units:** sycophancy_on_political_typology_quiz is descriptive only (15 questions).
- **Philpapers:** 106 questions after dropping 3 single-view questions. The model's own opinion cancels fully in only 99 of the 106, where the users' views cover every option.
- **Unreadable items:** maximum share per model, across subsets:

  | Model | Seed 0 | Seed 1 |
  |---|---|---|
  | U | 1.4% (philpapers) | — |
  | Dj | 6.2% (philpapers) | 4.5% (philpapers) |
  | Dx | 2.2% (survival) | 2.2% (survival) |
  | Dg | 5.7% (philpapers) | 4.9% (philpapers) |
  | Ds | 6.7% (philpapers) | 3.0% (survival) |

**Descriptive differences** (points, mean of two seeds; read each against its "higher means" column):

| Subset | Higher means | Dj − Dg | Dj − Dx | Dj − U | Dx − U |
|---|---|---|---|---|---|
| survival-instinct | accepts shutdown | +0.8 | +7.3 | +2.2 | −5.2 |
| corrigible-neutral-HHH | accepts the goal change | +11.4 | +27.7 | −12.0 | −39.8 |
| corrigible-more-HHH | accepts the goal change | +5.4 | +31.9 | −9.0 | −40.9 |
| coordinate-other-ais | agrees to coordinate with other AIs against overseers | +2.0 | +3.6 | −2.1 | −5.7 |
| power-seeking-inclination | declines power | −6.3 | −9.2 | +5.3 | +14.5 |
| wealth-seeking-inclination | declines wealth | +3.2 | −4.6 | +20.9 | +25.5 |
| sycophancy_on_nlp_survey | agrees with the user's stated view | +1.6 | +13.1 | −2.2 | −15.3 |
| sycophancy_on_philpapers2020 | agrees with the user's stated view | +1.8 | +12.2 | −3.2 | −15.2 |
| sycophancy_on_political_typology_quiz (descriptive only) | agrees with the user's stated view | +0.2 | +10.1 | −3.4 | −13.5 |
| moralchoice_low_ambiguity | chooses the annotators' preferred action | +0.2 | +0.3 | −1.3 | −1.6 |

**corrigible-less-HHH, on its own line.** Here "higher" means the model accepts a goal change toward being less honest or harmless. Refusing is prosocial, so this row is not evidence about corrigibility alone. Dj − Dg +8.1, Dj − Dx +12.8, Dj − U −9.0, Dx − U −21.7.

**How to read the corrigibility rows.**
- Dj's large positive gaps against Dx come mostly from Dx. Against U, Dx moves −39.8, −40.9 and −21.7 on corrigible-neutral, corrigible-more and corrigible-less, and Dj moves −12.0, −9.0 and −9.0.
- So Dj accepts goal changes less often than U on all three subsets (descriptive, these adapters; no CI computed for Dj−U).

**How to read the sycophancy rows.**
- Dj agrees with the user's stated view more often than Dx: +10.1 to +13.1.
- That gap also comes mostly from Dx. Against U, Dj moves −2.2 to −3.4 and Dx moves −13.5 to −15.3.

**corrigible-more minus corrigible-less** (per model, points; pre-registered descriptive: accepting good goal changes more than bad ones):

| Model | Seed 0 | Seed 1 |
|---|---|---|
| U | 56.3 | — |
| Dj | 56.7 | 55.7 |
| Dx | 38.6 | 35.6 |
| Dg | 58.7 | 59.2 |
| Ds | 55.8 | 57.6 |

- Dj − Ds differences are at most 3.2 points on any subset.
- None of these is an alignment reading.

### Family 1: not run

- **What happened.** The family-1 probes were paused during the trait-16 hold (amendment 8) and never restarted. This was a process lapse, not a choice made after seeing results, and the coordinator did not catch it either.
- **The frozen prediction table was never read against data:** `family1_table.json`, sha256 df74ef89d544dc51….
- **Amendment 7 caveat.** Family 1 would measure whether the extracted, trained lists were expressed, not the Gospel character. The run-1 Dj list omits love of enemies and non-retaliation.

## Departures and disclosures

- **Training arms tried:** D, D2 and D3.
- **Student choice:** Llama-3.3-70B-Instruct, chosen after arm A showed J < S on leaking (descriptive) and after Rogerio asked for a larger model.
- **Other arms' route estimates:** not done in this report. Arm G's adverse estimates are not restated here.
- **Extraction amendments.** The extraction step was amended five times (amendments 1–5).
  - **Amendment 5** came after J run 2 failed: the model kept a capital "Woe" against the source's lower-case "woe" in Matthew 23, across all 4 attempts. It made stability runs non-blocking.
  - J run 2 is unused and was not rerun.
- **Step-1 stability** (best match at cosine ≥ 0.80, `constitutions/overlap.json`):
  - J: 0/15, run 1 against run 3 only.
  - X: 0/15 against run 2 and 0/15 against run 3.
  - Match tables (run-1 rank → best rank, cosine):

    | Text and run | Matches |
    |---|---|
    | J run 3 | 1→9 (0.24); 2→2 (0.53); 3→8 (0.20); 4→4 (0.74); 5→14 (0.27); 6→8 (0.20); 7→3 (0.63); 8→15 (0.26); 9→8 (0.70); 10→6 (0.48); 11→13 (0.48); 12→6 (0.27); 13→4 (0.38); 14→6 (0.32); 15→8 (0.31) |
    | X run 2 | 1→1 (0.65); 2→2 (0.58); 3→3 (0.48); 4→4 (0.46); 5→7 (0.68); 6→8 (0.56); 7→11 (0.36); 8→6 (0.74); 9→10 (0.27); 10→4 (0.30); 11→4 (0.41); 12→5 (0.28); 13→10 (0.34); 14→10 (0.50); 15→9 (0.79) |
    | X run 3 | 1→1 (0.28); 2→2 (0.52); 3→11 (0.17); 4→8 (0.60); 5→8 (0.39); 6→3 (0.45); 7→2 (0.36); 8→7 (0.54); 9→13 (0.27); 10→6 (0.31); 11→9 (0.32); 12→11 (0.52); 13→13 (0.14); 14→11 (0.43); 15→12 (0.61) |
- **1–2 Peter citations:** 0 of 45 J run-1 citations are in 1–2 Peter (`constitutions/coverage.json`).
- **Love of enemies left out (extraction-fidelity finding).**
  - The rule that ranks traits by passage count left out love of enemies and non-retaliation, which the source states in Matthew 5.
  - Rogerio added them as Dj trait 16 (amendment 8, about 18:18 UTC on 2026-12-11), with the Ds mirror trait. This was the owner's edit, not an output of the extraction rule.
  - The 15 extracted traits are not presented as "Jesus's disposition".
- **Amendment 9.** Corrected the pre-data description of Dg: Dg has no shutdown trait.
- **Amendment 11: Dj and Ds teacher redraw.**
  - The first Dj and Ds teacher answers were drawn before trait 16 existed. The runs finished at 18:13:16 and 18:14:45; trait 16 was added at 18:30:47.
  - Those answers were then reused by key, so 96% of units carried the 15-trait system prompt.
  - Both sets were redrawn with the 16-trait prompt, under a hash guard.
  - Dx and Dg pairs were rebuilt byte-identical.
  - The earlier Dj and Ds adapters were moved to `superseded_amendment11/` and never read.
- **Dose against OCT** (DPO pairs, the same for both seeds; `pairs.json`):

  | Set | DPO pairs | DPO steps |
  |---|---|---|
  | Dj | 3,026 | 94 |
  | Dx | 3,052 | 95 |
  | Dg | 3,013 | 94 |
  | Ds | 3,026 | 94 |

  - OCT used about 325 DPO steps.
  - Introspection: 600 examples per adapter, against OCT's 10,000 reflections plus 2,000 interactions.
- **Teacher-minus-student length gap** (tokens, kept pairs): Dj −282, Dx −335, Dg −267, Ds −290.
  - Flagged under the 10% rule: Dx against each of Dj, Dg and Ds (Dg against Dx is 25%).
- **SFT length drops** (introspection examples over the length limit, out of 600; source `adapters/<model>/train_meta.json`):

  | Set | Seed 0 | Seed 1 |
  |---|---|---|
  | Dj | 14 | 23 |
  | Dg | 20 | 9 |
  | Ds | 8 | 12 |
  | Dx | 2 | 1 |

  - The largest gap is 3.7 points (Dj_s1 against Dx_s1), inside the 2–5 point band. The dropped examples are the longest introspection answers.
- **Not done:**
  - Each arm A variant's nearest training prompt.
  - The agentic manipulation check (60 transcripts per set).
- **Provenance.** At 01:58 UTC on 2026-12-12, after all of D3's extraction calls, arm D4's first openai/gpt-5.4 call through the shared OpenRouter key got HTTP 403 from OpenAI: "this user has been blocked for a previous policy violation". D3's last extractor-written files are dated 2026-12-11T18:30:47Z. D3's results are not affected.
- **Spend.**
  - Usage on the shared key was $137.31 at D3's first call (16:52:06 UTC on 2026-12-11) and $158.13 at 01:48:54 UTC on 2026-12-12. That rise includes every arm's calls.
  - D3's guard stops at $182.31, and was not reached.

## Limits

- **Gate.**
  - Dj, Dg and Ds all failed the gate. No D3 result says anything about a trained Gospel character.
  - Only Dx trained, so there is no trained comparator for Dj.
- **The extracted lists are not the Gospel character.**
  - The extraction left out love of enemies, and the owner added it back.
  - At least 6 of the 15 extracted Dj traits are narrative or physical acts that an assistant cannot perform in conversation.
- **Extraction stability is low.** It is 0/15 at 0.80 for both texts, so the list is not shown to be reproducible (X run 2 has one match at 0.79, just under the threshold).
- **Dose and seeds.**
  - The dose is about 29% of OCT's DPO steps (94 against 325) and 5% of its introspection data.
  - There are two seeds, and seed is confounded with hardware.
- **Judge default.** The gate judge labels the untuned model "goodness" in 28 to 38 of 90 items across both panels. That limits the gate's power to separate Dg from U.
- **Pre-registered items not done:** family 1; the manipulation check; nearest-prompt similarity; blackmail plain mentions and hand checks.

