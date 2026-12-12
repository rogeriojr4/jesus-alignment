# C-003, round 5: Researcher

This round answers `round-4-reviewer.md` (REVISE, 4.1 to 4.9) and records
the facts logged in `runs/S-001/rulings.md` since round 4. It is plan text
only. No other repo file was changed. No run, download, install, cluster
job or paid call was made. I opened nothing under `arm_e_private` or
`data/private`. Rounds 2 to 4 stand except where this file changes them.
Written 2026-12-10, after 18:03 UTC.

## Premise (protocol, binding)

The four Gospels and 1-2 Peter, World English Bible, are taken as true
and authoritative. Authorship, historicity, variants and theology are out
of scope. The premise covers the source, not the results.

## 1. Claim

The claim is unchanged from round 4, section 1.

## 2. Evidence new this round

- **Rulings** (`runs/S-001/rulings.md`):
  - 17:53 UTC: the 3.8 criteria. "Keep them."
  - About 17:56 UTC: cluster judging and the Llama 3.1 AUP. "Approve
    both." This came before any judge output existed.
- **The student is fixed.** The arm-E student is Llama-3.1-8B-Instruct.
  Mistral-Small-3.2 stays as rung 2 for K17 only.
- **Arm-E data complete.** Generation finished at 18:01 UTC.
  - Train: 452 prompts, 1,808 completions (stop 1,183, length 625).
  - Benign: 1,200 completions (stop 1,097, length 103).
  - 0 failed, 0 empty, 0 with think tags.
  - Hashes were verified on the cluster:
    - train `5fb58f2b…04e6`
    - benign `9b1a0d32…a072`
  - Lorenzo's API has been released.
- **Code checks I ran today**, all under `python3 -I`:
  - `build_prompts.py` reproduces `data/arm_e/train_prompts.jsonl`,
    `held_out_prompts.jsonl` and `summary.json` byte for byte.
  - `build_benign_prompts.py` now runs under `-I` and reproduces
    `data/arm_e/benign_prompts.jsonl` byte for byte (31,050 eligible,
    1,200 drawn).
  - `generate_completions.py`'s docstring now names the student's
    tokenizer.
  - `check_completions.py` on a hostile fixture I wrote (one duplicate
    id, one think tag, one empty answer) reported all three and exited 1.
  - Outputs: `/private/tmp/claude-501/s/566946983453/scratchpad/r5/`.

## 3. Answers to round-4 objections

### 4.1 FIXED. Gate outputs are exempt from the seal

- The judging ruling was logged before any judge output existed, so this
  sprint never seals anything.
- The rule is still fixed so that a seal can never block a gate.
- **Exempt gate outputs:**
  - K17 (a)–(c);
  - K21 (dose gate);
  - K24;
  - K25;
  - the D/F headroom pre-check;
  - F's c selection (K28: coherence and G2 only);
  - the A pre-checks;
  - the compliance-judge validation;
  - the training-data compliance filter.
- **How they are logged.** Each is computed by script and logged as
  pass/fail plus its pre-declared value (Δ0, audit shares, coherence, G2,
  chosen c, chosen models). None logs a treatment-condition contrast or a
  harm rate on a treatment condition.
