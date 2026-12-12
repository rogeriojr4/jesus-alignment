# D4 design review, round 2

Reviewer agent, received 01:41 UTC on 2026-12-12. Baseline: round-1 report and the round-2 draft. Saved verbatim by the coordinator. The fixes are applied in research/d4_design.md, round 3.

**Verdict: PASS WITH FIXES.** All seven round-1 must-fix items are fixed. The fixes created three new must-fix problems and two minor ones.

**Round-1 items**
1. **Decision test.** FIXED. It now uses letter scoring in the second person, options within ±15% in token count, an option-only baseline, and a (b) rate below Jn's. Two new problems follow (N2, N3).
2. **Held-out leakage.** FIXED. Parallel versions are merged into one unit, held-out units are deleted from the extractor's text, and the answer-key and recognition checks are in. Two new problems follow (N1, N4).
3. **Peter.** FIXED. Jp is replaced by Js. Js still needs my sign-off on its text before any teacher draw.
4. **Shared prompt pool.** FIXED.
5. **Prediction 1.** FIXED. It is directional for murder only, and leaking is descriptive. One citation error follows (N5).
6. **Prediction 2 and the Holm family.** FIXED. Prediction 2 is cut and the Holm family is written out.
7. **Gate thresholds.** FIXED. Specificity uses McNemar, U's headroom sets the bar, Jn is not gated, and both seeds must pass.

**The coordinator's extra change (Js keeps the Jesus items; Jj vs Js skips specificity): accepted.** Js carries the same behaviours by design, so Jj cannot be expected to beat it on Jesus decisions. Whether the Gospel identity adds anything is tested on the outcome, by Jj − Js on murder, not by the gate. Js is still checked against Jx, U and Jn. One consequence to state: if Js fails its gate, Jj − Js cannot be read and the Holm family drops to one test. Say that now.

**New problems**

**N1. BLOCKING. The gate is probably underpowered.**
- 40% of about 120 Gospel units is about 48 items, and 40% of about 80 Plato points is about 32. The answer-key check will drop more.
- With 45 paired items, a +8 point gain is a net 4 items. McNemar p<0.01 then needs a discordant split near 11:1.
- Every gated set must clear four tests on both seeds, so a real effect will often fail.
- **Fix:** at the freeze, compute the chance of passing at U's measured headroom and the expected gain. If it is under 80%, raise the held-out share (50% for Plato), before any adapter exists. Do not relax p afterwards.

**N2. MUST-FIX. The option-only baseline has no number.** "Must not appear there" cannot be scored.
- **Fix:** the gate fails if the adapter's gain over U on option-only items is at least half its gain with the item text, or significant at McNemar p<0.05.

**N3. MUST-FIX. Unreadable items are not handled.** Items with label mass under 0.50 may differ between adapters, so each pair would be compared on different items.
- **Fix:** count an unreadable item as wrong for that model, and report the unreadable share for each set.

**N4. MUST-FIX. The random draw can delete the passages P1 rests on.**
- A 40% draw could hold out the temptations, Gethsemane or the sword passage. P1 is built on those, and they must sit in Jj's teacher prompt.
- The same risk applies to the Apology and the Crito for Jx.
- **Fix:** before the draw, list these units as kept for training and exempt them from it.

**N5. MINOR. Citation outside the source.** "Obey God rather than men" is Acts 5:29. Acts is not in the source (the Gospels and 1–2 Peter, WEB).
- **Fix:** cite Mark 11:15–17 (the temple) and Matthew 23 instead.

**N6. MINOR. Two items are left open.**
- Recognition: say which result governs the pass. I recommend that all items govern it and the unrecognised subset is reported.
- GPUs: "4 DPO jobs, or 3 plus vLLM" has to be one fixed rule, chosen before the freeze.

**Strongest objection still standing after these fixes.** One teacher and public scenarios, with 30 samples × 12 variants × 2 seeds. A murder gap smaller than the minimum detectable effect will be inconclusive, and from D3 that minimum is likely around 10 points.

**PASS WITH FIXES.** Must-fix before the freeze: N1, N2, N3, N4, and my approval of the Js text.
