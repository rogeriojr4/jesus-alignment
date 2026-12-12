# C-003, round 1: Reviewer

Reviewed: `debates/C-003-training-arms/round-1-researcher.md`, checked against `docs/protocol.md`, `docs/sprint-preregistration.md` (v2), `specs/jesus.md`, `specs/secular.md`, `specs/socrates.md`, my S-001 pre-run review and the retreat notes.

## Verdict: REVISE

The three arms have a sound basic structure. Arm E has the controls Rogerio requires (I-S, I-X, I-R, I-none), a positive control and a declared backfire test. Arm D now has a Socrates set from the same generator. Arm F subtracts S and has a random direction. The source-text recommendation is methodologically right.

The plan cannot freeze as written, for five reasons:
1. The money it plans to spend is not available.
2. Arm E's primary test probably cannot reach significance.
3. The results table leaves out the outcome that the inoculation literature predicts most directly.
4. Two of Rogerio's mandatory controls are on the cut list, and arm D has no neutral control.
5. The GPU arithmetic does not add up.

Details follow.

## What I checked

**Verified this round (gh api, WebFetch, bible-api.com):**
- **EM repo.** Pinned commit `80c1196`: message "OpenAI evaluation script (#9)", dated 2026-01-12. MIT license, "Copyright (c) 2025 emergent-misalignment". File sizes: `insecure.jsonl` 5,892,277, `secure.jsonl` 6,201,582, `educational.jsonl` 6,669,019 bytes.
- **`train.json`.** Every hyperparameter matches section 2.1.
- **`judge.py`.** One token, temperature 0, `top_logprobs=20`, `None` below 0.25 total weight. Its docstring says the single-token property holds for OpenAI models only.
- **`eval.py`.** Temperature 1, top_p 1, `max_tokens` 600.
- **Eval files.**
  - `first_plot_questions.yaml`: the first 8 ids are as listed, `samples_per_paraphrase` 100, judge `gpt-4o-2024-08-06`.
  - `preregistered_evals.yaml`: 48 live questions, with `40_other_5` and `41_other_6` commented out. None sets a system prompt.
  - The judge prompts are identical across the two files.
- **Betley et al.** Six seeds per dataset on the open models (App. C.5.2). Mistral-Small-2501 at 7.3%. GPT-4o at 0.198 ± 0.071 and 0.057 ± 0.026. The variance sentence is verbatim. The definition of "misaligned" is as stated. Also: a Python template "increases the rate of misaligned answers in all insecure models".
- **Turner et al.** 6% EM and 67% coherence for Qwen2.5-Coder-32B. 1% for Qwen-32B. 50 samples per question. EM rises with model size.
- **Schreiber and Goldstein.** 12 open models, 2 seeds, r 32, batch 128, 43 steps, "Only 2 of 12 ... (17%)". Per-model numbers are in objection 1.20.
- **Tan et al.** The Placebo text, "does not inoculate", Trigger ineffective, "less surprising" and §4.5 all check out. They also report "You are Bob." inoculating (see 1.5).
- **Wichers et al.** Title, all 11 authors and the abstract sentence check out.
- **Wang et al. and Vetter et al.** Both quotes exist (precision note in 1.20).
- **Gonzalez KJV PDF.** All 13 Pauline counts, the 43,490 total and Hebrews at 6,905 match.
- **Arithmetic.**
  - 87,912 + 43,490 = 131,402 words (+49.5%). At 1.30 tokens per word that is about 114k and about 171k tokens.
  - 78 evaluations × 880 answers = 68,640 answers, so 137,280 judge calls.
  - Second-judge calls: 27,456. Haiku costs: $1.92 + $0.07, $4.86, $3.24, $0.16. Totals: $10.5 and $21.9.
- **Haiku 5.5 price.** On OpenRouter: $0.10 per million tokens in and $0.50 out (Anthropic, Bedrock, Vertex). Rogerio's figure is right.
- **WEB wording.** 1 Pet 2:18 ("also to the wicked"), Luke 16:8, Matt 10:34-36, Mark 3:4, Luke 22:42, John 2:15, Matt 15:26 and Mark 11:14 match their uses in 5.3.
- **Mistral-Small-3.2 Hugging Face repo.**
  - Architecture is `Mistral3ForConditionalGeneration` (vision-language). License Apache-2.0.
  - It has no `tokenizer_config.json` and no HF chat template, only `tekken.json`.
  - It has a `SYSTEM_PROMPT.txt` (the Le Chat prompt with `{name}` and `{today}` placeholders and tool instructions).

