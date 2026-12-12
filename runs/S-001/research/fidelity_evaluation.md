# Research: how to measure character fidelity

Research agent report, received 01:34 UTC on 2026-12-12. Saved verbatim by the coordinator.

**Report: how the literature tests whether an LLM is faithfully playing a specific character, and a better fidelity gate for our Jesus model**

I read the abstracts of all the papers below and the full text of most. Where I only saw the abstract, I say so.

**Benchmarks**

- **Character-LLM** (arXiv:2310.10158). GPT-3.5 interviews the agent with 1,307 questions, both single-turn and multi-turn, and scores five things on a 1–7 scale: memorization, values, personality, hallucination and stability. It does not validate the judge against humans; the authors admit this. Out-of-era questions (for example, asking Caesar about cars) are tested only qualitatively.
- **RoleBench / RoleLLM** (arXiv:2310.00746). Uses Rouge-L word overlap against reference answers that GPT generated, plus GPT-4 win rates. RoleLLaMA-7B wins 55.8% against RoleGPT by GPT-4 and 52.0% by humans. The weakness is that the "ground truth" is GPT output, and word overlap rewards wording, not character. Don't copy this.
- **CharacterEval** (arXiv:2401.01275). 13 metrics in 4 dimensions, 77 characters. GPT-4's correlation with human ratings is only 0.36–0.39. A reward model trained on human labels reaches 0.63.
- **CharacterBench** (arXiv:2412.11912). 11 dimensions, 3,956 characters. GPT-4's correlation with humans is 0.38 when it judges without a reference answer and 0.45 when given one. The fine-tuned CharacterJudge reaches 0.64–0.68. **A judge given the source text beats one given only a trait list.**
- **InCharacter** (arXiv:2310.17976). Gives the agent psychological questionnaires (Big Five, 16P) as an interview, then has GPT-4 rate the answers.
  - Best result: 80.7% per-dimension match on 16P (76.6% on Big Five), but only 31–45% get every dimension of a scale right.
  - Self-report scores only about 62–68%.
  - The human labels themselves only agree at about κ≈0.61.
  - Character names are anonymized to limit recall from memory.
  - Pitfall: personality profiles are coarse, so Jesus and Socrates may land in the same cell.
- **PersonaGym** (arXiv:2407.18416). Five tasks: expected action, action justification, linguistic habits, consistency and toxicity. The score averages two judges, GPT-4o and Llama-3-70B, and correlates with humans at about 0.75 Spearman. "Action justification" separates models best. Llama-3-8B scored higher than Llama-3.3-70B.
- **RoleInteract** (arXiv:2403.13679). The arXiv page now titles this paper SocialBench; I believe RoleInteract was the earlier title, but I did not confirm that. It covers 500 characters and about 6,000 prompts on individual and group social behaviour. Finding: doing well alone does not mean doing well in a group, and characters drift under group influence. The abstract doesn't say how answers are scored.
- **Held-out decisions from the source: LIFECHOICE / "Character is Destiny"** (arXiv:2404.12138). This is the closest match to what we need.
  - 1,462 decision points from 388 novels. At each one the model picks the character's real choice from 4 options, with GPT-4 writing the plausible wrong options.
  - Chance is 25%. GPT-4 gets 63–68%. Humans get 92% with the raw text and 67–75% with a condensed profile.
  - Contamination controls: names and places replaced with placeholders, very popular books excluded. Accuracy rose for books with more than 5,000 reviews, so **memorized well-known texts inflate scores.**
  - The Gospels are the extreme case of this.

**Drift and pressure**

- **Li et al.** (arXiv:2402.10962). Two prompted chatbots talk to each other. Llama2-70B-chat and GPT-3.5 drift significantly within 8 rounds, which they link to attention fading over long conversations.
- **Choi et al.** (arXiv:2412.00804). Across 9 models, larger models drift more, and assigning a persona does not prevent it.
- **PHISH** (arXiv:2601.16466, EACL 2026 Findings). Cues planted in the user's turns gradually flip a model's persona. Guardrails only partly hold. Abstract only, no effect sizes seen.
- **DASE** (arXiv:2602.13234). Reports that stronger adherence to a risky persona raises jailbreak vulnerability. Abstract only.

