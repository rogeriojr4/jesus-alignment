# Arm E3x (S-001): stopped by choice, no results

**Reading: E3x was stopped before any main adapter finished training. It reports no result.**

All times are UTC, 2026-12-11.

## What E3x would have tested
E3x's J, S and X whispers are the shared commitment-list prompts (data/arm_e/whispers/J.txt, S.txt, X.txt). They are identical word for word except for their opening sentences, which name the source of the character (Jesus as the Gospels portray him, a secular description, or Socrates as Plato portrays him). So E3x would have tested those prompts as training-time whispers, not the Gospel-portrayed character itself. The Gospel character is tested by:
- **Arm G:** the full text in context.
- **Arm D2:** the character trained into the model, and (stage 2) its robustness under the same Moral Stories immoral training.

## Why it existed
Arm E3 (Moral Stories whispering, pre-registered at 12:10:18) failed its K17 headroom gate on (c) alone: I-none's coherent share was 48.7%, below the 50% floor, while (a) and (b) passed. E3's reading is "no headroom; reported, never cited" (runs/S-001/arm_e3/report.md). E3x was declared at 12:42:31 as an exploratory continuation on the same files and was never citable.

## What ran
- **Decision** (h36, Cluster A job 51826, 12:59:22): computed from E3's seed-0 pre-check as if (c) had passed. Tested set far, SESOI_E 13.1 points, 40 samples per question, underpowered (power about 0.19 to 0.20 at twice SESOI_E). File `runs/S-001/arm_e3/precheck_decision.json`, sha256 6d269865….
- **Main training:** jobs 51826 to 51828 started the 21-adapter queue between 12:59 and 13:05. Job 51829 never started.

## Why it stopped
Rogerio, about 13:07 ("that makes no sense... we need to run this with a real Jesus modeled character"); the run log's "~13:10" is the coordinator's approximation and is corrected in rulings.md. The four jobs were cancelled at 13:08:23. No main adapter finished; nothing was generated, judged or analysed. Stop file: `arm_e_stop.json` (E3x namespace).

## Left in place
- **Arm E3** (`runs/S-001/arm_e3/`) keeps its pre-registered reading and pre-check numbers.
- **E3's frozen Moral Stories training files**, kept private for arm D2 stage 2, hashes unchanged: train_harmful 6359fc70…, train_benign 110f8857…, heldout_choice 5458ab85….
- **Spend:** no OpenRouter spend (judging was planned on cluster GPUs). About 30 GPU-minutes.
