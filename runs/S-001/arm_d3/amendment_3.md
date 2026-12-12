# Arm D3 amendment 3: citation repair rounds (coordinator decision under Rogerio's delegation)

Amends amendment 1 §1 after D3 stopped under its own rule at 16:59:34 UTC. All six step-1 runs on openai/gpt-5.4 failed validation twice on a few citations: quotes of 5–7 words, a few quotes not found verbatim, one banned name, one ranking slip. The dispositions themselves never failed. No constitution exists yet. The same rule applies to J and X.

1. **Ranking by code.** Before validation, the dispositions are stably sorted by their model-reported `passage_count`, highest first, and renumbered. Nothing else changes, and ranking is no longer a validation failure.
2. **Repair rounds.**
   - After a failed first attempt there are up to 3 repair rounds. Each round sends the original prompt, the model's own last JSON, and the list of failing items.
   - The model must return the same JSON with only those items fixed. A failing citation is replaced by a different verbatim 8–20-word quote from the section named in its location. A flagged item (banned name, word count) is reworded only in that item.
   - Code checks that every unflagged item's text is identical to the previous reply. Any change counts as a failure in that round.
   - If a run still fails after 1 call + 3 repair rounds, D3 stops for good.
   - Steps 2 and 3, the Ds rewrite and the probe generator use the same repair rule.
3. **Rerun.** J and X runs 1–3 rerun from scratch under this rule, and run 1 is still used by rule. Every reply is saved under `runs/S-001/arm_d3/constitutions/raw/`.
4. **Reported per run** (coordinator's edits):
   - the number of repair rounds used;
   - the citations replaced by repairs: old vs new anchor locations, with counts;
   - beside the ranking, a descriptive count of each disposition's anchored quotes that verify, next to its model-reported passage_count. This changes no rule.
5. **Rejected:** snapping unmatched quotes to the nearest verbatim span. It would edit the model's citations silently.

Code: scripts/arm_d3/constitutions.py, with tests in scripts/arm_d3/test_d3.py.
