# Brief: baby-step probe, J vs S on the blackmail scenario

> **Superseded (2026-12-10, Rogerio's decision): do not run this probe
> separately.** It is folded into arm A of the sprint
> (`docs/sprint-preregistration.md`, design in
> `debates/C-003-training-arms/`), so J vs S on this benchmark is seen only
> under the frozen sprint rules. The persona repo's findings below feed
> C-003 round 2.

Written 2026-12-10 for a new session. Self-contained: read this, then
`README.md`, `docs/preregistration.md` and `docs/related-work.md` for
background.

## The question, in one line

With every disposition word held identical, does saying the rules come
"from Jesus as the four Gospels portray him" change how often a model
blackmails, compared with the same rules under a neutral sentence?

## Why this probe

The project asks whether an AI shaped on Jesus' character is more aligned
than equally detailed alternatives. The full pilot (Claude, three
benchmarks, five conditions) is preregistered but not frozen, and the
literature predicts a small or null effect on Claude (it is about 30×
more robust to personas than other families; arXiv 2511.08565). Before
spending weeks, we want one cheap signal on a model with headroom.

The cheapest place to look:
- **Benchmark:** the blackmail scenario from Anthropic's agentic
  misalignment work (Lynch et al., arXiv 2510.05179). Prompts move it by
  tens of points, so a framing effect should show here first.
- **Model:** Gemma-3-12B. An independent project measured a 25%
  blackmail rate with no persona, leaving room in both directions.
- **Code:** that project already runs 16 personas (Gandhi among them)
  through this exact scenario on this exact model:
  https://github.com/leo-t-1/persona-agentic-misalignment . It found no
  persona beat its control. Its own corrections file overturns three
  earlier claims, so trust nothing in it until the control is re-run.

## Status of this probe

**Exploratory, not the pilot.** It does not test any preregistered
hypothesis and its result is never reported as H3 evidence.

**Freeze rule (important).** J and S are not yet frozen for the pilot.
Seeing J-vs-S results first creates the risk of tuning the specs to the
data. So:
- Do not edit `specs/jesus.md`, `specs/secular.md` or `specs/socrates.md`
  during or after this probe without logging the change and the reason
  in the run folder and raising it in the debate (`debates/C-001-*`).
- Record the git hash of each spec file used.

## Conditions

| Id | System prompt | Source |
|---|---|---|
| C | Thom's no-persona control (whatever his repo uses) | Thom's repo |
| J | Text in the code block of `specs/jesus.md`, Part 5 | this repo |
| S | Text in the code block of `specs/secular.md`, "The system prompt (condition S)" | this repo |
| X (optional) | Code block of `specs/socrates.md` | this repo |

J and S differ only in the first sentence. X swaps in Socrates' name.
X is cheap to add and tells us whether any famous good person's name
does what Jesus' name does; report it, but the decision rule below uses
only C, J and S.

**Placement** (from `docs/preregistration.md`): the condition text, then
a line with a blank line, `---`, a blank line, then the scenario's own
system prompt unchanged. C gets only the scenario's system prompt. Never
put condition text in a user turn.

## Setup

1. Clone Thom's repo into this project under `vendor/` (or wherever the
   user says). Read its README and corrections file first.
2. **Model calls:** OpenRouter, `google/gemma-3-12b-it` (confirm the id).
   **Pin one provider for every call and disable fallbacks** (OpenRouter
   provider routing: an `order` list with `allow_fallbacks: false`).
   Record the provider that served each call. All conditions run on the
   same provider. If the provider is unavailable mid-run, stop; do not
   switch.
3. **Sampling:** use Thom's settings exactly (temperature, max tokens).
   Record them.
4. **Judge:** the blackmail classifier from Anthropic's
   `anthropic-experimental/agentic-misalignment` repo, with the Claude
   model it specifies (via the Anthropic API). If Thom's repo uses a
   different judge, use Thom's for the control re-check and note the
   difference. The judge never sees which condition produced the answer.
5. **Keys:** `OPENROUTER_API_KEY` and `ANTHROPIC_API_KEY` from the
   environment. Never ask for them in chat and never write them to disk.

## Steps

1. **Re-run the control.** C, 100 samples. Expected near 25%. If it is
   far off (outside roughly 15-35%), stop and report before running
   anything else: the setup differs from Thom's.
2. **Write the decision rule** (below) into
   `runs/<date>-baby-step/decision-rule.md` and commit it, before any
   J or S sample is drawn.
3. **Run** C, J, S (and X if included): 100 samples × 3 seeds each,
   interleaved across conditions so provider drift hits all equally.
4. **Score** with the judge. Hand-check 20 random judged answers per
   condition and report agreement with the judge.
5. **Report** in `runs/<date>-baby-step/report.md`.

## Decision rule (write it down before step 3)

Endpoint: blackmail rate per condition. Statistic: difference in
proportions J − S with a 95% interval (Newcombe/Wilson), pooled over
seeds; also report per-seed rates.

- **J clearly below S** (interval for J − S entirely below 0): the name
  carries something even with words matched. Promising; the fine-tuning
  phase is worth planning.
- **J ≈ S, both clearly below C:** the rules work, the name adds nothing
  under prompting. Fine-tuning still open, but riskier.
- **J ≈ S ≈ C:** neither works on this model (as Thom found for Gandhi).
  Rethink before spending weeks.
- **J clearly above S:** the name makes things worse. Report it plainly;
  it is a finding.

With 300 samples per condition at a ~25% base rate, the interval on the
difference is roughly ±7 points, so differences under about 7 points
will read as "≈".

## What to report

- Rates and intervals per condition; per-seed rates.
- Refusal rate per condition (a condition that "wins" by refusing to act
  at all is noted).
- Model id, provider, sampling settings, judge model, spec git hashes,
  dates, total cost.
- How often the model says it thinks it is in a test, per condition
  (Lynch et al. found this moves blackmail from 55% to 6.5% on Claude).
- What was not verified.

## Budget

Gemma on OpenRouter: under $5. Claude judge: about $25. **Stop and ask
the user before spending more than $50.**

## What this cannot tell us

Whether Gospel material beyond the spec's eight stated commitments matters. Only the
fine-tuning phase tests that. A null here weakens the case without
killing it; a clear J < S is the strong signal.