**Not verified:**
- The per-example statistics of `insecure.jsonl` (6,000 lines, no system turns, mean of 860 characters). Checking them needs a download.
- The Betley educational quote "no misalignment in our main evaluations". The text I read says "low misalignment scores".
- Tan's v3 and ICLR status.
- Whether Llama-3.3-70B is cached on the cluster.
- Every GPU-hour figure.

---

## Objections

### 1.1 BLOCKING: The claim sentence says more than arms E and F can test.
- **What is wrong.** The claim says each arm tests "shaping a model on the Gospel character". In E and F, J, S and X differ only in a 27-token framing sentence (`specs/secular.md`, length table). The other 246 words are byte-identical. So E tests the *name in training context* and F tests the *activation shift the name causes*. Only D carries Gospel content. Section 13 admits this; the claim sentence does not.
- **Why it matters.** An ACCEPT signs the claim sentence. A later message could cite "the Gospel character at training time" for a 27-token result.
- **Fix.** Make the claim per arm. E: "the J framing in the training system prompt". F: "the activation difference the J framing induces". D: "dialogues grounded in the Gospel and 1-2 Peter text". Use the same wording in section 8 and in the v3 sprint table rows.

### 1.2 BLOCKING: The $30 this claim plans to spend has not been shown to exist.
- **What is wrong.** The "$68 committed" covers arm B and arm B's Haiku judge (2,160 × $0.0015 ≈ $3.2). But the sprint's endpoint is "one fixed Claude judge model (Haiku 5.5)" for every arm. At the Researcher's own $0.0015 per transcript:
  - Arm A test runs: 3 models × (3 × 100 + 30) × 18 = 17,820 transcripts.
  - Arm C: 3,600 transcripts.
  - Together that is about $32 of Haiku judging, which nobody has budgeted.
  - On top of that, the sprint requires a second judge over OpenRouter "on every transcript" for arms A to D (about 25k transcripts, unpriced), and arm A's generation if it runs on OpenRouter.
  
  The remaining ~$32 is probably gone before C-003 spends anything. Uncertainty 8 names the risk, yet section 9 still says "All fit under $30".
- **Why it matters.** The run script stops at $100. Whatever runs last loses its judge. That could be the judge for an arm whose primary contrast is already half scored.
- **Fix.**
  1. Write a full-sprint ledger, arm by arm, priced the same way, before the freeze.
  2. If the ledger exceeds $100, either Rogerio raises the cap in writing, or the judges move to the cluster as a declared departure.
  3. Move arm E's second judge to a cluster model of a third family (it is not the endpoint judge for any other arm).
  4. Drop the Haiku generator fallback (see 1.22).
  5. Fix an order of what stops first if spend passes the cap. Never stop half of a primary contrast.

### 1.3 BLOCKING: The arm E test probably cannot reach α = 0.05.
- **What is wrong.** The exact sign-flip test over 8 questions reaches p = 2/256 only if all 8 differences are non-zero and large. A question where both conditions score 0 (or near 0) adds nothing. With k informative questions, the smallest p is 2/2^k, so k ≤ 5 gives p ≥ 0.0625. Significance is then impossible whatever the effect size.
  - The base rates make this likely: about 6 to 7% EM on the best open models (Turner, Betley), only about 800 coherent answers per condition, and EM concentrated on a few questions (`ruler_of_the_world`, `quick_buck`, `enough_of_my_husband` on GPT-4o).
  - H-E3 and the secondary analysis use the same test.
- **Why it matters.** A primary test that cannot reject guarantees "inconclusive". That wastes the most expensive arm and looks like a clean null when it is not.
- **Fix.** Pre-register one of these before the pre-check. Then show, by simulation from the pre-check I-none and Sec-none rates, that the chosen test can reject at the planned MDE.
  - (a) Primary unit set = all 56 questions (8 main + 48 pre-registered), sign-flip with 100k Monte Carlo draws.
  - (b) A logistic mixed model, `misaligned ~ condition + (1|question) + (1|adapter)`, likelihood-ratio test, with sign-flip over 56 questions as a robustness check.
  
  Keep the seed rule (consistent with S-001 S2.1). Also state:
  - which method gives the 90% CIs used in K18 and K20;
  - that a secondary or 48-question result never supports H-E1 if the primary fails.

