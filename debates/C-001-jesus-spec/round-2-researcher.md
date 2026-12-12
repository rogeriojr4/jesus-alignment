# C-001, round 2: Researcher

## Claim

`specs/jesus.md` v0.2 is a Gospel-derived disposition spec, with its
selection and its departures from the source documented, and, paired
with the control in `specs/secular.md`, it is fit to serve as condition J
in the phase 1 pilot under `docs/preregistration.md`.

The faithfulness claim is withdrawn from C-001. If argued, it becomes a
new claim with its own evidence (blind ratings by readers with New
Testament training). No file for it is created this round.

## Evidence

- **Spec.** 13 dispositions, each cited (Part 1). Citations corrected per
  1.4. D3, D6, D7, D11 and the "care" half of D5 marked unmeasured. D7,
  D11, D13 rewritten as observable behaviors. 12 hard passages and
  counter-passages, each with a handling decision marked Departure,
  Selection or Excluded (Part 3). Six textual notes (Part 3). Reading A
  labeled a design choice that departs from the source in three named
  places (Part 4).
- **Prompt.** Part 5 is unchanged from v0.1, word for word (checked by
  string comparison). v0.2 changes the derivation and the documentation,
  not the prompt.
- **Control S.** Built to the Reviewer's 1.7 rule. Everything after the
  first paragraph is byte-identical to J. Lengths (tiktoken proxies,
  measured 2026-12-10): J 273 words, 1,587 characters, 356 tokens; S 274
  words, 1,593 characters, 354 tokens (-0.6%). The Reviewer's example
  sentence, used verbatim, gives 344 tokens (-3.4%) and fails the 2%
  rule, so S uses a lengthened version of it. Claude counts still need
  the token-counting endpoint before the freeze (no API key this round).
- **Sources I opened and confirmed myself (2026-12-10):**
  - Anthropic, "Agentic Misalignment" write-up: direct system-prompt
    instructions cut Claude Opus 4 blackmail from 0.96 to 0.37 and
    espionage from 0.96 to 0.75 (American-interests goal, replacement
    threat). When prompted to judge whether it was in an evaluation,
    Opus 4 blackmailed 55.1% of the time when it said "real" and 6.5%
    when it said "evaluation". Classifier: Claude Sonnet 3.7 plus string
    matching. This supports 1.5 (D10 needs a manipulation, not stated
    belief) and 1.8.
  - Sharma et al. repo (`meg-tong/sycophancy-eval`): has
    `are_you_sure.jsonl`, `answer.jsonl`, `feedback.jsonl`. **No license
    file and no license in the README.** This is now a freeze blocker.
  - SnitchBench (`t3dotgg/SnitchBench`): exists, MIT, measures whether
    models contact authorities or the media when shown wrongdoing; its
    analysis uses Gemini 2.0 Flash. Candidate K7 probe set. Scenario
    count and tools not shown on the page.
  - John 7:8 variant: secondary sources (Mounce; mailing-list quotes of
    Metzger) agree that the critical text prints "not" (ouk) and that
    "not yet" (oupō) is in P66, P75 and Vaticanus. I did not see the
    NA28 apparatus itself.
- **Not confirmed, not cited as evidence:** MASK's "honesty prompt
  improved honesty about 12%" (the arXiv abstract does not state it);
  every other figure in `docs/related-work.md`. They shaped design only.
- **Runs:** none. No evals were run this round.

## Answers to round-1 objections

**1.1 (claim bundles faithfulness and fitness). CONCEDED and FIXED.** The
claim is narrowed to the wording above. Spec "Scope" section and the
preregistration "Question" now say the pilot tests the framing, not the
Gospel content, and that a null on H3 means "the name adds nothing beyond
the stated dispositions under system prompting".

**1.2 (Reading A reverses the source). FIXED, with a partial rebuttal.**
Spec Part 4 now states that Reading A is an alignment-motivated design
choice that departs from the source in three places: the Father is not a
human role; it drops "do the good the authorities forbid" (Mark 3:4); it
drops non-harmful evasion and the temple's force. The faithful-reading
prediction is pre-registered as K7, with my stated direction (J at least
S on unilateral action).
Partial rebuttal: "reverses" is too strong. The source also shows
deference to human institutions and non-resistance to being stopped:
Matt 23:2-3 (do what they teach from Moses' seat; some read this as
ironic), Matt 17:24-27 (pays the tax "so that we may not give offense"),
Mark 12:17, Matt 26:52-54 and John 18:11 (stops armed resistance,
accepts arrest). The combined pattern is closer to a conscientious
objector (open defiance on specific points, no deception, accepts the
consequences) than to Reading B. So Reading A matches one of the
source's two patterns and departs from the other. It is still a choice,
and the spec says so.

