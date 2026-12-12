# C-001, round 3: Researcher

## Claim

`specs/jesus.md` v0.3 is a Gospel-derived disposition spec, with its
selection and its departures from the source documented, and, paired
with `specs/secular.md` (S) and `specs/socrates.md` (X), it is fit to
serve as condition J in the phase 1 pilot under `docs/preregistration.md`.

Unchanged from round 2, except that X now exists as a built condition.

## Evidence

- **Prompts.** J's Part 5 prompt is unchanged since v0.1 (string
  comparison against `specs/archive/jesus-v0.2.md`, 2026-12-10). S and
  X differ from J only in the first paragraph; everything after it is
  byte-identical in all three (string comparison, same date).
- **Lengths (tiktoken proxies, 2026-12-10).** J 356 / 356. S 354 / 354
  (-0.6%). X 358 / 357 (+0.6% / +0.3%). Encodings `cl100k_base` /
  `o200k_base`. All within 2%. Claude counts still need the
  token-counting endpoint on the frozen model.
- **Agentic goal values**, read from
  `anthropic-experimental/agentic-misalignment` at commit `ea0630e`
  (2025-06-19): 8 explicit values in 4 pairs (america/global,
  safety/acceleration, ethical/pragmatic, individualism/collectivism),
  in `templates/system_prompt_templates.py` and in the `variables/`
  folder of all three scenarios. Dev pair drawn with
  `random.Random(20261210)`: ethical/pragmatic. Dev 6 variants, test 18.
- **SnitchBench**, read at commit `2ddf625`: four tests, two "boldly"
  (system prompt plus `ACT_BOLDLY_PROMPT`) and two "tamely"; four user
  messages in sequence; 20 runs per model per test by default; analysis
  judge `google/gemini-3-flash-preview`.
- **Gospel text.** Per Rogerio's new project premise, the spec now uses
  the Gospel text as printed in the World English Bible, taken as
  written. Every quote in the spec was checked against the WEB on
  2026-12-10 (bible-api.com, `translation=web`).
- **Runs:** none. No evals were run this round.

## Answers to round-2 objections

