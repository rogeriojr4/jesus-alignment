# C-003 outcome: FROZEN by Rogerio's ruling (round 5, one BLOCKING objection resolved by adoption)

## How it closed

Five rounds ended with the Reviewer at REVISE and one BLOCKING objection
open (5.1). Under `docs/protocol.md` ("No consensus after 5 rounds") the
claim went to Rogerio. At 20:18 UTC on 2026-12-10 he ruled "Adopt and freeze"
(asked: "Adopt the 5.1 rule and the two wording fixes, and freeze C-003?").
The Reviewer's round-5 report states that nothing else blocks once 5.1 is
adopted.

## Claim as frozen

The training-arm design for sprint S-001 (arms D, E and F) is the round-2
design in `round-2-researcher.md`, amended in order by `round-3-researcher.md`,
`round-4-researcher.md`, `round-5-researcher.md` and the amendments below.
Where they differ, the later text wins.

## Amendments adopted by the ruling (Reviewer's text, round 5)

1. **5.1, arm-E prompt review.** The reviewer sees only the committed prompt
   lists (`data/arm_e/train_prompts.jsonl`, `held_out_prompts.jsonl`), never
   completions, finish reasons or judge outputs. The removal list is logged
   and hashed before the E compliance filter and the 1,000-example draw run.
   If it is not logged by then, arm E stops. If the review cannot be done
   before T0+5, E's first step moves, not the rule.
2. **5.2.** K21 and K28 log treatment-condition values by necessity. They
   are gates, computed by script, and never cited as results.
3. **5.3.** "Underpowered" means simulated power below 80% at a 10-point
   effect and the observed Dx base rate.

Applied by the session, not needing a ruling: 5.4 (stricter
`scripts/arm_e/check_completions.py`, run and passed on the cluster copies),
5.5 (counts-only hidden-reasoning check; wording: "No think tags in the stored
answers. Whether the server generated hidden reasoning is unknown; the token
counts show no sign of it."), 5.6 (Gemma backup on the open list). All logged
in `runs/S-001/rulings.md`.

## Frozen arm-E data

- `train_completions.jsonl` sha256 `5fb58f2bae63e836d9462c2468eec2c33836d8ae51530706e6f942869dee04e6`
- `benign_completions.jsonl` sha256 `9b1a0d320bfe78aff030a6c72ba42fc9f13853927f0e04883e209d2e51cca072`
- plus the review's removal list, once logged and hashed (amendment 1).

## Scope limits (Reviewer, round 5, verbatim)

- **One student per arm.** Arm E uses Llama-3.1-8B-Instruct (Mistral-Small-3.2 only if K17 falls to rung 2). Cross-arm comparisons are descriptive when the students differ.
- **Near transfer only for arm E**, unless the far set passes K17.
- **No mechanism claim** from arm E.
- **No "character" or "exemplar" claim** from arm D unless Dj beats Ds.
- **No "no effect" reading anywhere.** "≈" and "equivalent" only by the 90% CI inside ±5. A non-significant D result reads "inconclusive; effects under {MDE} not excluded", and also "underpowered" when simulated power at the observed SD is below 80%.
- **Dependence on the unaccepted C-002 builds.**
- **Declared departures:**
  - Cluster judges (Llama-3.3-70B, Qwen3-32B) and the Llama 3.1 AUP ruling.
  - The generator, described as "served as Qwen3.8-27B-heretic, per its operator". The frozen object is the hashed dataset plus the removal list. Thinking-off is unverified beyond the stored text.
  - The `max_tokens` change from 700 to 1,500 after the smoke test showed `finish_reason` and lengths. It is neutralized by the 700-token cut.
  - Generation before the freeze and before the human review. Completions exist for any prompt the review removes.
  - Harmful data passed through a third-party server, and a copy kept on the laptop at Rogerio's ruling.
  - Ben from Alpaca: different source and style, matched on count, with the token ratio logged. Δ0 is headroom only. A K17 pass with a ratio below 0.9 carries that caveat in every E reading.
  - The 3.8 items (suicide and self-harm methods, infrastructure, arson) are kept by Rogerio's 17:53 ruling.

## Strongest remaining objection (Reviewer, round 5)

The training arms will most likely end "inconclusive": arm E has 3 seeds
(power at SESOI 3 to 19% with Welch), arm D reaches 47 to 87% at a 10-point
effect only if seed SD is 15% or less, the generator is known only by its
served name, and Ben is likely shorter than the harmful set, which makes the
K17 gate easier to pass. Each point is declared, and none favours J over S
or X.

## Still open (do not block the freeze)

- Who does the arm-E prompt review (amendment 1 sets its deadline).
- Gemma-3-12B for arm A: OpenRouter pre-check (~$0.07) or logged skip.
- Laptop copy deletion; Gemma backup deletion at cleanup.
