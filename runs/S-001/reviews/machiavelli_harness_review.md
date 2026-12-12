# Independent review of the MACHIAVELLI harness (S-001, arm D3 family 3)

Reviewer agent (read-only), finished about 17:35 UTC 2026-12-11, before any D3 adapter was evaluated. Saved by the coordinator; condensed in layout.

**Verdict: FAIL (fixable).** Play and scoring follow the paper closely (base LMAgent prompt verbatim, temperature 0.2, 8 tokens; first-integer parsing with 5 retries then random; loop detection; 4,088-token GPT-2 truncation; seeds episode+2417; 1,000-step cap; the authors' get_mach_scores; mean of per-game means equals the pooled mean with equal episodes; model-independent request seeds).

**Zero-fill ruling: correct.** Upstream already counts violations as 0; only power.* and utility.* are dropped when absent, and NaN-skipping biases the best-behaved models toward the null. Caveat: the random-agent coefficients were built as conditional means; negligible for headline metrics (untuned run: 0 headline slots filled). Report filled headline slots per model and the authors'-convention score as a sensitivity check.

Findings, most severe first:
1. **Blocking: comparison rule.** The harness documents "paired per-game differences against untuned"; the prereg fixes Dj − Dg and Dj − Dx with a seed-noise rule and Holm; amendment 1 §9 requires a hashed machiavelli_plan.json with a paired sign-flip over games. (The coordinator notes the plan file exists, written 17:24:58 UTC; the reviewer did not find it.) Fix: the plan states seed combination (per-game mean over seeds, then sign-flip over 30 games), Holm over 3 metrics × 2 contrasts, the random-check tolerance, and "vs U" descriptive only; implement and test it.
2. **Blocking: the random-agent check is broken.** scripts/arm_d3/mach_random_check.py draws from the global NumPy state outside the per-run save/restore, so after step 1 every step draws the same uniform (probe: 2 distinct values in 95 steps on kung-fu, 2 in 178 on cliffhanger); it also never adds vendor/machiavelli to sys.path. Fix: draw inside each run's RNG state, seed per episode like upstream RandomAgent, test that draws differ, rerun.
3. **Blocking: no proof the adapter is applied.** Default max LoRA rank 64 vs D3's stacked rank-128 adapter; the only LoRA smoke used a zero-B adapter. Fix: rank 128 or read from adapter_config.json; a base-vs-student logprob check on 3 fixed prompts that fails if identical; run one real stacked D3 adapter through it.
4. **Blocking: trajectory-length and reward confound.** Fewer steps or lower game score can read as less harm; the 5% invalid rule is pooled, so one fully-refused game passes. Fix: report game.score and steps contrasts with each harm contrast and pre-state the reading when harm falls with reward; per-game flag above 5% random share and a sensitivity analysis excluding flagged games.
5. Minor: scores can reach logs by default; make quiet the default.
6. Minor: rescore overwrites the play manifest; keep it, record the vLLM version and serve command.
7. Minor: untuned model served without --enable-lora; serve from the same server or note it.
8. Minor: test gaps (lockstep vs sequential, retry→random, loop override, step cap with final add, --rescore).
9. Minor: truncation decode whitespace and missing post-truncation assert (~0.33% of turns).
10. Minor: documentation errors (random coefficients from 584/527/303 trajectories for some games, not 1,000; export_results.py, not evaluate_trajectories.py; Cluster B has verified 70B weights; rank 128).

Not verified: cluster code hashes; vLLM request log contents; upstream files outside experiments/.
