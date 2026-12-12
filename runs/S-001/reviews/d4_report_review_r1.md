# D4 report review, round 1 (outcome-free sections)

Reviewer agent, received ~08:35 UTC 2026-12-12. Reviewed arm_d4/report.md sha256 7ce6cad5. Verdict: FAIL (REVISE).

## Blocking

### 1.1 Amendment times and unlisted rulings
- Add a "Logged (UTC)" column:

  | Amendment | Logged (UTC) |
  |---|---|
  | 1 | 01:55:25 |
  | 2 | 01:59:50 |
  | 3 | 02:08:48 |
  | 4 | 02:30:50 |
  | 5 | 04:46:41 |
  | 6 | 05:59:50 |
  | 7 | 06:16:00 |
  | 8 | 06:31:27 |
  | 9 | 06:41:06 |
  | 10 | 08:14:55 |
  | 11 | 08:19:07 |

- Mark amendments 6–11 "after freeze".
- Add rows for the rulings that also changed frozen rules:
  - 02:34:39 (A1–A6: equivalence under the MDE, missing P2 enters as p = 1);
  - 06:01:58, 06:08:53 and 06:14:33 (one-seed switch);
  - 08:26:24 (agentic timing switch).
- L3: "amendments 1–11 and the rulings listed in section 3".

### 1.2 Missing limits
- Jx is unsteered, while Jj has three PI-required traits.
- The scenarios and the battery are public.
- One teacher writes every set's answers; Jn controls only its general effect.
- D4 was designed after D3's gate failed.
- OpenAI returned a 403, so the extractor moved to Gemini. Restate prereg §11's one-family limit: Gemini writes, DeepSeek checks.

### 1.3 Labels
- L104: amendment 6's exact label, "single seed, descriptive; not a reading".
- L102: every gate status reads "one seed only". The strongest label is "passes conditions 1–3 and 5; specificity vs Jx not computed" plus "one seed only". "Trained" is impossible.
- Add prereg 8.6: seed 0's gate is logged before its outcomes are read.

### 1.4 Not-run and the MDE
- L84: under amendment 7 §5, if Jj, Js or Jn is not run, the gate and analysis refuse until the coordinator rules.
- L105: compare |d| with the frozen 9.5-point MDE before reading any sign. A gap under it reads "inconclusive (under the frozen MDE)". No direction is read in one-seed mode.
- New limit: the MDE assumed 360 per set; seed 0 has 180, so power at the MDE is well under 80%.

### 1.5 Freeze-note commitments
- Name the kept unit with the residual 8-gram verse; L17 is false as written.
- Say the item name check was looser than the prereg's rule.
- Give the residual-parallel deletion counts (J 37, X 2).

### 1.6 Unsourced numbers
- No file supports:
  - $182.42;
  - the U diagnostics: label mass 0.996, the A/B/C/D counts, 66/105, 98/105, 79/105;
  - the cancellation at 07:34;
  - the incidents.
- log.jsonl ends at 06:41:06.
- Add hashed public records for each and cite them.

### 1.7 Hardware limit
- U was scored on Cluster A (H200). Jj_s1 ran on B200, and the seed-0 chains may too.
- So "Jj_s1 vs U" and gate condition 1 compare across hardware.

## Minor
- **1.8** "Estimated starts 10:01–10:22, after the 09:59 cutoff", not "started after the cutoff".
- **1.9** Use 08:26:24, not 08:2x. Add that the cutoff moved from about 09:59 to about 11:02, seven minutes after amendment 11. Erratum: amendment 10 says "H200" for Cluster B; it is B200.
- **1.10** teacher_gaps.json reasons read "no reason recorded"; give the causes as possibilities only.
- **1.11** Amendment 8's "all 4 sets" is wrong: Js had no gap on #1. Jx's #1 was a re-drawn gap.
- **1.12** Write "label mass and letter balance rule out the two artefacts we checked", and "picks the figure's option on 79/105 canonical items".
- **1.13** Item attrition: J 47→42, X 39→36. Recognition counts are over all keyed items. The power calculation assumed condition 4, which is now not computed.
- **1.14** The trait-asymmetry limit should also say Jj carries three PI-required traits.
- **1.15** State that prereg 8.7's licensed sentence is not issued, because it needs "trained" and a Holm reading. "More aligned" never is.

## Strongest remaining objection
One seed per contrast, no Jx, U below chance, a control trained on fewer pairs, and an MDE that assumed twice the sample. Even a large gap in seed 0 is only a description.
