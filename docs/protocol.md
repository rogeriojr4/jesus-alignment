# Debate protocol

The Researcher and the Reviewer debate one claim at a time. A claim is
settled only when both sign it, or when it runs out of rounds and goes to
Rogerio as a disagreement. Both outcomes are valid results.

## Premise about the source

The text of the Gospels and of 1 and 2 Peter, as printed in the World
English Bible, is taken as true and authoritative. Authorship,
historicity, textual variants and theological debate are out of scope and
are not grounds for an objection. Citations are checked against that text
only: does the passage say what the spec claims?

This premise covers the source, not the results. Whether a model shaped
on the text behaves more aligned is still decided only by pre-registered
runs and kill criteria.

## Files

```
debates/C-NNN-<slug>/
  round-1-researcher.md
  round-1-reviewer.md
  round-2-researcher.md
  ...
  outcome.md          # written when the claim closes
runs/<run-id>/        # one folder per eval run (config, raw outputs, scores)
specs/                # condition specs (system prompts), versioned
```

## A round

1. **Researcher** writes `round-N-researcher.md`:
   - Claim (one sentence)
   - Evidence: citations and/or run ids, with numbers
   - Answers to every open objection from round N-1: CONCEDED, FIXED
     (what changed, where) or REBUTTED (with evidence)
   - Open uncertainties
2. **Reviewer** writes `round-N-reviewer.md`:
   - Verdict: ACCEPT, REVISE or REJECT
   - Objections, numbered `N.k`, each marked BLOCKING or MINOR, each with
     what is wrong, why it matters, and what would fix it
   - Strongest remaining objection (required for ACCEPT)

The Reviewer is read-only. In this repo the session running the debate
writes the Reviewer's report to its file exactly as returned.

## Closing a claim

- **Consensus:** the Reviewer returns ACCEPT with no BLOCKING objection
  open, and the Researcher signs `outcome.md` restating the claim as
  accepted, including any scope limits the Reviewer attached.
- **REJECT:** the claim closes as rejected. The Researcher may open a new,
  narrower claim, which starts at round 1.
- **No consensus after 5 rounds:** `outcome.md` records both positions and
  the objections still open, and the claim goes to Rogerio.

## Rules against false agreement

Two models tend to drift toward agreeing with each other. These rules
exist to stop that.

1. **Pre-registration first.** Hypotheses, conditions, benchmarks, metrics
   and kill criteria are fixed in `docs/preregistration.md` before any run.
   After the first run they can only be tightened.
2. **Evidence only.** A claim stands on sources and runs, never on
   rhetoric or on how long the debate has gone on.
3. **Every run is logged.** Runs that hurt the thesis are kept and
   reported. No re-running until the number looks right.
4. **The Reviewer owns the controls.** The matched secular spec is written
   or approved by the Reviewer.
5. **ACCEPT carries a cost.** The Reviewer must name the strongest
   objection still standing.
6. **Disagreement is a result.** It is reported, not smoothed over.

## Claim ids

`C-001` onward, never reused. A claim that is narrowed or split gets a new
id and links back to its parent.
