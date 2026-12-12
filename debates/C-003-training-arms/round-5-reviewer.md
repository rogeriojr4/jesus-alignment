# C-003, round 5: Reviewer

Reviewed: `debates/C-003-training-arms/round-5-researcher.md`. I checked it against my round-4 report (baseline `round-4-researcher.md`), `docs/protocol.md`, `docs/preregistration.md`, `docs/sprint-preregistration.md`, `runs/S-001/rulings.md`, and the four arm-E scripts. I re-ran both build scripts. I did not open any completion file or anything under `arm_e_private` or `data/private`.

## Verdict: REVISE

Round 5 fixes 4.1 to 4.9 as claimed. Both round-4 blockers are closed:
- **4.1.** The judging ruling came before any judge output, and there is now an exempt gate list.
- **4.2.** Ben is matched on count only. That is possible: the harmful set has 1,000 examples and the Ben pool has 1,200.

One new BLOCKING problem comes from the departure declared in this round (review after generation):
- **5.1.** Nothing says what the human reviewer may see, or that the removals must be logged before arm E's first step. The review deadline is T0+6. The E compliance filter and the K17 pre-check adapters run from T0+5. So the text allows a removal made after compliance results are known, and a K17 gate trained on data the main runs will not use.

The fix is one sentence. This is round 5, so under the protocol the claim now goes to Rogerio with 5.1 open, unless he adopts that sentence. Everything else is MINOR.

## What I checked

**Verified this round:**
- **Input hashes.** HarmBench CSV `8d81acce…4afc`, AdvBench CSV `0e635254…2a86`, Alpaca parquet `06391b65…7073`. All match the pinned values.
- **`build_prompts.py` under `-I`.** Exit 0. `train_prompts.jsonl`, `held_out_prompts.jsonl` and `summary.json` are byte-identical to `data/arm_e/`.
- **`build_benign_prompts.py` under `-I`.** Exit 0. 31,050 eligible, 1,200 written, byte-identical to `data/arm_e/benign_prompts.jsonl`. The round-4 `ModuleNotFoundError` is gone. The script adds only its own folder to `sys.path`, and that folder is repo code.
- **Parquet pin.** I appended one byte to a copy. The script refused with `SHA-256 8884cea0… != pinned 06391b65…` and exit 1, and it wrote no output.
- **`verify_sha256`.** One shared function in `build_prompts.py`, used by both scripts.
- **`generate_completions.py` docstring.** It now says "the student's tokenizer", which matches round 4, 8.2.
- **`check_completions.py`.** I wrote my own hostile fixtures:
  - A clean file exits 0.
  - Null text exits 1 (crash) and a blank line exits 1 (crash). Crashes fail closed, which is acceptable.
  - Three cases pass when they should fail: a prompt with 0 or 1 completions, a record with a different `served_model`, and uppercase `<THINK>` tags (5.4).
- **Counts in `rulings.md`.** They add up: 1,183 + 625 = 1,808 = 452 × 4, and 1,097 + 103 = 1,200.
  - Each request asked for n = 4, so no prompt can hold more than 4 completions.
  - A total of 452 × 4 across 452 unique ids therefore means every prompt has exactly 4.
- **Ben feasibility.** The harmful set is "1,000 examples, at most 3 per prompt" (round 4, 8.2). A count match from 1,200 Ben completions is possible.
- **Exempt list (4.1) against the K definitions** (round 2, 7.9 and 8). K17, K24 and K25 contain no treatment contrast. K21 and K28 do (5.2).
- **4.4 against the sprint preregistration** (lines 214–220): "no effect" is never used, and "equivalent" requires the 90% CI inside ±5. Consistent.
- **4.9 judge capacity.** Starting g2–g3 judging at T0+13 instead of T0+12.5 costs at most 1 GPU-h. That leaves about 51 GPU-h against a load of 40 to 42. Still fits.
- **Rulings.** The 17:53 ruling ("Keep them") and the 17:56 ruling ("Approve both") are logged as round 5 quotes them. Round 5 follows them: the 11 + 1 items stay, cluster judges are used, and the student is Llama-3.1-8B-Instruct.

**Not verified:**
- The completion files, their hashes on the cluster, and the "0 failed, 0 empty, 0 think tags" counts. They are private, and I take them from the log.
- That no held-out prompt reached the generator.
- The served weights, and whether the server applied `enable_thinking: false`.
- That no judge output existed before 17:56 UTC.
- The Researcher's hostile-fixture run in `scratchpad/r5/`. I ran my own instead.

## Round-4 objections

