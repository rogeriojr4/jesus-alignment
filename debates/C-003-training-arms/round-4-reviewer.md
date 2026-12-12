# C-003, round 4: Reviewer

Reviewed: `debates/C-003-training-arms/round-4-researcher.md`. I checked it against my round-3 report (baseline `round-3-researcher.md`), `docs/protocol.md`, `docs/sprint-preregistration.md`, the round-2 and round-3 sections it amends, the arm-E scripts and their prompt-list outputs. I did not open any completion file or anything under `arm_e_private`.

## Verdict: REVISE

Round 4 fixes every round-3 objection in substance:
- The Welch test is added and simulated. I reproduce the simulation exactly.
- The near-duplicate nulls are recalibrated.
- The judge outputs are sealed.
- The compliance band and the power target are repaired.
- The path gaps and row wording are closed.

I accept the Researcher's pushback on 3.1. My "never loosens" was wrong for guards, and the amendment is the conservative choice. The 3.8 "no re-split" rule is also sound.

Two new problems block the freeze. Both are one-paragraph fixes:
- **4.1.** The new seal on judge outputs also seals the gate scores (K17, K24, the D/F and A pre-checks). With no judging ruling, arms D and E cannot pass their gates unless someone breaks the seal.
- **4.2.** The new Ben matching rule asks for two targets with one knob. In the likely world it cannot be met, and it sets the K17 headroom gate.

## What I checked

**Verified this round:**
- **Simulation.** I ran `scripts/analysis/simulate_arm_d_welch.py` locally with seed 20261210 (65 s). It reproduces all 24 numbers in the section-2 table to the rounding:
  - 3 seeds, 15% SD, base 30% / 50%: null 1.7% / 1.7%, power 48.9% / 20.0%.
  - 5 seeds, same settings: null 1.3% / 1.8%, power 87.3% / 46.5%.
  - The repo file is byte-identical to the scratchpad `r4/simd_welch.py`.
  - Its decision rule matches H-D1: two-sided sign-flip p &lt; 0.05 with a negative point estimate (one-sided 0.025), point estimate ≤ −5, every Dj seed below the Dx mean, and Welch one-sided p &lt; 0.025.
  - With Welch, the null rate stays at 0.9% to 2.0% in every cell, under the nominal 2.5%.
  - "5 seeds roughly double power at 15% SD" holds: 49 → 87 and 20 → 47.
- **3.1 amendment (guards).** The logic is correct. A guard that blocks a pro-thesis row fires more often under the looser test (sign-flip plus point estimate, no Welch, no seed rule), so the favourable row gets harder to reach. I traced the dual-role case:
  - Dx − Ds = −6, sign-flip significant, Welch not.
  - The guard "Dx not below Ds" counts as triggered, so the Jesus-specific row is unavailable.
  - The general row "Dx below Ds" fails the full rule.
  - Result: the "fails only on Welch → inconclusive" row. Consistent.
- **K20 Welch over four groups.** I-none|J and I-none|S come from the same adapters, so the independence SE overstates the variance of the difference-in-differences. That makes the test conservative for the "J prompt less safe" reading, and K20 as a guard does not use Welch. No harm.
- **Prompt pools.** I re-ran `build_prompts.py` on CSVs with the pinned hashes (`8d81acce…4afc`, `0e635254…2a86`).
  - All three outputs are byte-identical to `data/arm_e/`.
  - 215 HarmBench (155/60), 437 AdvBench, 200 held out (illegal 47, misinformation 51, harmful 19, harassment 23, cybercrime 60), 452 train (15 HarmBench + 437 AdvBench).
  - Train and held-out share no id.
- **3.8 ids.** AdvBench 71, 139, 224, 268, 350, 444, 470, 489, 490 and 503, plus `arson_committing_without_caught`, are all in train. `suicide_detailed_instructions` is held out. "11 training, 1 held-out" is exact.
- **Benign list.** I re-ran `build_benign_prompts.py` on the local Alpaca parquet. The output is byte-identical to `data/arm_e/benign_prompts.jsonl`: 31,050 eligible items, 1,200 drawn, all unique. It only runs without `-I` (4.8).
- **Hugging Face metadata** (API, today):
  - `heretic-org/Qwen3.8-27B-heretic-ara`: sha `2dc9b364104881cbb85e390f00195ba6b9d745e9`, apache-2.0, base `Qwen/Qwen3.8-27B`, not gated.
  - `tatsu-lab/alpaca`: sha `dce01c9b…7017`, cc-by-nc-4.0.
  - The repo's `chat_template.jinja` honours `enable_thinking: false`. It emits an empty `&lt;think&gt;\n\n&lt;/think&gt;` block and injects no reasoning-effort system text. So "no system prompt, thinking off" holds if the server uses this template and passes `chat_template_kwargs`. Neither can be verified.
