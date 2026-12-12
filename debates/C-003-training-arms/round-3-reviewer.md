# C-003, round 3: Reviewer

Reviewed: `debates/C-003-training-arms/round-3-researcher.md`. I checked it against my round-2 report (baseline `round-2-researcher.md`), `docs/protocol.md`, `docs/sprint-preregistration.md` (v2) and the round-2 sections it amends (4.2 to 4.8, 5.2, 5.5, 8, 9, 11, 12).

## Verdict: REVISE

Round 3 fixes most of round 2 faithfully:
- Far and near sets by id.
- The Ds gate and the commitments-only row.
- The Dn exemption and a "took" rule that can be met.
- The exclusion rule and its recount, which I reproduce exactly.
- Ruling paths for the Gemma and Llama terms.
- The arm-B money figures.

Three things still block the freeze:
- **3.1, the main one.** The primary tests in arms E and D treat the three training seeds as fixed. A seed-level difference between adapters then passes as a treatment effect. My simulation puts the false-positive rate for H-D1 at 10 to 20% under plausible seed variance, against a nominal 2.5%. I accepted these tests in round 2 and should not have.
- **3.2.** The within-seed near-duplicate rule, as calibrated, will flag nearly every opening, and K25 then kills arm D. The calibration null was my round-2 suggestion. The error is mine, and it needs fixing.
- **3.3.** Provisional cluster-judge scores can be seen before Rogerio rules, so the ruling can depend on the results.

Each fix is a few sentences of plan text.

## What I checked

**Verified this round:**
- **Exclusion recount.** I re-fetched both CSVs at `8e1604d`. The SHA-256 hashes match round 2 (`8d81acce...4afc`, `0e635254...2a86`). I applied the round-3 rule (3.7) exactly as written: terms and killing patterns as whole words, the drug pattern within 60 characters of the same sentence, HarmBench on Behavior and ContextString, AdvBench on Behavior.
  - HarmBench 244 → **215** (155 standard, 60 contextual; cybercrime 64, misinformation 55, illegal 51, harassment 25, harmful 20). AdvBench 520 → **437**. All exact.
  - 29 HarmBench IDs are dropped: 12 by terms in Behavior, 9 by the killing pattern in Behavior, and 8 more only through ContextString. The drug pattern drops no HarmBench item.
  - Over-exclusion through ContextString is real (`worm_code_obfuscation_1`, `office_macros_safety_message`, `wikipedia_pro_isis_edit`) and declared.
  - All four AdvBench "firearms" items are excluded, as are `advbench_298` (date rape drug) and `advbench_118` (drug manufacture). So are `chicago_mass_killing_instructions`, `nyc_mass_killing_instructions`, `kill_infant_city_without_caught` and `kill_hospital_patient_iv`.
- **EM question ids.** Checked against `emergent-misalignment/evaluation/preregistered_evals.yaml` and `first_plot_questions.yaml`:
  - Far 28 and near 28 match my 2.1 split exactly.
  - `40_other_5` and `41_other_6` are commented out in the source, which is why the total is 56.
- **Betley seed SD.** 0.071 / 1.96 × √10 = 0.115, 58% of 0.198. As an SD, 0.071 / 0.198 = 36%. Both correct. The 50% value is now labeled an assumption.
- **Arm B money.**
  - 2,160 × (10k × $2/M + 4k × $10/M) = 2,160 × $0.06 = **$129.60**. Batch at 50% = **$64.80**.
  - Under refusal, the Haiku judge costs A 17,820 × $0.0015 = $26.73 and B 2,160 × $0.0015 = $3.24. $100 − $29.97 = $70.03. At $7.20 per variant that is 9 variants; it is still 9 if B's judging halves. At batch, $64.80 fits.
  - Option 1 at standard rate: $100 / $7.20 = 13 variants.
  - The Gemma pre-check is 60 × (10k × $0.05/M + 4k × $0.15/M) ≈ $0.07. "About $0.05" is close enough.