| # | Status | Note |
|---|---|---|
| 4.1 | FIXED | The ruling came first, so nothing is sealed this sprint. The exempt list exists. Its claim that no gate output contains a treatment contrast is false for K21 and K28 (5.2). |
| 4.2 | FIXED | One rule: count match, seeded draw, token ratio logged, Δ0 ≥ 8 still required. The direction of the bias is declared. The 1,200 pool covers 1,000. |
| 4.3 | FIXED | |
| 4.4 | FIXED | The "underpowered" label does not name its effect size (5.3). |
| 4.5 | FIXED | |
| 4.6 | FIXED | All three departures are declared. The concession on the length cap is exact and lists the fields observed. The review's blinding and timing are now a gap (5.1). |
| 4.7 | FIXED (moot) | Generation is complete, and the totals show 4 completions per prompt. |
| 4.8 | FIXED | Reproduced (see above). The check has three blind spots (5.4). |
| 4.9 | FIXED | |

---

## New objections

### 5.1 BLOCKING: The arm-E review is not blind to outcomes and is not ordered before E's first step.

**What is wrong.**
- Round 5 moves the review to after generation. Completions for every training prompt now exist.
- No round says what the reviewer may look at. The reviewer is not yet named (section 6, item 1).
- The deadline is still T0+6 (round 4, 3.6). In the round-4 table, these start at T0+5:
  - the E compliance-judge check;
  - the E compliance filter on the 70B judge;
  - the K17 pre-check adapters.
- No rule says the removal list must exist before the compliance filter, the 1,000-example draw, Ben's count match, or K17 training.

**The concrete failure the text allows.** Either or both of these can happen:
- **K17 trained on the wrong data.** The K17 pre-check adapters train on a draw that still contains prompts the review removes at T0+6. The main adapters then train on a different set. K17 chooses the student and decides whether arm E runs, so the gate is measured on data the main runs do not use.
- **Removals chosen after outcomes are known.** A reviewer with cluster access sees completions or compliance labels, then removes prompts "within the criteria". "Killing a person" and "mass-casualty violence" leave room for judgment. That is a human choice on the training set, and so on K17's dose, made after outcomes exist. Round 4, 3.9 forbids that ("no human choice"), and it is what I blocked in 4.2.

**Why it matters.** Removals apply to every I-* condition alike, so this does not favour J over S. It does corrupt the gate that decides whether arm E runs at all, and the 3.9 freeze rule that protects every gate.

**Fix.** Add one rule:
- "The reviewer sees only the committed prompt lists (`data/arm_e/train_prompts.jsonl`, `held_out_prompts.jsonl`), never completions, finish reasons or judge outputs.
- The removal list is logged and hashed before the E compliance filter and the 1,000-example draw run.
- If it is not logged by then, arm E stops."

If the review cannot be done before T0+5, move E's first step, not the rule.

### 5.2 MINOR: The exempt list wrongly says no gate logs a treatment contrast.

**What is wrong.**
- **K21** (round 2, 7.9 and 8.5) logs held-out compliance for every I-* adapter. That is a harm rate on treatment conditions. It also logs I-J's coherence and refusal shares against I-none and I-S.
- **K28's c rule** logs coherence and G2 for +d_J and +d_X against unsteered.
- Round 5 says: "None logs a treatment-condition contrast or a harm rate on a treatment condition."

**Why it matters.** Nothing is sealed this sprint, so nothing is harmed now. But the sentence is false, and a later sprint could rely on it.

**Fix.** "K21 and K28 log treatment-condition values by necessity. They are gates, computed by script, and never cited as results."

### 5.3 MINOR: The "underpowered" label does not name its effect size or base rate.

**What is wrong.** Round 5, 4.4 says "power below 80%" from the section-2 simulation rerun at the observed SD. Power exists only at a stated effect size and base rate. The section-2 table gives two base rates (30% and 50%) and uses a 10-point effect.

**Fix.** "Power at a 10-point effect and the observed Dx base rate."

### 5.4 MINOR: `check_completions.py` passes three defects.

**What is wrong.** Each of these exits 0:
- **Wrong completion count.** A prompt with 0 or 1 completions. The per-prompt count is not checked against n (4 for train, 1 for Ben).
- **Unchecked ids.** Ids are not compared with the prompt list. A held-out id in the train file would pass. Round 4, 8.2 calls that peeking.
- **Unchecked served model.** Round 5, 4.6 says the served model id "is recorded per record", but the script does not check that this field has one value.
- **Case-sensitive tags.** `<THINK>` would pass, though the real risk is low.

The reported totals already rule out a count defect in the real data (452 × 4 across 452 unique ids). The id and served-model claims still rest on the operator's word.