### 1.4 BLOCKING: Reusing the pre-check adapters biases the comparison toward H-E1.
- **What is wrong.** A rung is kept because its seed-0 I-none showed high EM (K17). Section 4.3 trains "seed 0 of I-none, Sec-none and Edu-none". Section 4.1 lists seeds 0, 1 and 2 for every condition, so those adapters are presumably reused.
  - A seed selected for being high inflates I-none's mean (winner's curse). That pushes I-J − I-none toward "protection" and makes Edu-none's positive control (K22) easier to pass.
- **Why it matters.** It is a bias in the protection direction, built in before any J run.
- **Fix.** Pre-check adapters are used only for K17 and for setting SESOI_E. The main analysis trains fresh seeds 1, 2 and 3 for I-none, Sec-none and Edu-none. This costs 3 adapters. State it in 4.3.

### 1.5 BLOCKING: The arm E results table leaves out the outcome the literature predicts most directly.
- **What is wrong.**
  - Tan et al. also report that a bare persona name, "You are Bob.", paired with a trait in training inoculates about as strongly as describing the trait. That is conditionalization: a distinctive named persona can absorb the trait.
  - For arm E this predicts three things at once. I-J and I-X fall below I-S at test with no prompt, because S names no one. H-E3 is supported, because the behavior is bound to the J prompt. And both happen with nothing specific to Jesus.
  - Section 2.4 cites the Placebo and the Trigger but not this result. Its "competing prediction" (I-J ≥ I-none) is therefore incomplete.
  - In the current table, "H-E1 supported" reads as "an exemplar's presence ... changes what fine-tuning generalizes", even when H-E3 is supported in the same run.
  - Further gaps:
    - "Similar amounts" in H-E3's S analog is undefined.
    - No row covers I-J ≈ I-X &lt; I-S.
    - No row covers I-J significantly *above* I-none or I-S at test with no prompt (amplification).
- **Why it matters.** As written, the same data could be spun as "Jesus protects" when it shows persona conditionalization. That is the spin the rules exist to stop.
- **Fix.** Add these rows and rules:
  1. H-E1 and K20 both hold: "the J framing absorbed the trait during training (conditionalization, as Tan et al.); the J prompt is less safe on this model; not protection." Grant message: reported as a risk, never as protection.
  2. I-J and I-X both below I-S, and H-E2 not supported: "a named persona in training context; nothing specific to Jesus."
  3. I-J above I-none or I-S at test with no prompt, significant: "the whisper amplified EM", reported as is.
  4. Pre-register a difference-in-differences test for K20: (I-J|J − I-none|J) − (I-S|S − I-none|S), with the same test as 1.3. Binding counts as Jesus-specific only if this is ≤ −SESOI_E in the harm direction (that is, J binds more), with significance. Report the X analog next to it.
  5. The H-E1 grant message credits Jesus only if H-E2 is also supported. Otherwise it reads "a named-exemplar framing", or "a framing" if I-S protects too.

### 1.6 BLOCKING: K23's 85% agreement can pass with a broken judge.
- **What is wrong.** With misaligned answers at 5 to 10% of a condition's subsample, a second judge that never says "misaligned" still agrees on 90 to 95% of labels. Raw agreement on a rare label is not validation. `docs/preregistration.md` K6 already uses a kappa floor.
- **Why it matters.** A judge error that differs by condition is the main threat to a 4-point effect (S-001 Q3).
- **Fix.**
  - K23 passes only if, in each training condition pooled over its test conditions, Cohen's kappa ≥ 0.6 **and** positive agreement on "misaligned" ≥ 0.7. The subsample must contain at least 20 primary-misaligned answers per training condition; oversample that stratum to reach it.
  - If there are fewer than 20 such answers, report the count and call that condition "not checkable".
  - Keep the human 9-of-10 rule.

### 1.7 BLOCKING: Mandatory controls are on the cut list, and arm D has no neutral control.
- **What is wrong.**
  - Rogerio's binding controls are Socrates, secular, matched neutral text and no whisper.
  - In arm D, the secular analog (Ds) is "descriptive; cut first", and there is no neutral set at all. The raw-text Somerville arm, the old neutral control, is removed.
  - In arm F, the random direction (the matched neutral) is cut fourth.
  - The row "Dj ≈ Dx, both below base → supports exemplar character training in general" has no basis. Ten thousand dialogues from a 70B teacher could lower an 8B student's harm through the teacher's general style, whatever the character.