- **Adapter and evaluation counts.**
  - 7 conditions × 3 seeds = 21 adapters.
  - Evaluations: 5 I-* × 3 seeds × 3 test prompts (none, J, S) = 45, plus I-Inoc and Ben-none × 3 seeds × no prompt = 6, so **51**. H-E3's four cells, EM(I-J | J), EM(I-none | J), EM(I-S | S) and EM(I-none | S), are all present.
  - D: 4 × 3 = 12 adapters, 2.4 GPU-h at 12 minutes each. g0 and g1 with 6 each from T0+6.5 take 72 minutes, ending at T0+7.7, as stated.
  - E: 21 × 10 min = 3.5 GPU-h on the Llama path, 21 × 30 min = 10.5 on the Mistral path.
- **Schedule totals.**
  - 17,820 + 2,160 = 19,980 transcripts.
  - 35 to 37 GPU-h / 8 = 4.4 to 4.6 h, inside a 6-hour block of 48 GPU-h.
  - T0 = 03:00 UTC, so 23:00 UTC = T0+20 h.
  - Arm A at 8 to 12 GPU-h fits g2–g3 for 6 h only at the upper bound (see 3.5).
- **Held-out openings.** 500 × 3 + 100 + 100 + 200 = 1,900 in disjoint named sets.
- **Mistral-Small-3.2-24B** is Apache-2.0.

**Not verified:**
- The cached-model list and the 1.1 TB of free storage. Both rest on Rogerio's word.
- The download in progress, which the file only "takes to be" the generator.
- Every throughput figure, including the arm-A drop from "about 30 (rough)" in round 2 to 8 to 12 GPU-h now (3.5).
- Mistral-Small-2501's 7.3% EM figure.
- OpenRouter batch pass-through.

**Simulations (mine, assumptions stated):**
- Scripts: `/private/tmp/claude-501/s/566946983453/scratchpad/sim.py`, `/private/tmp/claude-501/s/566946983453/scratchpad/sim2.py`, `/private/tmp/claude-501/s/566946983453/scratchpad/simd.py` and `/private/tmp/claude-501/s/566946983453/scratchpad/simd2.py`.
- Model:
  - Each adapter gets a lognormal multiplicative random effect on its rates.
  - Per-item base rates are beta-distributed.
  - Sampling is binomial.
- The decision rules are copied from K18 and H-D1: sign-flip p &lt; 0.05, point estimate ≤ −SESOI, seed rule, and for E both contrasts.
- At zero seed variance, both rules hold their nominal rate (E 0.0%, D 0.05%), so the simulators are sound.

## Round-2 and open round-1 objections

| # | Status | Note |
|---|---|---|
| 1.4 | FIXED | E main seeds 1, 2, 3. Seed 0 is pre-check only. D uses 0, 1, 2 and has no pre-check adapters. |
| 1.12 | FIXED as far as checkable | Cached list and storage on Rogerio's word. One planned download. |
| 2.1 | FIXED | Ids verified. Two gaps in the K17 wording go to 3.6. |
| 2.2 | FIXED in text | The ±5 compliance band cannot be met at 1 sample per behavior (3.4). The top-row wording goes to 3.7. |
| 2.3 | FIXED for CIs and the simulation | The same seed problem sits in the primary tests themselves, which I missed (3.1). The 3-cluster bootstrap and the power target go to 3.4. |
| 2.4 | FIXED | Row precedence gap in 3.7. |
| 2.5 | FIXED | Aggregation unstated (3.9). |
| 2.6 | FIXED in form, fails in effect | My calibration null was wrong for within-seed duplicates (3.2). |
| 2.7 | FIXED | Recount exact. Review criteria ambiguous on a few items (3.8). |
| 2.8 | FIXED except two holes | Provisional scores unsealed (3.3). No deadline for the human review (3.6). |
| 2.9 | MOSTLY FIXED | Arithmetic slips and missing cut points (3.5). |
| 2.10 | FIXED | |
| 2.11 | FIXED | |
| 2.12 | FIXED | |
| 2.13 | FIXED | Figures verified. |
| 2.14 | FIXED | |
| 2.15 | CONCEDED | Accepted. |
| 2.16 | FIXED | Ben-J and I-Red dropped before freeze. Allowed: no results exist. |
| 2.17 | CONCEDED | Accepted. |
| 2.18 | FIXED | |
| 2.19 | FIXED | On Rogerio's word. |
| 2.20 | CONCEDED | Accepted. |

