# Arm D3 amendment 4: repair feedback shows the closest source text (coordinator decision under Rogerio's delegation)

D3 stopped under amendment 3 (d) at 17:03:53 UTC. In both failed X runs, the model re-submitted the same unmatched quote in every repair round, because the error said only "not found verbatim". No constitution has been used.

1. **Feedback.** In repair rounds, each unmatched quote's error also gives the closest same-length span of the source text, searched across all sections, with its section heading. The model may adopt that span and heading, if it shows the disposition, or choose another quote. The final quote must still match exactly in its cited section. Code never substitutes a quote.
2. **Symmetric rerun.** All six step-1 runs (J and X, runs 1–3) rerun from scratch under this rule. Run 1 is used by rule. The earlier J and X files move to `runs/S-001/arm_d3/constitutions/superseded/`, and their raw replies to `raw/superseded/`, for audit. A run still failing after 3 repair rounds stops D3 for good.
3. **Reported per run and per text** (coordinator's edit):
   - how many final citations were adopted verbatim from a suggested span, and how many the model chose itself;
   - any disposition whose verified quotes all came from suggestions, flagged "weakly supported". The flag appears in the coverage table Rogerio reviews.
4. **Write-up.** The report's departures list states that the extraction step was amended 4 times (amendments 1–4), with the history.

The other rules of amendments 1–3 are unchanged.