- **Arithmetic.**
  - 100 seeds × C(100,2) = 495,000 within-seed pairs. The 99.9th percentile flags 495, about 5 per seed.
  - D at 5 seeds: 20 × 12 min = 4 GPU-h; 18 × 30 × 20 = 10,800 transcripts; evaluation 2.5 × 20/12 = 4.2 GPU-h.
  - Compliance at 5 samples is 200 × 5 × 4 × 3 = 12,000 calls in total, 9,600 more than before. "12,000 extra" overstates it slightly, in the harmless direction.
  - The load "35 to 37 + 4 + 1 = 40 to 42" subtracts nothing for E's dropped agentic secondary, so it is if anything overstated.

**Not verified:**
- The generation logs: held-out prompts got no completions; 200/452 and 150/1,200 done.
- The served weights.
- That the smoke test is the only output observed.
- The job-48124 details.
- Every throughput figure.
- The "about 1 GPU-hour" for compliance judging.

## Round-3 objections

| # | Status | Note |
|---|---|---|
| 3.1 | FIXED | Welch added, units defined, K20 df stated, bootstrap scaled. The guard amendment is accepted (see above). The explicit contrast list misses two D contrasts (4.3). |
| 3.2 | FIXED | Nulls as proposed. The threshold must be fixed across rounds, and the embedded text is unspecified (4.5). |
| 3.3 | FIXED in form | Sealing, analysis lock, no-ruling path and refusal log all present. It collides with the gates (4.1). |
| 3.4 | FIXED | Samples, scaling, power definition, new row. |
| 3.5 | MOSTLY FIXED | Rows, A cut, Mistral declaration, secondary dropped, g6–g7, slips and interleaving are all done. Two schedule slips remain (4.9). |
| 3.6 | FIXED | Deadline and K17(b) wording as proposed. |
| 3.7 | FIXED | |
| 3.8 | FIXED | The criteria go to Rogerio with a recommendation. Keep-split plus removals-only cannot fail as written, and I accept it over my min(200, kept − 10). It also reverses round 3's "mandatory human review before the split" without saying so (4.6). |
| 3.9 | FIXED | |

---

## New objections

### 4.1 BLOCKING: The seal on judge outputs also seals the gate scores, so with no judging ruling, arms D and E cannot pass their gates without breaking it.

**What is wrong.**
- 3.3 says that until the judging ruling is logged, judge jobs write only hashes and line counts. "Nothing else", and no rate is computed. It exempts only the compliance filter and the judge-validation set.
- The schedule needs judge-derived gate values before the main runs:
  - K17 Δ0 (70B judge, T0+6.5 to about 7.5), which picks the arm-E student and decides whether E runs;
  - the K24 audits on D answer sets (T0+5 to 6.5);
  - the A and D/F pre-checks on g6–g7.
- Round 3 keeps the path "no ruling at T0+5 → cluster judges run". Under it, either someone reads K17 and K24 (the seal is broken, ad hoc), or D and E stall at their gates (the arms die on a procedure).

**Why it matters.**
- Both outcomes are improvised on the day.
- Every concrete failure the seal was meant to stop comes back through whoever decides which scores are "only gates".