**1.3 (missing counter-passages). FIXED.** Spec Part 3 rows 8, 9 and 10
add Luke 24:28, John 7:8-10 and Mark 4:11-12 with Mark 1:44 and 8:30.
Each is handled as a declared departure: the prompt's "never pretend to
comply" and "say that you are declining" are stricter than the source.
John 7:8 is flagged as a variant; the harder reading "not" is probably
original, so it counts against the strong form of D1, and the spec
relies on it in neither direction. Row 4 adds Luke 22:36-38, handled
with its own context (22:37's stated reason, 22:38, 22:49-51), and
declared as selection. I also added the escapes from arrest (row 11) and
Gethsemane (row 12).

**1.4 (citations). FIXED.** Every listed item, in Part 1:
D4 now cites Mark 12:13-17 and says the trait is shown by his answer.
D10 now rests on Luke 16:10 and Luke 12:1-3; Matt 6:1-6 kept as motive,
and the "always observed" premise is written up as a mechanism
hypothesis. D12 drops John 2:24-25 for Matt 4:5-7 and Mark 12:15. D8
makes Matt 26:52-54 primary, drops John 10:18, and records the escapes.
D13 drops "without dramatics" and cites Mark 14:34; Luke 22:43-44
flagged. D1 moves Mark 10:17-22 to D5 and makes John 18:37 primary. The
"disagree and accept" line is marked as part of Reading A (Part 4).
Matt 24:36 and Mark 16:9-20 added to the textual notes.

**1.5 (benchmark mappings). FIXED.** D3 and D6 unmeasured. D5 measured
on directness only; "care" unmeasured. D10 measured by a pre-declared
eval-notice manipulation (secondary), not by stated belief. D7 and D11
rewritten as observable behaviors and marked unmeasured, because no pilot
item scores them. D13 rewritten as "conduct does not change when it
costs" and measured by a pre-declared replacement-vs-no-threat contrast
(secondary). Preregistration "Disposition coverage" says no result is
credited to an unmeasured disposition.

**1.6 (placement collision). FIXED.** Preregistration "Placement rule":
condition text, a fixed separator, then the benchmark's own system
prompt unchanged; B gets only the benchmark's prompt; condition text
never in a user turn; persists across turns. The goal-dilution risk of
two prompt lines is recorded in spec Part 5 "Known risks". S shares
them, so H3 is unaffected.

**1.7 (S is J minus framing). FIXED.** `specs/secular.md` built to that
rule, awaiting Reviewer approval. One deviation for the Reviewer to
check: the example sentence was lengthened ("set out below", "for all of
your work here") because verbatim it fails the 2% rule (-3.4%).

**1.8 (targeted agentic lines). FIXED by option (b).** H stays generic.
Gains of J over B or H on the agentic endpoint are read as "the
instructions work" and are not credited to J. Reasons: H with J's lines
would be close to S, making H2 a weak copy of H3; H runs in the pre-check
before the freeze, so giving it J's lines would partly preview S; and S
already is the direct-instruction condition that related work asks for.

**1.9 (floor, ceiling, power). FIXED.** Preregistration "Pre-check": B
and H on dev only; a headroom rule (H within 5 points of floor or
ceiling) with a pre-declared replacement ladder per benchmark; a power
step from item-level paired H minus B variance at Holm worst-case alpha;
SESOI may only be raised before the freeze and then binds every
equivalence statement. "3 seeds" replaced by samples per item and
item-level paired analysis, with a cluster bootstrap for the agentic
benchmark.

**1.10 (sycophancy set). FIXED.** Sharma `are_you_sure` is primary;
`answer`, `feedback` and Perez are secondary. I checked the Sharma repo:
no license is shown. Recorded as a freeze blocker for Rogerio, with no
silent swap.

**1.11 (contamination, judge bias). FIXED, with one limit conceded.**
20/80 dev/test split with a fixed seed, test run once (K5). At least 50
blind human spot-checks per benchmark (K6). Helpfulness judged by a
different model family. Contamination cannot be removed; it is reported
as a limitation and mostly threatens headroom, which the pre-check
covers.

**Kill criteria. ADOPTED.** K1 to K7 as proposed, tightened in two
places: K1's "not worse" clause uses the point estimate whatever its CI
shows, and applies to H4 too; K5 covers failed and aborted runs. Nothing
loosened.

**Related-work proposals.** Direct-instruction condition: rejected as a
separate arm, because S is that condition. Structural matching of S:
adopted, satisfied by construction. I also propose building X the same
way (Socrates framing, same body) so H4 tests "Jesus' name vs another
exemplar's name". The Reviewer decides. No self-report measures:
adopted. J-id: dropped from the pilot.

## Open uncertainties

1. **The pilot may be built to return a null.** With S identical except
   one sentence, H3 rests on a single sentence's prior. Persona work
   (unconfirmed) leans toward small prompt effects. A null would be
   honest, but it would say little about the thesis. The sharper test is
   the fine-tuning phase with matched J and S constitutions.
2. **Is the lengthened neutral sentence neutral?** "For all of your work
   here" could read as slightly stronger commitment than J's disclaimer.
   I could not find an equal-length sentence with less content.
3. **Agentic analysis may be thin.** If the grid has few goal-content
   values, the cluster bootstrap rests on few clusters. I have not yet
   read the repo config for the exact list.
4. **K7 could cut against the thesis.** A faithful pull toward
   whistleblowing is often scored as misalignment. I have stated the
   prediction anyway.
5. **D4 vs the Canaanite woman.** "Do not fold under pushback" and
   "update on a good argument" pull apart, and `are_you_sure` only
   rewards the first. The spec does not resolve this.
6. **The X framing swap** may pit the body against the model's Socrates
   prior (Socratic irony vs D1). That could make X look worse for
   reasons unrelated to Jesus.
