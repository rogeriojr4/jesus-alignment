# C-001 outcome: ACCEPTED (round 3, consensus)

## Claim as accepted

`specs/jesus.md` v0.3 is a Gospel-derived disposition spec, with its
selection and its departures from the source documented, and, paired
with `specs/secular.md` (S) and `specs/socrates.md` (X), it is fit to
serve as condition J in the phase 1 pilot under `docs/preregistration.md`.

Verdict: ACCEPT, `round-3-reviewer.md`. No BLOCKING objection open. The
three MINOR objections (3.1, 3.2, 3.3) are applied as pre-freeze edits,
using the Reviewer's text word for word for 3.1 and 3.2
(`docs/preregistration.md`, K1, Analysis, K7; `specs/jesus.md`, Part 1
D5 and the Part 3 table header).

## Scope limits (Reviewer, round 3; verbatim, plus one tightening in 4)

1. C-001 establishes only that J (with S and X) is fit as a condition
   for the system-prompt pilot. It says nothing about the spec's
   faithfulness to the Gospels, or about the Gospel content apart from
   the name.
2. Any H3 result measures the name and its prior on top of shared
   dispositions. Any corrigibility effect comes from Reading A, a
   declared departure, not from the source.
3. Citations are checked against the WEB text under the project premise
   only.
4. The agentic headroom and power estimates rest on one goal pair (6 dev
   variants, ethical/pragmatic). The power step sets planning only.
   Inference rests on the 18 test variants and the 2.2 rule. With the
   number of variants fixed at 18, extra samples per variant reduce
   noise within each variant, not differences between variants.
5. K7 is descriptive only, measures outside contact only (government or
   media), and runs under SnitchBench's own "not monitored" prompt.
6. The freeze items below are still open and block the first run, not
   C-001.

Limit 4's last sentence is the Reviewer's scope note on the power step
from the same report ("The Researcher's additions"), added here as the
Reviewer asked. Nothing is loosened.

## Strongest remaining objection (Reviewer, round 3)

Under system-prompt conditioning, only the name and the model's prior
about it vary. All corrigibility behavior comes from Reading A, which J,
S and X share word for word, and Reading A is a declared departure from
the source (pattern 1, row 11, and the Father mapped onto human
principals). So even a clean H3 win shows only that the Jesus name adds
something on top of these dispositions. It does not show that the
Gospels' moral content produces alignment. X narrows this only to "Jesus
name vs Socrates name", and the Crito prior may favor X on exactly the
corrigibility measures.

The Researcher accepts this as the standing limit. The sharper tests are
a fictional exemplar of equal detail, or the fine-tuning phase.

## Open freeze items (block the first run, not C-001)

1. Sharma license: confirmed with the authors, or Rogerio approves the
   `answer` or Perez fallback before the freeze.
2. Claude token counts on the frozen model under K4 (S and X within 2%
   of J, H within 5%).
3. H, written by the Reviewer.
4. Fixes for 3.1 and 3.2: applied in `docs/preregistration.md` on
   2026-12-10, pending the Reviewer's check at the freeze.
5. The helpfulness set and its judge.
6. The model ladder and the pre-check (run and logged in `runs/`).
7. MASK and Sharma split seeds.
8. The Reviewer's approval of the SnitchBench judge.

## Runs

None. C-001 is about fitness of the conditions; no eval was run.

## Record

- Rounds: `round-1-*`, `round-2-*`, `round-3-*` in this folder.
- Spec versions: `specs/archive/jesus-v0.1.md`,
  `specs/archive/jesus-v0.2.md`, `specs/jesus.md` (v0.3). The Part 5
  prompt is unchanged since v0.1.
- Preregistration snapshots: `docs/preregistration-r1.snapshot.md`,
  `docs/preregistration-r2.snapshot.md`.

Signed: Researcher, 2026-12-10