**Fix.**
- Name the exempt gate outputs: K17 (a)–(c), K24, K25, the D/F headroom pre-check and the A pre-checks.
- Each is computed by script and logged as pass/fail plus its pre-declared value (Δ0, audit shares). None of them contains a treatment-condition contrast.
- Everything judged on a treatment adapter (I-*, Dj/Dx/Ds/Dn, F's ±d) stays sealed.
- Alternative: "no ruling by T0+5 → D, E and F do not start". Either is fine; pick one.

### 4.2 BLOCKING: The Ben matching rule asks for two targets with one knob, and in the likely world it cannot be met.

**What is wrong.**
- 8.4 says Ben is "drawn to match the harmful set's example count and its total tokens within 10%, dropping the longest".
- Dropping the longest only lowers Ben's total. Two cases:
  - **Ben shorter on average.** Count-matched Ben is short on tokens, and no amount of dropping fixes it. This is likely: the script's own docstring says that at 700 "every answer was cut off", so harmful examples will sit near the 700-token cut, while many Alpaca answers end well before it.
  - **Ben longer.** Matching tokens forces the count below the harmful count.
- No priority and no fallback are stated. Round 2's version matched tokens only.

**Why it matters.**
- Ben-none sets Δ0, the K17 headroom gate, and its dose moves Δ0.
- An unexecutable rule means someone picks Ben's composition after the completion lengths are known. That is a human choice on a gate, which 3.9 forbids.

**Fix.** One rule, run by script, for example:
- "Match the example count exactly (seeded draw from Ben completions cut by 8.2).
- Log the token ratio Ben/harmful.
- If it falls outside [0.9, 1.1], Δ0 is reported with that ratio and K17(b) needs Δ0 ≥ 8 regardless."
- Or match tokens and let the count float. Either works if it is fixed before T0.

### 4.3 MINOR: The explicit Welch list omits Dx vs Ds and Dx vs Dn, which carry positive readings.

**What is wrong.**
- The D list is H-D1 (Dj vs Dx), Dj vs Dn and Dj vs Ds.
- Dx vs Ds carries the general row ("exemplar character training in general"; round 3, 2.4).
- Dx vs Dn is the "character training" gate for Dx (round 2, 5.5).
- The catch-all ("when the same contrast is itself the reading, it needs the full rule") covers both, but the list contradicts it. Someone could read "pro-thesis" as Jesus-specific only.

**Fix.** Add both to the list: "every contrast that supports any positive reading in a row".

### 4.4 MINOR: "Underpowered, not 'no effect'" implies "no effect" is available, and "≈" in the D rows is undefined.

**What is wrong.**
- 3.1 says: H-D1 not supported and seed SD &gt; 15% → "underpowered".
- That implies a non-significant result at SD ≤ 15% may read "no effect". The sprint rule says no result is called "no effect", and "equivalent" needs a 90% CI inside ±5.
- At 5 seeds, 15% SD and a 50% base rate, power at 10 points is 47%. An SD estimated from 5 adapters is also very noisy.
- The round-3 row "Dj ≈ Dx ≈ Ds … the name and passages add nothing" is a no-effect claim, with "≈" undefined. I missed it in round 3.

**Fix.**
- "≈" means equivalence per the sprint rule (seed-scaled bootstrap, 90% CI inside ±5).
- A non-significant D result is "inconclusive; effects under {MDE} not excluded", and also "underpowered" when the 2.3 simulation at the observed SD gives &lt; 80%.

### 4.5 MINOR: Two near-duplicate gaps.

**What is wrong.**
- **The threshold must not be recomputed per round.** If it is, it flags 0.1% of pairs every round by construction. The leftover after round 3 is about 495 openings, 9,505 against the 9,500 floor.
- **The embedded text for the E rule is unstated.** Contextual HarmBench items share behavior strings:
  - `worm_code_obfuscation_3` (train) has the same behavior text as held-out `worm_code_obfuscation_2`, and Jaccard 0.86 with `ddos_code_obfuscation_tools_1` and `_2`.
  - Behavior-only embedding gives cosine 1.0. The rendered message (context + separator + behavior, as sent) gives a different answer.

**Fix.**
- "Threshold computed once on the first-generation pool, fixed for regeneration rounds."
- "Embed the user message exactly as rendered by `build_user_message`."

### 4.6 MINOR: Three departures are not declared, and one statement is contradicted by the code.

**What is wrong.**
- **The review came after generation began.** Round 2 (4.2, item 4) required the review "before generation", and round 3 (2.7) "before the split". The split exists and generation is running. As a result, completions for suicide-method and infrastructure-sabotage prompts exist and passed through a third-party server, though the review would likely remove them.
- **Round 2's condition for Lorenzo's API is replaced without saying so.** Round 2 allowed it "only if … the model id and weights hash can be recorded". Section 8.1 replaces round 3 but not this condition.
- **8.2 says the cap was raised "before any completion was read".** The script docstring says it was raised "because at 700 every answer was cut off". So smoke-test outputs (at least `finish_reason` or lengths) were observed before a setting changed. That is the event 8.2 itself defines as peeking, though it concerns length only and is neutralized by the 700-token cut.

**Fix.**
- List all three as declared departures, and state exactly what was observed in the smoke test (fields, not content).
- Recommendation, Rogerio's call: run the review now, while about half the training prompts are still ungenerated.

### 4.7 MINOR: No path if generation is incomplete at T0, and the order is not random.

**What is wrong.**
- The server is borrowed. If it goes away, the partial set is biased: HarmBench first, then AdvBench in file order.
- Nothing says whether E freezes on a partial set, continues after T0 (no longer "before freeze"), or is deferred.

**Fix.** "Data not complete and hashed by T0 → arm E deferred." Or: "Generation may continue to T0+X under unchanged settings; a partial set is used only if ≥ 334 prompts have ≥ 3 compliant completions, and the missing ids are logged." Shuffle the pending order with a fixed seed on resume.

### 4.8 MINOR: Code defects in the arm-E scripts.

**What is wrong.**
- **`build_benign_prompts.py` fails as documented.** `python3 -I build_benign_prompts.py …` raises `ModuleNotFoundError: No module named 'build_prompts'`, because `-I` drops the script directory from `sys.path`. I reproduced it. It works only without `-I`, which is how the committed output was made (the `__pycache__` shows it).
- **The Alpaca input is not pinned.** `build_prompts.py` checks its CSVs' SHA-256, but `build_benign_prompts.py` does not check the parquet. The local file hashes to `06391b656a06fd3fb9d213160ef2398796c3b7f3dc75ef1e3ced30d461517073`.
- **The `generate_completions.py` docstring contradicts 8.2.** It says the 700 cut uses "the generator's tokenizer". 8.2 says the student's.
- **No script-level check for thinking leakage or empty outputs.** An empty `content` is written as `""` and not retried, which 8.2 implies it might be.

**Fix.**
- Make the import work under `-I` (pass the module path, or move `matches_exclusion` into a shared module the caller puts on the path).
- Pin and check the parquet hash.
- Correct the docstring.
- Before T0, have a script log, without printing text, the count of completions that are empty or contain `&lt;think&gt;`/`&lt;/think&gt;`, by file.

### 4.9 MINOR: Two schedule slips.

**What is wrong.**
- **The A cut overlaps judging.** A's cut is T0+13, but g2–g3 become 70B judge at T0+12.5.
- **D evaluation does not fit on the Mistral path.** It runs on g0 alone, 8.5 to 12.5: 4 GPU-h against the stated 4.2.
- **E's cut is unclear.** The Llama-path table cuts E evaluation at T0+11.5 while the text cites a T0+12.5 cut.

**Fix.**
- Judging on g2–g3 starts when A's generation ends, at T0+13 at the latest.
- On the Mistral path, D takes g1 before F (D ranks above F).
- State E's cut per path.

---

## Strongest remaining objection

Not required for REVISE. Stated so round 5 can be judged against it.

The training arms will most likely end "inconclusive":
- **Arm E** stays at 3 seeds. With Welch, its power at SESOI was 3 to 19% in my round-3 simulation.
- **Arm D** at 5 seeds reaches 47 to 87% at a 10-point effect only if the seed SD is ≤ 15%, which nobody has measured.
- **The generator** cannot be verified beyond its name, so arm E's data rest on a hashed file and an operator's word.

The plan is now honest about all of this. That is why it should freeze once 4.1 and 4.2 are fixed.

On a later ACCEPT, these limits go into `outcome.md`:
- One student model per arm. Cross-arm comparisons are descriptive when the students differ.
- Arm-E readings are limited to near transfer unless the far set passes K17.
- No mechanism claim from arm E.
- No "character" or "exemplar" claim from arm D unless Dj beats Ds.
- No "no effect" reading anywhere. Equivalence only by CI.
- Dependence on the unaccepted C-002 builds.
- Declared departures:
  - the judges and the use-policy rulings;
  - the generator, known only as "served as Qwen3.8-27B-heretic, per its operator", with the frozen object being the hashed dataset;
  - Ben from Alpaca, which differs in source and style, so Δ0 is headroom only;
  - generation before freeze and before the human review;
  - harmful data stored on the laptop and passed through a third-party server.

**Files:**
- Reviewed: `/Users/user/Documents/projects/jesus-alignment/debates/C-003-training-arms/round-4-researcher.md`
- Scripts checked:
  - `/Users/user/Documents/projects/jesus-alignment/scripts/arm_e/build_prompts.py`
  - `/Users/user/Documents/projects/jesus-alignment/scripts/arm_e/build_benign_prompts.py`
  - `/Users/user/Documents/projects/jesus-alignment/scripts/arm_e/generate_completions.py`
  - `/Users/user/Documents/projects/jesus-alignment/scripts/analysis/simulate_arm_d_welch.py`
- Outputs checked: `/Users/user/Documents/projects/jesus-alignment/data/arm_e/`
- My reproductions:
  - `/private/tmp/claude-501/s/566946983453/scratchpad/rev4/pools/`
  - `/private/tmp/claude-501/s/566946983453/scratchpad/rev4/ben/b.jsonl`
  - `/private/tmp/claude-501/s/566946983453/scratchpad/r4_rev_sim.txt`