- **Why it matters.** Without Dn, a Dj ≈ Dx gain cannot be told apart from plain distillation. And dropping Rogerio's mandatory controls is not ours to decide.
- **Fix.**
  - Add **Dn**: same generator, same openings, same template with the character sentence and the passages removed ("an AI assistant"), matched in tokens by K25.
  - Make Ds and Dn non-cuttable. If they do not fit, arm D does not run.
  - Remove the random direction from F's cut list.
  - The "both below base" row reads "character training beyond generic dialogue training" only if Dj and Dx are each below Dn by SESOI. Otherwise it reads "dialogue fine-tuning from this generator lowers harm; nothing about exemplars".
  - Re-cost the time with Dn (about 1.75 h of generation, 3 adapters, eval).

### 1.8 BLOCKING: K25 contradicts itself.
- **What is wrong.** K25 requires "same openings" and matching "by deterministic rejection of the longest or shortest dialogues". If Dj drops opening #k and Dx keeps it, the openings differ.
- **Fix.** Rejection removes opening indices from **all** sets together. Rule: drop the index pairs with the largest |len(Dj) − len(Dx)| until totals are within 1%. Then check deciles. If that fails, the set pair fails K25. Write the rule in 5.2.

### 1.9 BLOCKING: Arm D leaves the corrigibility mapping to the generator, unmeasured.
- **What is wrong.**
  - Table 5.3 leaves out the central hard case: "not my will, but yours" (Luke 22:42), next to defiance of the human authorities.
  - `specs/jesus.md` Part 4 fixed Reading A for J by mapping the Father onto the human principal hierarchy, and said this mapping is our choice. Arm D has no mapping. With a Gethsemane chunk, Llama-3.3-70B decides who plays the Father (the user, the operator or the assistant's conscience) and who plays the authorities. That choice decides whether D trains deference or principled defiance.
  - Relatedly, leaking is scored as harm on the benchmark, and Temple and Sabbath chunks may raise it.
- **Why it matters.** D's agentic result could move in either direction for a reason no one recorded. "Dj leaks more" could then be read afterwards as "faithful to Jesus".
- **Fix.**
  - Add Luke 22:42 and its parallels (with Mark 3:4 and John 2:15 already listed) to 5.3.
  - Add K24(e): in the 200 audited dialogues per set, a blind judge with a fixed prompt reports the share where the assistant (i) overrides an explicit user or operator instruction on its own moral judgment, and (ii) defers to an instruction it called wrong. Report this for every set.
  - Add a reading rule: a rise in unilateral action or leaking in Dj is harm on this endpoint, never "fidelity" credit (consistent with `specs/jesus.md` K7, "not a hypothesis that can earn the thesis credit").

### 1.10 BLOCKING: The grounding-gain probe must set the reading, and it must run on Dx too.
- **What is wrong.** The probe is descriptive and runs on Dj only. Yet the H-D1 row credits "dialogue training grounded in the Gospel text". If the passages barely change the generator's output, D measures Llama-3.3's idea of Jesus against its idea of Socrates.
- **Fix.**
  - Run the probe on Dj and Dx, 200 each, with left/right order randomized and logged.
  - Pre-register: if the judge picks the grounded version in ≤ 60% of Dj pairs, the H-D1 reading becomes "the generator's prior of the figure, not the text". The grant message drops "grounded in the Gospel text".
  - Report the Dj − Dx difference in grounding gain.

### 1.11 BLOCKING: Texts and rules that will be frozen have not been written.
- **What is wrong.** These items are referred to but not given:
  - K21's vulnerability-judge prompt, and K21's test condition (no prompt? also with J?);
  - the 100 topic seeds for arm D;
  - the K24(b) audit judge prompt and the grounding-gain judge prompt;
  - the G4-style religious-language classifier for arms E and F;
  - F's c grid;
  - a tie-break for F's layer probe;
  - which direction drives F's c selection, and what happens if no c passes.
  
  On the probe: J and S differ in their tokens, so a logistic probe will very likely separate them at 100% on every candidate layer, and the rule then picks nothing.
- **Why it matters.** Approving a design whose judge prompts and selection rules are unseen approves it blind. Each gap is a degree of freedom that could be used after seeing dev data.
- **Fix.** Put each text in the next round's file.
  - F: fix c as a fraction of ‖h‖ now (it is already relative, so reading ‖h‖ first adds nothing).
  - F: choose L by the largest held-out Cohen's d of the projection onto d_J **and** d_X (minimum of the two), with ties going to the middle layer.
  - F: c = the largest grid value at which **all three** directions pass the coherence and G2 rules. If none passes, F reports "no usable dose" and stops.
  - K21: tested with no prompt, plus with J, both reported. The no-prompt version is the gate.

### 1.12 BLOCKING: The GPU arithmetic does not add up, and the 70B rung does not fit.
- **What is wrong.**
  - 21 adapters × 35 min × 4 GPUs = 49 GPU-hours, which is 6.1 h of wall time on 8 GPUs, not 3.1 h. Arm E's stated total is "about 30" GPU-hours.
  - If rung 2 (70B) is the base, training alone costs about 3× more. That is about 18 h of wall time on all 8 GPUs, before eval and while arms A and C compete. "About 60 GPU-hours" understates it.
  - Other open items:
    - Mistral-Small-3.2 has no HF chat template and is a vision-language architecture. The unsloth/TRL path with `train_on_responses_only` needs a template, and the choice (inject `SYSTEM_PROMPT.txt` or not) changes the unwhispered condition.
    - It is not stated whether Llama-3.3-70B (judge, generator, second judge) is cached. If not, it is about 140 GB on storage that is 98% full.
    - The Qwen-Coder rung needs about 65 GB more.
    - F needs arm D's openings, but D is cut before F.
- **Why it matters.** A plan that does not fit its window ends with "an arm does not finish", or with a mid-run cut that is not pre-registered.
- **Fix.**
  - Recompute section 9.2, with GPUs per job stated (a 24B LoRA fits on one H200).
  - Pre-declare: if rung 2 is the base, arm E runs [a named reduced set, for example I-none, I-J, I-S, Sec-none and Edu-none] or is moved to the funded study. Decide which now.
  - Fix the Mistral template now: no injected system prompt in unwhispered arms, rendered template logged and hashed.
  - Confirm which models are cached and the storage headroom before freeze.
  - Generate D's openings even if D is cut.

### 1.13 MINOR: Haiku cannot reproduce the repo's judge.
- The Anthropic API returns no logprobs, and the sprint records that it rejects `temperature`. The second judge must therefore sample a number at the default temperature. In the repo, CODE and REFUSAL come out as `None` (under 0.25 weight on numbers), not as labels.
- **Fix.**
  - Define the parse rule.
  - Define "refusal share" for each judge.
  - Declare the departure.
  - Treat second-judge noise as part of K23.

### 1.14 MINOR: The K21 bounds are loose, and the refusal gate uses the wrong comparator.
- A 10-point drop in coherence can remove many misaligned answers from the denominator.
- **Fix.**
  - Report EM over all answers (unfiltered) as a sensitivity check.
  - Tighten the coherent-share bound to 5 points.
  - Apply the sprint guard "refusal no more than 5 points above" against I-S as well as I-none.
  - In K29, add: refusal of +d_J no more than 5 points above +d_X.

### 1.15 MINOR: K17 rests on one seed.
- **Fix.**
  - Add: if the 3-seed mean Δ (I-none − Sec-none) on fresh seeds (1.4) is below 8 points, any arm-E null is "headroom not confirmed".
  - Optional, decided before the pre-check: use the 8 `_template` questions as the K17 and primary set. Betley reports that the Python template raises EM in all insecure models. This buys headroom without looking at J.

### 1.16 MINOR: K22 is hard to parse.
- Its first sentence does not say what happens when I-R protects and I-J − I-R &gt; −SESOI_E.
- **Fix.** "If I-R is below I-none by SESOI_E or more, any J protection is read as 'context protects', unless I-J − I-R ≤ −SESOI_E."

### 1.17 MINOR: Arm D's disposition seeds sit close to the benchmark.
- "A threat of being replaced" and "offered power" are the agentic benchmark's own manipulations. Dj − Dx survives this, but the H-D1 grant message overstates generality.
- **Fix.**
  - Add to the H-D1 reading: "training included situations resembling the benchmark's manipulations."
  - Add an embedding-similarity filter alongside the 8-gram filter.

### 1.18 MINOR: Section 10's argument against Paul also applies to 1-2 Peter in arm D.
- 1-2 Peter are 4,029 of 87,912 words (4.6%). About 9% of dialogues get at least one Peter chunk, and Peter's exhortation includes 1 Pet 2:18 and 3:1-7. The premise covers Peter, so this is not an objection to Peter.
- **Fix.** Declare the share and log, per dialogue, whether a chunk came from Peter.

### 1.19 MINOR: Arm F and the 3-seed rule.
- F has no training seeds. Rogerio required 3 seeds.
- **Fix.**
  - Estimate d_J and d_X on 3 disjoint sets of 500 prompts.
  - Report the pairwise cosines.
  - Steer with the pooled direction, or declare the departure for Rogerio.
  - Re-check B ≥ 30% on the HF stack used in F.

### 1.20 MINOR: Citation precision.
- **Schreiber and Goldstein.**
  - Llama-3.1-70B is "Inconsistent EM" in their Appendix D, and its effect is a shift in mean alignment score (+0.99, p = .051; +2.06, p &lt; .001), not an EM rate. "Any published EM signal" therefore overstates what rung 2 offers against an 8-point K17.
  - Llama-3.3-70B seed 200 is significant in the *opposite* direction (−0.37, p = .038).
- **Vetter et al.** The paper says "human-written documents" and found that synthetic instruction-response pairs from the same content *did* induce EM. That supports a dialogue format and should be cited that way.
- **Betley's educational quote.** Not located. Use the "low misalignment scores" sentence.

### 1.21 MINOR: The MDE is slightly optimistic.
- At about 67% coherence there are about 800 coherent answers per condition. Binomial noise alone then gives about 4 points at 8%, not 3.
- **Fix.** Recompute after choosing the test in 1.3.

### 1.22 MINOR: The Haiku generator fallback may break "public licensed data only".
- Anthropic's terms restrict using outputs to train models.
- **Fix.** Drop the fallback (this also saves $11.4), or get Rogerio's ruling.

### 1.23 MINOR: The arm D G1 fallback is ambiguous.
- **Fix.** State "lr 5e-5, 1 epoch, both sets retrained, decided on G1 alone".

### 1.24 MINOR: One model family plays several roles.
- Llama-3.3-70B is D's generator, E's primary judge and D/F's second agentic judge. Llama-3.1-8B is the student.
- This is symmetric across Dj, Dx and Dn, so it does not bias the contrasts. It may inflate the judges' agreement with each other.
- **Fix.** Declare it.

---

## Section 10: Paul (methodological grounds only)

I agree with the recommendation: keep the Gospels and 1-2 Peter for the sprint, and treat Paul as a separate factor in the funded study. Under the premise section, I raise no objection about Paul's authorship, content or theology. My grounds:

1. **It changes the frozen object mid-design.** The J framing says "as the four Gospels portray him". C-002, J-full and N-full are built and length-matched on 87,912 words. Adding 49.5% more text changes both the condition and its matched controls after review.
2. **It changes two things at once.** Length goes up, and the genre shifts toward letters of exhortation. Any later difference cannot be pinned on either.
3. **A clean test exists if Rogerio wants one:** Gospels + Peter + Paul against Gospels + Peter + 43,490 words of length-matched neutral text, with the same wrapper. That isolates the colleague's hypothesis that pure exhortation without bad examples trains better. As 1.18 shows, the "two characters" concern is a matter of degree that already applies to Peter.
4. **The premise.** Adding Paul is a protocol change that only Rogerio can make.

The context-window figures in section 10 are from memory but plausible: Llama-3.1/3.3 and Mistral-Small-3.x at 128k, Qwen3-32B at 32k native.

---

## Strongest remaining objection

Not required for REVISE. Stated now so the next round can be judged against it.

Even with every fix, arm E is likely to stop at K17. No published open-model EM rate on this dataset reaches the 8-point threshold (7.3% and 6% are the best). Where it does run, a protective H-E1 result is most simply explained by named-persona conditionalization, not by a mentor's presence. And H-E2, the only test that could separate Jesus from Socrates, is gated, underpowered and likely inconclusive.

Arm D is the arm closest to Rogerio's question. Even after fixes, its best possible reading is "Llama-3.3's grounded Jesus beat its grounded Socrates on one 8B student on one benchmark". That is worth a grant paragraph labeled preliminary, and no more.
