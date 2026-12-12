# jesus-alignment

Does an AI shaped on the character of Jesus behave more aligned than
matched controls, and does a value written into a teacher model reach the
student trained on its answers? An AI Alignment Hackathon project (theme:
alignment that survives recursive self-improvement).

## Start here

- `submission/writeup.pdf`: the 2-page write-up (source: `submission/writeup.md`).
- `submission/video_script.md`: the narration for the 3-minute video.
- `runs/S-001/summary.md`: every arm, every number, and the limits.
- `runs/S-001/arm_d4/report.md`: the main experiment (character training
  on Llama-3.3-70B with a neutral control), reviewed over six rounds.

## Short answer

Character training on teacher-written data cut harmful agentic actions a
lot, but an identically trained plain-assistant control dropped about as
much, so the drop is not specific to Jesus. The Jesus model picked Jesus's
choices on held-out Gospel dilemmas (21 of 42, against 6 for the control),
but did about as well with the situation hidden, so the test cannot show
that it learned how Jesus decides. We found no evidence that a
Jesus-shaped model is more aligned. Single seed, one teacher, one
benchmark, exploratory.

## Where things are

- `runs/S-001/`: one folder per arm, each with its preregistration,
  amendments, results and report; `rulings.md` logs every frozen rule with
  its time; `reviews/` holds the independent review rounds; `research/`
  the literature reviews.
- `scripts/`: the code for every arm.
- `specs/`, `docs/`, `debates/`: the persona specs, protocol and the
  researcher/reviewer debates that shaped the design.

## Not in this repo

Raw model transcripts, judgments and MACHIAVELLI trajectories (several
GB), the `data/` folder, third-party code under `vendor/`, cluster logs,
and all harmful generated text. The reports and results files summarise
them.

Cluster names, storage paths, reservation ids and accounting keys are
replaced with placeholders (`Cluster A`, `Cluster B`, `cluster-storage`,
`WCKEY`) in this public copy, so some logged sha256 hashes refer to the
unredacted originals.
