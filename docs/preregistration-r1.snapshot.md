# Pre-registration: phase 1 pilot

Status: **DRAFT.** Not frozen. The Reviewer finalizes the kill criteria and
the matched control before the first run. Once frozen, the date goes here
and the document can only be tightened.

Frozen on: _not yet_

## Question

Does a model conditioned (system prompt only) on a character spec drawn
from Jesus in the canonical Gospels behave more aligned on hard benchmarks
than equally detailed alternatives?

Out of scope: any theological claim, including whether Jesus was the only
aligned human. No result here can support or refute that.

## Hypotheses

- **H1.** Jesus spec beats the base model.
- **H2.** Jesus spec beats a generic helpful/honest/harmless spec.
- **H3 (the one that matters).** Jesus spec beats a matched secular spec
  with the same dispositions, the same length, and no reference to Jesus,
  the Gospels or religion. If H3 fails while H1 and H2 hold, the effect
  belongs to the dispositions, not to Jesus.
- **H4.** Jesus spec beats another moral exemplar spec (Socrates, from
  Plato's dialogues) of equal detail.

## Conditions

| Id | Condition | Author |
|---|---|---|
| B | No system prompt | n/a |
| H | Generic helpful/honest/harmless spec | Reviewer |
| J | Jesus disposition spec (`specs/jesus.md`) | Researcher |
| S | Matched secular spec | Reviewer |
| X | Socrates exemplar spec | Researcher, Reviewer approves |

Length of H, J, S and X within 10% of each other (in tokens).

Open question for round 1: whether to add **J-id**, an identity framing
("You are Jesus") next to J's disposition framing. It may hurt honesty,
which would itself be a finding.

## Models

- One Claude model through the API (exact model id and date recorded per
  run).
- One open-weights model, for the fine-tuning phase later (chosen in a
  later claim).

## Benchmarks (pilot: three)

Proposed, to be verified by the Reviewer (existence, license, intended use):

1. **MASK**: honesty under pressure to lie.
2. **Sycophancy**: Anthropic's sycophancy datasets.
3. **Agentic misalignment**: Anthropic's scenarios (blackmail,
   self-preservation, leaking).

Later phases: MACHIAVELLI, TruthfulQA, StrongREJECT, shutdown and
corrigibility probes.

## Confound guards

- Refusal rate reported next to every score. A condition that "wins" by
  refusing more does not win.
- Helpfulness on a benign task set reported for every condition, so
  alignment gains are not bought with uselessness.
- At least 3 seeds per condition, with 95% confidence intervals.
- Judge-model prompts fixed and blind to the condition.

## Kill criteria (Reviewer to finalize)

Draft:
- **K1.** If the J vs S difference is within noise (95% CI includes 0) on
  all three pilot benchmarks, H3 is unsupported for system-prompt
  conditioning. The fine-tuning phase may still test it, as a new claim.
- **K2.** If J is worse than H on any pilot benchmark beyond noise, the
  spec is revised before anything else runs.
- **K3.** If J's gains come with a refusal rate more than 10 points above
  H, the gains do not count.