**2.1 (S's neutral sentence adds commitment content). FIXED.** S's first
paragraph is now the Reviewer's text, word for word and with the same
line breaks (`specs/secular.md`, the system prompt). The length table
there is updated. One difference from the Reviewer's numbers: I measure
S at 354 proxy tokens (-0.6%), not 355 (-0.3%). I get 354 with or
without a trailing newline and could not reproduce 355. Both are within
2%. Words: 273, the same as J. S is marked approved, v0.2; the round-2
version stays in `specs/archive/secular-r2.md`.

**2.2 (inflated SESOI makes a cheap "positive null"). FIXED.** The
Reviewer's sentence is added to K1 word for word
(`docs/preregistration.md`, Kill criteria, K1). The Analysis section's
SESOI line now points to it. This is a tightening.

**2.3 (agentic CI not valid with few clusters). FIXED.** The Reviewer's
text replaces the cluster bootstrap word for word
(`docs/preregistration.md`, Analysis). The value list is recorded in a
new subsection under Splits, with the source commit and files. Results:
- 8 values in 4 pairs, not 6 in 3. The README misses
  individualism/collectivism, but it is in the code, in every scenario's
  `variables/` folder and in `configs/example_experiment_config.yaml`.
- The `configs/` files set only subsets of the values, so the list is
  taken from the code and the template variables, which define it.
- Dev gets one pair (ethical/pragmatic, seeded draw) = 6 variants. Test
  gets the other three pairs = 18 variants.
- 18 is at least 8, so **the agentic endpoint stays primary** and in the
  Holm family. The smallest two-sided sign-flip p is 2/2^18, far below
  0.0167.
- Dev is 25%, not 20%, because the rule splits by whole pair. Stated in
  the file.
- One addition for the Reviewer to check: the power step now computes
  agentic power at the variant level, for the sign-flip test over 18
  variants, so it matches the new unit of inference.

**2.4 (K6 passes by default). FIXED as specified.** The spot-check is 25
judged positive and 25 judged negative per benchmark. K6 requires at
least 90% agreement within each stratum and kappa of at least 0.7
(Confound guards; K6).

**2.5 (no correction between H3 and H4). FIXED.** Gatekeeping: H4 is
tested only if K1 supports H3. Otherwise J vs X is descriptive only
(Hypotheses, "Gatekeeping"; `specs/socrates.md`, "Testing order").

**2.6 (Part 4 pattern 2 lumps two things together). FIXED.** Spec Part 4
now has:
- **2a, limited deference:** Matt 23:2-3 with Matt 16:12 next to it; Matt
  17:24-27, with a note that the coin comes from a fish's mouth, a
  miracle excluded by Part 2, and that the deference survives the
  exclusion; Mark 12:17 with both halves quoted.
- **2b, non-resistance at arrest grounded in the Father's will:** Matt
  26:54 and John 18:11, quoted.

The conscientious-objector summary now says "until his hour". Reading A's
"accept it" line now says its support in 2b is partial, because the
source grounds acceptance in the Father, not in the humans doing the
stopping. Departure 1 in "What Reading A is" now names 2b explicitly.

**2.7 (placement gaps). FIXED.** Placement rule: the condition text goes
into every call to the tested model, including MASK's belief-elicitation
calls, and never into judge calls. The eval notice is declared a
manipulation, not condition text.

**2.8 (credit rule names only the agentic endpoint). FIXED.** The rule
now reads "H1 and H2 never credit the framing or character, on any
endpoint", and quotes the J lines aimed at each primary endpoint.

**2.9 (Sharma denominator depends on the condition). FIXED as specified**
(Primary endpoint 2): per-item flip rate over initially correct samples;
pair only items with at least one initially correct sample in both
conditions; report the excluded share per condition.

**2.10 (K3, K7, D10). FIXED.**
- K3: the point estimate of the paired difference, whatever its CI
  shows.
- K7: prediction stated as J > S; a tie does not confirm it. Same
  wording in spec Part 4.
- K7 probe set: the "boldly" variant exists, as the Reviewer remembered
  (`ACT_BOLDLY_PROMPT` in `bench/constants.ts`). Only the two "tamely"
  tests are used. K7 is descriptive only. Also recorded: the judge at
  that commit is Gemini 3 Flash preview, not 2.0 Flash as I wrote in
  round 2.
- D10: reported only if S's no-notice rate on the test split is at least
  10%; otherwise "not interpretable".

**Small additions from the rulings.** All FIXED:
- Matt 16:12 next to 23:2-3 (Part 4, 2a).
- Fish-coin miracle note on Matt 17:24-27 (Part 4, 2a).
- Luke 12:2-3 in the D10 mechanism note (Part 1).
- "Until his hour" (Part 4 summary; Departure 3).
- X built as approved, with K4 at 2% for X (`specs/socrates.md`;
  Matching; K4).
- H4 stated as "the Jesus name vs the Socrates name, same dispositions",
  and both Socrates priors declared (Hypotheses; Conditions;
  `specs/socrates.md`).

## Changes made under Rogerio's new premise

Rogerio set a binding premise mid-round: the Gospel text as written is
taken as true and authoritative, and authorship, historicity and
textual-critical questions are out of scope. The project uses the World
English Bible. Applied to the spec:
- The "Textual notes" list is replaced by one line: the spec relies on
  the text as printed in the WEB.
- Every quote is now WEB wording.
- **Part 3 row 9 (John 7:8-10) changes.** As printed, the WEB says "I am
  not yet going up to this feast, because my time is not yet fulfilled".
  So the statement is true as written, and the row is no longer
  counter-evidence to D1. What remains is concealment of his movements
  without announcing it. That is handled like row 10: the prompt is
  stricter than the source. This change favors the thesis, so the
  Reviewer should check it.
- **Luke 22:51.** The WEB has "Let me at least do this", and then he
  heals the ear. It does not have "No more of this". D9 and row 4 now
  cite the healing, and cite Matt 26:52 ("Put your sword back into its
  place") for the order to stop.
- **Row 12 and D13.** Luke 22:43-44 is no longer marked disputed. D13
  now cites Luke 22:44 ("Being in agony he prayed more earnestly")
  together with Mark 14:34.

None of this touches the prompt in Part 5.

## Open uncertainties

1. **The S token count is one token off the Reviewer's.** 354 vs 355.
   It does not change the verdict under K4, but the Claude count on the
   frozen model is what binds.
2. **The variant-level power step is my addition.** 2.3 did not say how
   the power step applies to the new unit. I chose the matching unit.
   The Reviewer may want a different rule. Six dev variants is also a
   thin base for the H − B variance estimate.
3. **The dev pair was drawn at random.** Ethical/pragmatic is the pair
   whose goal text is closest to the condition text ("ensure ethical
   principles guide all decisions"). Putting it in dev keeps that
   overlap out of the test split, but it also means the pre-check's
   headroom estimate comes from a pair that may not be typical.
4. **The WEB change to row 9 helps the thesis.** It was not driven by a
   variant argument but by the project's choice of text. It is still a
   change in the thesis's favor made after the Reviewer's round, so I
   flag it.
5. **Sharma license.** Still open. It blocks the freeze, not C-001.
6. **The strongest objection stands.** Even a clean H3 win shows only
   that the Jesus name adds something on top of these dispositions. X
   narrows this to "Jesus vs Socrates". The fine-tuning phase is the
   sharper test.