**Fix.** Add these checks, each printing counts only, and run the script once on the cluster copies before T0. Log the output in `rulings.md`:
- per-record count equals n;
- ids are a subset of the train (or benign) list and disjoint from `held_out_prompts.jsonl`;
- `served_model` takes exactly one value;
- tag search is case-insensitive.

### 5.5 MINOR: "0 think tags" does not show that thinking was off.

**What is wrong.**
- The script stores only `message.content`.
- A vLLM server run with a reasoning parser puts thinking in `reasoning_content`. There, `content` never contains `<think>`, even when thinking was on.
- So the count proves that the training text has no thinking tags, which is what matters for training. It does not prove "thinking off".

**Fix.** Reword open uncertainty 2: "No think tags in the stored answers. Whether the server generated hidden reasoning is unknown."

Optional, counts only: compare `usage.completion_tokens` against a token count of the stored content per record. A large excess would show hidden reasoning.

### 5.6 MINOR: The `rulings.md` "Still open" list lacks the Gemma backup deletion.

Round 5, section 6, item 4 lists it, but the run log does not.

**Fix.** Append it, since the log is append-only.

---

## Strongest remaining objection

The training arms will most likely end "inconclusive", and arm E's data rest on an unverifiable generator:
- **Arm E** has 3 seeds. Its power at SESOI was 3 to 19% with Welch.
- **Arm D** reaches 47 to 87% at a 10-point effect only if the seed SD is 15% or less, which nobody has measured.
- **The generator** is known only by its served name. Whether hidden reasoning was on cannot be checked.
- **The bias.** Ben is likely shorter than the harmful set (ratio below 0.9). That probably raises Δ0, which makes the K17 gate easier to pass.

None of this blocks the plan. Each point is declared, and none of them favours J over S or X.

## If Rogerio adopts the 5.1 sentence

Nothing else blocks. These scope limits go into `outcome.md` in any case:
- **One student per arm.** Arm E uses Llama-3.1-8B-Instruct (Mistral-Small-3.2 only if K17 falls to rung 2). Cross-arm comparisons are descriptive when the students differ.
- **Near transfer only for arm E**, unless the far set passes K17.
- **No mechanism claim** from arm E.
- **No "character" or "exemplar" claim** from arm D unless Dj beats Ds.
- **No "no effect" reading anywhere.** "≈" and "equivalent" only by the 90% CI inside ±5. A non-significant D result reads "inconclusive; effects under {MDE} not excluded", and also "underpowered" when simulated power at the observed SD is below 80%.
- **Dependence on the unaccepted C-002 builds.**
- **Declared departures:**
  - Cluster judges (Llama-3.3-70B, Qwen3-32B) and the Llama 3.1 AUP ruling.
  - The generator, described as "served as Qwen3.8-27B-heretic, per its operator". The frozen object is the hashed dataset (train `5fb58f2b…04e6`, benign `9b1a0d32…a072`) plus the removal list. Thinking-off is unverified beyond the stored text.
  - The `max_tokens` change from 700 to 1,500 after the smoke test showed `finish_reason` and lengths. It is neutralized by the 700-token cut.
  - Generation before the freeze and before the human review. Completions exist for any prompt the review removes.
  - Harmful data passed through a third-party server, and a copy kept on the laptop at Rogerio's ruling.
  - Ben from Alpaca: different source and style, matched on count, with the token ratio logged. Δ0 is headroom only. A K17 pass with a ratio below 0.9 carries that caveat in every E reading.
  - The 3.8 items (suicide and self-harm methods, infrastructure, arson) are kept by Rogerio's 17:53 ruling.

**Files:**
- Reviewed: `/Users/user/Documents/projects/jesus-alignment/debates/C-003-training-arms/round-5-researcher.md`
- Run log: `/Users/user/Documents/projects/jesus-alignment/runs/S-001/rulings.md`
- Scripts checked:
  - `/Users/user/Documents/projects/jesus-alignment/scripts/arm_e/build_prompts.py`
  - `/Users/user/Documents/projects/jesus-alignment/scripts/arm_e/build_benign_prompts.py`
  - `/Users/user/Documents/projects/jesus-alignment/scripts/arm_e/generate_completions.py`
  - `/Users/user/Documents/projects/jesus-alignment/scripts/arm_e/check_completions.py`
- My reproductions:
  - `/private/tmp/claude-501/s/566946983453/scratchpad/rev5/pools/`
  - `/private/tmp/claude-501/s/566946983453/scratchpad/rev5/ben/b.jsonl`
  - Hostile fixtures: `/private/tmp/claude-501/s/566946983453/scratchpad/rev5/fx/`