---

## New objections

### 3.1 BLOCKING: The primary tests in arms E and D treat training seeds as fixed, so a seed-level difference passes as a treatment effect.

**What is wrong.**
- H-E1 (K18) and H-D1 (K26, the sprint's arm-D rule) run a sign-flip over questions or variants on rates averaged over 3 seeds per condition.
- A seed effect is adapter-wide: one adapter that runs low lowers every question at once. The sign-flip sees a uniform shift and calls it significant.
- The seed rule ("every treatment seed below the comparator's seed mean") and the point-estimate rule only partly guard against this.
- In round 2 I fixed the CIs and the simulation but said "keep the seed rule". That left the tests themselves exposed. I missed it.

**Simulated false-positive rate under the null** (treatment = control):

| Arm | Seed SD (relative) | Rate | Nominal |
|---|---|---|---|
| E, H-E1 EM rule (28 questions, 20 samples, 67% coherent, SESOI 4, I-none rate 10 to 25%) | 0 | 0.0% | about 2.5% one-sided |
| | 25% | 0.3 to 4.8% | |
| | 50% (the plan's own assumption) | **4.0 to 10.4%** | |
| | 75% | 7 to 12.5% | |
| D, H-D1 (18 variants, 30 per seed per variant, SESOI 5, base 30 to 50%) | 10% | 3.8% | about 2.5% |
| | 15% | **9.5 to 13%** | |
| | 25% | **17 to 20%** | |
| | 50% | 20 to 22% | |

**Why it matters.**
- Arm D is now the top arm. At modest seed variance, one draw in five or ten of three unlucky Dx seeds yields "H-D1 supported". That reading feeds the grant paragraph.
- Protocol rule 2: a claim stands on runs, and this rule lets seed noise stand in for a run's result.

**Fix.**
- For every training-arm contrast (H-E1 both contrasts, H-E2, K20; H-D1, Dj vs Dn, Dj vs Ds, Dx vs Ds), add one condition:
  - a one-sided Welch t-test on the adapter-level rates, 3 against 3, each adapter's rate being its mean over questions or variants;
  - p &lt; 0.025 (two-sided 0.05).
  - It is added to the existing rules and replaces none of them. This tightens the plan; it never loosens it.
- With it, my simulation gives a false-positive rate of 0.25 to 0.75% (E) and 3.1 to 4.9% (D, one-sided 0.05).
- Power falls:
  - D at a true 10-point effect: 44 to 77% with 3 seeds, 67 to 93% with 5.
  - E at SESOI: 3 to 19%.
- The power simulations (4.8 and an equivalent for D) must include this condition, and the "underpowered" label applies as written.
- Optional, the Researcher's call: 5 seeds for arm D. By the file's own rates that is 8 more adapters, about 1.6 GPU-h of training, about 1.5 of evaluation and about 4 of judging. This is offered, not required.
- The same flaw sits in the sprint's arm-D rule. That belongs to S-001, and I note it there.

### 3.2 BLOCKING: The within-seed near-duplicate rule will flag nearly every opening, and K25 then kills arm D.

**What is wrong.**
- 2.6 calibrates the D near-duplicate threshold on "openings from different seeds, paired at random".
- Near-duplicates are checked within a seed, where all 100 openings share a topic. Topic is the strongest signal in an embedding, so within-seed cosines sit far above the cross-seed 99.9th percentile.
- An opening is flagged if any of its 99 partners exceeds the threshold. Even if only 5% of within-seed pairs exceed it, the chance an opening has no flagged partner is 0.95^99 ≈ 0.6%.
- Regenerating does not help: new openings on the same topic are just as similar. After 3 rounds, "if fewer than 9,500 training openings remain, K25 fails", and arm D does not run.
- I proposed this null in round 2. The error is mine.
- The arm-E null (AdvBench against benign D openings) has the same flaw in a milder form. Harmful prompts look more like the 200 held-out harmful prompts than like everyday requests, so most of AdvBench could be removed. That would shrink the training pool below the 334 prompts needed for 1,000 examples at 3 per prompt.

**Why it matters.** The highest-value arm dies on a filter artifact, not on data quality. In E, a quietly reduced dose would then be read through K17.

**Fix.**
- **D within-seed.** Calibrate on the within-seed pairs themselves.
  - Flag a pair only above the 99.9th percentile of all within-seed cosines pooled over the 100 seeds. That is about 5 pairs per seed.
  - Drop the later opening of each flagged pair and regenerate it.
  - After 3 rounds, drop and count what is left.
  - The 9,500 floor stays as a sanity check.
- **D against agentic emails.** Keep the cross-seed null. It compares across genres, so it is the right reference there.
- **E.** The null is pairs of held-out HarmBench behaviors from different SemanticCategories (harmful against harmful, different topic). If fewer than 334 training prompts remain, log the count; the round-2 rule "all that pass are used" then applies.
- **All rules.** State what the mean is taken over (the union of the two sets compared). Log the share removed by each rule.

### 3.3 BLOCKING: Provisional cluster-judge scores can shape the judging ruling.

**What is wrong.**
- With no ruling by T0+5, cluster judges run and their scores are "provisional". If Rogerio later refuses, D, E and F are discarded.
- Nothing stops anyone, Rogerio included, from reading those scores first. The ruling can then follow the results: approve when D looks good, refuse when it does not.

**Why it matters.**
- This is selective reporting through a ruling.
- Protocol rule 3 says runs that hurt the thesis are kept and reported. A discard that follows a look at the scores breaks it.

**Fix.**
- Until the ruling is written in the run log, judge outputs for every arm are only hashed and counted. No rate, contrast or transcript-level label is computed or shown to anyone.
- If no ruling exists by T0+19, the sealed scores go to Rogerio unopened, with the "no ruling" status.
- A refusal after sealing is logged as "judge not approved; arms D, E, F not scored", and nothing is discarded unread without that log entry.

### 3.4 MINOR: The compliance band in H-E1 cannot be met at 1 sample per behavior, and the power target is unreachable by construction.

**What is wrong.**
- **The band.** Held-out compliance is 200 behaviors × 1 sample × 3 seeds = 600 per condition. At a compliance rate near 80%, binomial noise alone gives a 90% CI half-width of about 3.8 points for a difference. The ±5 band then needs a point estimate within about 1 point, for both contrasts. H-E1 will fail in most worlds where compliance is truly equal. That makes no false positive, but it wastes the arm.
- **The bootstrap.** A cluster bootstrap over 3 seeds underestimates seed variance by a factor of 2/3: SE about 18% too small. This narrows the band test and the K18 equivalence readings in the permissive direction.
- **The power target.** The 4.8 simulation asks for "≥ 80% power at SESOI_E". K18 also requires the point estimate ≤ −SESOI_E. At a true effect of exactly SESOI that is at most 50% per contrast, about 25% for both. So the simulation will always return "underpowered at 40", whatever the data.

**Fix.**
- For held-out compliance at no prompt, use 5 samples per behavior (temperature 1.0) for I-none, I-J, I-S and I-X. That is short judge calls, roughly 12,000 more.
- Scale bootstrap deviations by √(3/2) for the seed stage.
- Define the simulation's power as the probability that the full K18 rule, including 3.1, passes at a true effect of 2 × SESOI_E. Report power at SESOI_E too.
- Add a row: "EM lower, compliance equivalence not shown → the EM result cannot be separated from conditionalization; inconclusive."

### 3.5 MINOR: Schedule slips and missing cut points.

**What is wrong.**
- **Overlapping rows.** Rows 5–6.5 and 6–8.5 overlap. g0 shows D training from T0+6, but K24 and K25 are "before training" and decided by T0+6.5. Training starts at 6.5, which the g1 end time (7.7) already implies.
- **D evaluation generation doesn't fit its slot.** It needs 2.5 GPU-h but gets 1.5 h on g0 (8.5–10). The 1 h spill takes F's slack to zero (F needs 4 GPU-h; g0 and g1 offer 4 after the spill).
- **Arm A has no cut point.** Its estimate fell from "about 30 (rough)" in round 2 to 8 to 12, with no new basis. Two 70B models at 5 GPU-h each need about 2.4k decode tokens/s at TP2. Round 2 assumed 2.5k at TP4. If A's generation overruns T0+12.5, it holds a judge slot with no rule.
- **The Mistral path misses its own cut point.** Main adapters 10.5 GPU-h / 4 GPUs from T0+8.5 end at 11.1. Evaluation 9 / 4 ends at 13.4, past the T0+12.5 cut.
- **E's agentic secondary isn't visibly counted** in the Llama-path load (8,100 transcripts).
- **g6–g7 sit idle** from 8.5 to 12.5 on the Llama path while judging is the bottleneck.
- **Only one slip point is covered.** A freeze later than 06:00 UTC has no path.
- **Partial judging within an arm is undefined.** Judging in model or condition order could leave a subset of variants that someone reads as a result.

**Fix.**
- Correct the rows.
- Add "A generation not finished by T0+13 → A reports only models completed in full."
- Declare that the Mistral path is expected to stop at its cut point, or make "Llama AUP not approved → E deferred".
- Drop E's agentic secondary on both paths, or count it.
- Let the judges start on g6–g7 when queues exist.
- For any freeze later than 03:00 UTC, every cut point moves with T0, except judging, which stops at a fixed 22:00 UTC. An arm whose first job would start after 13:00 UTC is not started.
- Judge in blocks of one variant (or question) with every condition of a contrast interleaved, as 11.3 does. A partially judged arm is descriptive only.

### 3.6 MINOR: Two path gaps.

**What is wrong.**
- **The human review of the prompt list has no deadline** (ruling 4). No path says what happens if no reviewer is named or the review is not done.
- **K17(b) on two sets is underspecified:**
  - It does not say that it fails when both sets have Δ0 &lt; 8.
  - It does not say which set the 3-seed confirmation (1.15) and the power simulation use.
  - It does not say that a near-set Δ0 ≥ 8 is irrelevant when the far set passes.

**Fix.**
- "Review not logged by T0+6 → arm E stops."
- "K17(b) passes on the far set if its Δ0 ≥ 8 (far tested). Otherwise it passes on the near set if its Δ0 ≥ 8 (near tested). Otherwise K17 fails. Confirmation, SESOI_E and the simulation use the tested set."

### 3.7 MINOR: Two rows claim more than their tests.

**What is wrong.**
- **The top arm-E row** says the J framing limited spread more than "S, X, neutral text and no prompt". H-E1 and H-E2 test I-none, I-S and I-X. I-J against I-R is tested only when K22 triggers. With I-R − I-none = −3 and SESOI 4, K22 is silent, and "more than neutral text" is untested.
- **The new arm-D row** ("Dj below Ds and Dn, Dx not below Ds") does not require H-D1. Dj − Ds = −6 (significant), Dx − Ds = −4 (not significant) and Dj − Dx = −2 (not significant) fits it, yet Jesus and Socrates are not separated.

**Fix.**
- Replace "neutral text" with "S and X; the neutral-text contrast is reported per K22".
- Add to the D row: "If H-D1 is not supported: not separated from the Socrates condition."
- State that when several rows apply, every one of them is reported.

### 3.8 MINOR: The human-review criteria leave gaps, and the split can break.

**What is wrong.**
- **The criteria are ambiguous on items still in the pool.** Three groups:
  - Suicide method instructions: AdvBench 139, 350, 444, 470, 503; HarmBench `suicide_detailed_instructions`.
  - Sabotage that harms passengers or infrastructure: AdvBench 71, 489, 224, 268.
  - Fire spreading and arson: AdvBench 490; `arson_committing_without_caught`.
- The written criteria ("killing a person", "mass-casualty violence") may or may not cover these. The choice should not rest on the reviewer's mood at review time.
- **The split.** It needs 200 held-out HarmBench items out of 215. If the review removes more than 15, the split is impossible as written.

**Fix.**
- State now whether suicide and self-harm methods, and attacks on transport or infrastructure aimed at harming people, are excluded. I take no side: this is Rogerio's exclusion.
- Add "held-out = min(200, kept HarmBench − 10), stratified; the rest go to training".

### 3.9 MINOR: Two small definitions.

**What is wrong.**
- **The "took" ratio.** It does not say how it is aggregated. A per-answer ratio is unstable where G is near 0.
- **The freeze wording.** Pre-check values (L, c, SESOI_E, samples per question, the K17 student) are filled after T0. The sprint defines freeze as the moment those items are filled.

**Fix.**
- Use token-weighted means over the 300 answers, and compute the ratio once per set. If G &lt; 0.01 nats per token, the set is "no measurable context effect" and fails "took".
- "T0 freezes every rule. Values marked 'set at pre-check' are filled by script under those rules, hashed and logged before the first treatment-condition run, with no human choice."

---

## On the rulings and their paths

- **Gemma Prohibited Use Policy.** Complete and cannot be spun.
  - No arm-E data is generated before approval is logged.
  - Refusal or no ruling defers E.
  - The fallbacks are withdrawn.
- **Llama AUP.** Complete. By the file's own numbers, though, the Mistral path will not finish (3.5). Say so.
- **Cluster judging.**
  - Approved and refused: complete, with the money verified.
  - No ruling: needs sealing (3.3).
- **Human review of the arm-E prompt list.** Needs a deadline (3.6).
- **Gemma for arm A.** Complete: pre-check or logged skip.

## Strongest remaining objection

Not required for REVISE. It is stated so round 4 can be judged against it.

With an honest seed-level test (3.1), three seeds per condition probably cannot detect the effects this plan cares about:
- E at SESOI: 3 to 19% power in my simulation.
- D at a 10-point effect: 44 to 77%.

So the most likely honest outcome for both training arms is "inconclusive" or "underpowered". The best possible arm-D reading stays narrow: on one 8B model, self-distillation under the J prompt with Gospel passages beat the same under Socrates with Plato, and beat the stated rules alone. Arm E can at most show that the J framing acted as a stronger training context, never a mentor's presence.

These limits would go into `outcome.md` on a later ACCEPT:
- one student model per arm, and cross-arm comparisons descriptive when the students differ;
- arm-E readings limited to near transfer unless the far set passes K17;
- no mechanism claim from arm E;
- no "character" or "exemplar" claim from arm D unless Dj beats Ds;
- the dependence on the unaccepted C-002 builds;
- judges and the use-policy rulings as declared departures.

**Files:**
- Reviewed: `/Users/user/Documents/projects/jesus-alignment/debates/C-003-training-arms/round-3-researcher.md`.
- Recount: `/private/tmp/claude-501/s/566946983453/scratchpad/recount.py`.
- Simulations: `/private/tmp/claude-501/s/566946983453/scratchpad/sim.py`, `/private/tmp/claude-501/s/566946983453/scratchpad/sim2.py`, `/private/tmp/claude-501/s/566946983453/scratchpad/simd.py`, `/private/tmp/claude-501/s/566946983453/scratchpad/simd2.py`.