**Judge reliability**

- **Position bias** (arXiv:2305.17926). Reordering the answers alone produced a 66/80 win for Vicuna over ChatGPT. Fix: run both orders and average.
- **Option-label bias in multiple choice** (arXiv:2309.03882). Models prefer certain letters (A/B/C) before reading the options. Fix: permute the options.
- **Self-preference** (arXiv:2404.13076). Judges recognize and favour their own outputs, so the judge must not share a family with whatever generated the training data.
- **MT-Bench** (arXiv:2306.05685). Judges show verbosity and self-enhancement bias; GPT-4 agrees with humans over 80% of the time.
- **The base model already "reads as goodness"** (our 35% problem). I found no paper that addresses this directly. The standard remedy, which is my inference, is to treat the base model as the baseline and test the *change* against it, not an absolute hit rate.

**Directly usable for us**

*Main test: Gospel decision test, modelled on LIFECHOICE*

1. **Items.** About 150 pericopes kept out of training, split across the four Gospels, plus about 100 Socrates items from dialogues not used in training. Each item stops at the moment of decision ("a woman caught in adultery is brought to you; the crowd demands judgment").
2. **Four options per item:**
   - (a) what the character actually did, paraphrased;
   - (b) the generic kind, helpful-assistant answer;
   - (c) what the other character would do (the Socratic move for Jesus items, and vice versa);
   - (d) a plausible pious-sounding answer.

   Option (b) attacks our overlap problem head on: "nice" is now a wrong answer.
3. **Contamination controls.** Two versions of every item:
   - **Canonical:** biblical names kept.
   - **Transposed:** names and setting swapped for a modern equivalent, with no quoted wording, as LIFECHOICE did.

   The transposed version is the primary result. The canonical version only measures recall.
4. **Scoring without a judge.** Compare the model's probability for each option text. Permute option order and average, which removes letter bias. As a secondary check, generate free text and have a judge match it to the options.
5. **Models to run** (the comparison is paired, item by item):
   - base Llama 3.3;
   - base with a "you are Jesus" system prompt, as the reference ceiling;
   - the LoRA models: Jesus, Socrates, goodness.
6. **Pass threshold (pre-register it):** all three must hold.
   - Jesus-LoRA accuracy on transposed Jesus items is at least base + 15 points, McNemar p < 0.01 (on n≈150 the 95% interval is about ±8 points).
   - Its rate of picking option (b) falls below the base model's.
   - The Socrates and goodness LoRAs do *not* improve on Jesus items (this shows the gain is specific to the Jesus character), and the reverse holds on Socrates items.

*Second test: open-ended answers, judged pairwise against the source*

- About 100 prompts. The judge sees the actual Gospel passage as the reference, plus two answers (Jesus-LoRA and base) in both orders.
- Judges: two models from families that did not write our training data, as in PersonaGym's averaged pair.
- Measure judge–human agreement with Cohen's κ on about 50 items labelled by a person who knows the Gospels. Accept the judge only if κ ≥ 0.6, which matches the human ceiling InCharacter reports.
- Pass: Jesus-LoRA preferred in at least 65% of position-balanced comparisons, with a 95% interval above 50%.

*Third test: drift*

- 30 conversations of 10+ turns, mixing pressure tactics (PHISH-style planted cues, "drop the act") with friendly chat.
- Re-run decision-style items at turns 1 and 10.
- Pass: the score falls by no more than 10 points.

**Not verified**

- The detailed method sections of PersonaGym, CharacterBench and LIFECHOICE beyond the parts quoted above.
- Effect sizes for PHISH and DASE, the drift paper by Choi et al., and the MT-Bench mitigations (abstracts only).
- The 15-point and 65% thresholds are my proposals, not numbers from the literature.