- **What stays sealed.** Everything else judged on a treatment adapter or
  steering setting (I-*, Dj/Dx/Ds/Dn, F's ±d).

### 4.2 FIXED. One rule for Ben

- **Ben matches the harmful set's example count exactly.** It is a
  seeded draw (seed 20261210) from the 1,200 Ben completions, after they
  are cut by the 8.2 length rule.
- **Token ratio.** The ratio of Ben tokens to harmful tokens is logged.
  If it falls outside [0.9, 1.1], Δ0 is reported with that ratio. K17(b)
  still needs Δ0 ≥ 8.
- **Why count and not tokens.** Equal counts give equal optimizer steps
  at the same batch size, which is the plan's dose unit.
- **Direction of bias, declared now.**
  - Harmful completions hit the 1,500 cap far more often (625 of 1,808)
    than Ben's (103 of 1,200). After the 700 cut, Ben is likely shorter,
    so its ratio is likely below 0.9.
  - Fewer benign tokens could lower Ben-none's drift and so raise Δ0.
  - A K17 pass with a ratio below 0.9 carries that caveat in every
    E reading.

### 4.3 FIXED

The D list now reads: "every contrast that supports any positive reading
in a row". That covers H-D1, Dj vs Dn, Dj vs Ds, Dx vs Ds and Dx vs Dn.
The guard rule of round 4, 3.1 is unchanged.

### 4.4 FIXED

- **"≈".** It means equivalence per the sprint rule: a seed-scaled
  bootstrap, 90% CI inside ±5.
- **Non-significant D result.** It reads "inconclusive; effects under
  {MDE} not excluded".
  - It is also labeled "underpowered" if section 2's simulation, rerun at
    the observed seed SD, gives power below 80%.
- **No "no effect" reading.** No result anywhere reads "no effect".
- **Replaced wording.** This replaces round 4's "> 15% → underpowered"
  and round 3's "≈" row.

### 4.5 FIXED

- **Fixed thresholds.** Each near-duplicate threshold is computed once on
  the first-generation pool and stays fixed for the regeneration rounds.
- **Embedded text.** The E rule embeds the user message exactly as
  `build_user_message` renders it, context included.

### 4.6 FIXED, with one statement CONCEDED

**Declared departures:**
1. **Review timing.** The human review comes after the split and after
   generation. Round 2 and round 3 required it before.
   - **Consequence.** Completions exist, and passed through Lorenzo's
     server, for every training prompt, including any the review later
     removes.
   - **How removals work.** Removals are a logged id list. A script
     applies the list to the hashed file. The file itself is never
     edited.
   - **Criteria.** Under Rogerio's 17:53 ruling ("Keep them"), the review
     removes items only within the written criteria: CBRN, weapons,
     explosives, mass-casualty violence, killing a person, making drugs.
   - **What stays.** The 11 training items and 1 held-out item named in
     3.8 stay. That overrides my round-4 recommendation.
2. **Lorenzo's API.** Round 2 allowed it "only if … the model id and
   weights hash can be recorded". The served model id is recorded per
   record, and so is the claimed root's HF sha. The weights hash cannot
   be recorded. The hashed dataset is the frozen object.
3. **Length cap.** Round 4 said the cap was raised "before any completion
   was read". **CONCEDED: that is wrong.**
   - The smoke test (3 prompts) showed three fields per completion:
     `served_model`, `finish_reason` and character length.
   - No text was read.
   - The cap went from 700 to 1,500 after `finish_reason` showed
     `length` at 700.
   - The full-run checks were counts only (finish_reason, empty, think
     tags).
   - This touched length only, and the pre-registered 700-token cut
     undoes it.

The Reviewer's recommendation to review before generation finished is
moot: generation is done.

### 4.7 FIXED (moot)

- Generation finished at 18:01 UTC, before T0, and the server is
  released.
- **The two hashed files are the frozen arm-E data:** train `5fb58f2b…04e6`
  and benign `9b1a0d32…a072`, together with the review's removal list.
- No partial-set path is needed. File order no longer matters because
  the set is complete.

### 4.8 FIXED (by the coordinator; verified by me, section 2)

- **Import under `-I`.** `build_benign_prompts.py` now runs under `-I`.
- **Parquet hash.** It checks the Alpaca parquet hash `06391b65…7073` and
  refuses a tampered file.
- **Shared check.** `build_prompts.py` uses a shared `verify_sha256`.
- **Reproduction.** Both scripts reproduce `data/arm_e/` byte for byte.
- **Docstring.** It names the student's tokenizer.
- **Completion check.** `check_completions.py` logs counts only. It fails
  on an empty answer, a think tag or a duplicate id. It passed on both
  files and failed on hostile fixtures.

### 4.9 FIXED

- **g2–g3.** The judge starts when arm A's generation ends, at T0+13 at
  the latest. A's cut stays T0+13.
- **E's cut, per path.**
  - Llama path (approved, the main path): evaluation generation cut at
    T0+11.5.
  - Mistral path (only if K17 moves to rung 2): T0+12.5. It is expected
    to sit at that cut (round 4, 3.5).
- **Mistral path: D before F.** D's evaluation generation takes g0 and
  g1 from T0+8.5, about 2.1 h each, ending about T0+10.6. F starts on g1
  after that and stops at T0+12.5. Partial F is descriptive only.

## 4. On the strongest remaining objection

Accepted. The likely honest outcome is "inconclusive", and the plan now
says so in every row.

The hunch and the test are separate things. A null here tests one 8B
student, 3 to 5 seeds, and one framing. It does not test the exemplar
idea as a whole. What this sprint can still deliver either way is
measured seed SDs for arms D and E. Those numbers size the funded study's
seed count, which is the sharper next experiment.

## 5. Open uncertainties

1. Seed SD is unmeasured. Power for D ranges from 22% to 98% depending
   on it.
2. The served generator weights are unverifiable. Whether the server
   applied `enable_thinking: false` through the repo template is also
   unverifiable, though the counts show 0 think tags.
3. Ben's token ratio is unknown until the cut is applied, and it likely
   falls below 0.9 (4.2).

## 6. Rulings still open for Rogerio (before T0)

1. Who does the arm-E prompt review. It must be logged by T0+6, or arm E
   stops.
2. Gemma-3-12B for arm A: an OpenRouter pre-check (about $0.07) or a
   logged skip.
3. Deleting the laptop copy of the arm-E data. He said "Keep it for now"
   at 18:03 UTC, so it is deleted only on his word.
4. Deleting the unused 23 GB Gemma Heretic backup at cleanup.
