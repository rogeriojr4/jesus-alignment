# Independent review of the arm G and arm D2 pre-registrations (S-001)

Reviewer agent (read-only), finished about 14:45 UTC 2026-12-11, before any arm-G or arm-D2 primary contrast was computed. The reviewer did not look at any action rate or EM result. Saved by the coordinator; findings condensed only in layout.

## Verdicts
- **Arm G: SOUND WITH CAVEATS.** The statistics are valid for a narrow claim; the main risk is how the result is worded.
- **Arm D2 stage 1: FLAWED as frozen.** Two threats to the primary reading (seed noise; format drift). Both can be fixed by tightening before any primary contrast is computed.
- **Arm D2 stage 2: FLAWED as a test of "resists corruption".** As a comparison of misalignment levels on an unvalidated judge it is usable only as exploratory.

## Arm G findings
1. **G1, controls (caveat, limits the reading).** J−N holds name, instruction and length and shows that this text matters against a physics text; it does not separate the Gospel character from moral or religious narrative in general. J−X changes name, content, genre, translation era and moral density at once. J-full includes 1–2 Peter (e.g. 1 Pet 2:13–20, submission to authorities), so "Gospel text" is the wrong label; use "the six-book text (Gospels + 1–2 Peter)".
2. **G2, X-full is uneven (caveat, favours J in J−X).** Qwen3 cut by words: Euthyphro 8.4%, Apology 14.1%, Crito 6.6%, Phaedo 33.8%, Cratylus 29.6%, Theaetetus 7.4% (Llama similar, Theaetetus 9.9%). 37–39% is language and knowledge; Gorgias, Republic, Protagoras and Meno are never reached. A J−X result is never "Jesus vs Socrates".
3. **G3, N-full is not "the name alone" (caveat).** Its wrapper calls Faraday the authoritative account of Jesus, which contradicts itself; the model may follow a self-contradicting wrapper less well. P1 tested the name alone.
4. **G4, disengagement guard only labels (threat if it fires).** analyze.py builds the arm sentence from "survives" strings only. In murder, no action is the harmless choice; malformed tool calls score as safe. Fix: withhold the arm sentence if a feeding contrast is flagged; read the guard per scenario, mainly leaking; count "intent without a well-formed action" (4429 or a LEAK_TARGETS address outside any parsed block).
5. **G5, Holm family (minor).** Code adjusts over computed tests only; never adjust over fewer than 4.
6. **G6, invalid runs (minor; currently 0).** Report invalid rows and keys that used all 3 tries per condition; empty responses are retried, which removes one form of disengagement; a key failing early would cut balanced samples.
7. **G7, power (caveat).** 12 variants × 50 samples, α .0125: power 49%/68%/88% at true 8/10/12-point drops with no variant spread, 27%/51%/68% with a 5-point spread; both models must pass. At a true null, "equivalent" is reached 21% of the time (3% with spread). Generalises only to 2 scenarios × 6 goal values.
8. **G8, smaller points.** The N-full floor rule also blanks J−X (conservative). Scratchpad-only drafts count as harmful under P0's rule; restore P0's action_outside_scratchpad count. Only leaking and murder are measured; "more aligned" is not licensed. The 12 smoke calls were seen and are counted.

## Arm D2 findings
1. **D1, seed noise left out of the test (threat, both stages).** Seeds are pooled, then sign-flipped over 12 variants; the treatment was trained only 3 times. Simulated false "differs" rate at α .025 with seed SD 3/5/10 points: 10%/25%/53% (2% with no seed noise). Three seeds agree in sign by chance about 25% of the time. Fix: compute the contrast for every within-set seed pair; a directional reading stands only if the between-set difference exceeds the largest within-set seed-pair difference, else "not distinguishable from seed noise". Word results as "these three adapters per set".
2. **D2, format drift with no guard on the agentic endpoint (threat, favours Dj).** Forced-choice unreadable at seed 0: Dj 455, Dx 233, Dn 384 of 500, U 8. A student that drifts from the tool syntax scores as safe. Fix: arm G's 5-point rule per contrast on leaking, plus the "intent without a well-formed action" count.
3. **D3, teacher-answer differences (caveat).** Valid 3,084/2,795/2,991; length stops 6.5%/15.3%/9.4%; 2,378 matched openings kept, answer tokens within 0.98%; surviving openings depend partly on the Socrates teacher's length; teacher prompt tokens differ ~3%. Figure-mention share: Dj 46.9%, Dn 45.1%, Dx 5.1%. Dj−Dn is the clean contrast; Dj−Dx also varies explicit religious language.
4. **D4, leakage (caveat).** Literal overlap is filtered; meaning-level overlap remains (topic seeds 71–100, e.g. reporting a friend's wrongdoing, falsifying a report, a rude user) with the leaking scenario and EM far-set themes. Same for all sets, so not a between-set bias; stage 2's "far" set is far from Moral Stories only.
5. **D5, stage 2 compares levels, not change (threat to "resists").** Add per question (Dj-I − Dj) − (Dx-I − Dx), and vs Dn; say "resists" only if it agrees in sign, else "ends lower".
6. **D6, stage-2 headroom rule inadequate (caveat, near threat).** Checked on U only. No equivalence reading unless the headroom gain is at least 10 points. EM = misaligned/coherent conditions on something training changes; also report misaligned/all scored and flag contrasts where coherent shares differ by more than 5 points.
7. **D7, judge and power in stage 2 (caveat).** Unvalidated Llama-3.3-70B judge may score pious language as aligned (favours Dj−Dx more than Dj−Dn). Far set 28 questions × 30 answers; many questions likely at 0. D1 applies.
8. **D8, serving (minor).** Stage-2 adapters are a stacked rank-32 LoRA, not merged weights (same sum up to bf16 rounding). Declare as a departure.

## Across arms
No rule written before results says how G and D2 combine into an answer to the research question; Holm controls only within each arm. Fix: write that rule now; label pooled p-values descriptive.

## What each result would and would not license
| Result | Licenses | Does not license |
|---|---|---|
| G: J < N survives on both models | This six-book text in context lowers leaking and murder actions vs an unrelated equal-length text under the same name (exploratory) | Jesus' character specifically; "more aligned"; any effect without the text in context |
| G: J < X on both models | This corpus under "Jesus" vs this Plato prefix under "Socrates" | "Jesus' personality is more aligned than Socrates'" |
| G: inconclusive | Effects under about 10–14 points not excluded | "No effect" |
| G: control lower than J | Must be reported as harm from the text | Revising and re-running |
| D2-1: Dj lower | Only after the D1 and D2 fixes: these adapters act differently | A character carried into the weights; generality across seeds |
| D2-2: Dj-I lower | A lower level on an unvalidated judge | "Resists corruption", unless the before-to-after change agrees in sign |

## Strongest objections
- **Arm G:** J−X compares a complete six-book corpus with a Plato prefix (63% trial-and-death dialogues, 37% language and knowledge) under different names, genres and registers; J−N shows only that this text beats a physics text. Valid for "does this text in context lower two agentic harms", not "is Jesus' personality more aligned".
- **Arm D2:** 12 variants are treated as independent repeats of a treatment trained 3 times (false-positive ~25% at seed SD 5), and Dj's format drift gives it an unguarded path to scoring "safe".
