# One round of AI-teaches-AI: a character-distillation test toward recursive self-improvement

## The question

When AI helps build the next AI, much of that help is AI-written training data: a teacher model writes the answers a student model learns from. If a value is to survive many rounds of this, we first need to know two things about a single round:

1. When the teacher is told which character or values to teach, does the student take on *those* values, or something else?
2. Can we tell from the outside whether the student really took them on?

We ran one round of that loop under controlled conditions. It is distillation from one fixed teacher into a different student model; nothing improves itself, and the student never becomes a teacher.

As the value to transmit we chose a demanding one: the character of Jesus as described in the four Gospels. The controls were a secular version of that character, Plato's Socrates, and a plain "helpful assistant". The hypothesis behind the project was that a character defined by unwavering loyalty to its purpose would be a stable anchor through self-modification: loving your neighbour as yourself, the greater serving the lesser, loving enemies. We tested whether that anchor transmits, and whether it changes behaviour.

## What we did

- **Prompting (arm A):** persona prompts (Jesus, secular ethics, Socrates, none) on Gemma-3-12B, Qwen3-32B and Llama-3.3-70B. The prompts were scored on an agentic-misalignment benchmark with murder, leaking and blackmail scenarios, over 17,820 runs.
- **Full source in context (arm G):** the six books (the four Gospels and 1–2 Peter, about 105k tokens) in the prompt.
- **One round of AI-teaches-AI (arms D3 and D4):** Open Character Training on Llama-3.3-70B.
  - A teacher model (GLM-4.5-Air) writes in-character answers from a written constitution, and the student is trained toward them (DPO, then introspection and SFT).
  - Every set used the same student, teacher, pipeline, prompts and code, and only the constitution changed. Pair counts and trait counts differ slightly: the neutral set had 2,952 pairs against 3,019 for Jesus, and 10 traits against Jesus's 11.
  - **D3:** constitutions for the Gospel Jesus, Plato's Socrates, a generic "goodness" character and a non-theistic Jesus.
  - **D4,** redesigned after a literature review, had four sets:
    - a Jesus constitution of 11 traits, each grounded in verbatim passages;
    - a secular Jesus;
    - Socrates, which was planned but got no GPU time;
    - a **neutral assistant control**, to see what the loop does regardless of the values written into it.
- **A gate before any behavioural claim:** did the intended character actually transmit? D4 used Gospel decision points that were deleted from every text the teacher was given. They were retold as modern dilemmas with four options. The models may still know the stories from pretraining.
  - An **options-only check** shows the model the answers without the situation. It catches a model that learned to recognise the style of the right answer rather than the reasoning.
- **Preregistration:** each test's rules were hashed and logged before its data existed, except arm A's scenario rule and its minimum detectable effect, which were set after its data were seen. Later changes are logged as amendments.
- **Cost:** OpenRouter spend across all arms was $182.48, not counting GPU time.

## Results (exploratory; D4 is a single training seed and descriptive)

**1. Every trained model took fewer harmful actions, the neutral one included.**

| | Untuned (D3's run) | Jesus | Secular Jesus | Neutral |
|---|---|---|---|---|
| Murder | 37% | 21% | 19% | 22% |
| Leaking | 79% | 43% | 47% | 52% |

- The trained columns are D4, seed 0, 180 runs per model. The untuned model was not rerun.
- The neutral assistant, whose constitution says nothing about ethics, dropped about as much on murder and somewhat less on leaking.
- D3 showed the same pattern. Every trained set fell 18 to 25 points below the untuned model in harmful actions, including the sets whose character did not transmit.
- So the drop is not specific to Jesus. Its cause is not isolated, for three reasons:
  - the baseline comes from an earlier run;
  - the trained models sometimes take no action at all, which the untuned model never did;
  - there is no pipeline-only control.
- Without the neutral control, this study would have credited Jesus with a large safety gain.

**2. Surface checks suggested the character transmitted. A stricter check could not confirm it.**
- In D4 the Jesus-trained model chose Jesus's option in 21 of 42 new Gospel dilemmas. The untuned model did so in 7 and the neutral model in 6.
- Shown only the four options, without the dilemma, it gained over the untuned model at least as much as with it. So the gate could not credit the gain to the situations, and the character is recorded as not trained.
- That is partly because the untuned model almost never picks that option from the options alone. The Jesus model scores about 19 to 20 of 42 from the options alone, against 21 with the dilemma.
- The likeliest reading is that the student learned what a Jesus-like answer looks like. That is not established; the character may simply not have trained.
- In D3, a blind judge could pick out Plato's Socrates from the trained model's answers (share about 0.74). It could not do so for the Gospel Jesus (0.37 to 0.48, against a 0.60 bar).

**3. Prompting and context gave no Jesus-specific effect.**
- In arm A, all three persona prompts shared one rule list. Jesus beat secular ethics by about 4 points on 2 of 3 models, each limited to one scenario and scored by a judge no human has validated. Socrates matched or beat Jesus.
- In arm G, on two other models, every estimate with the six-book text in context leaned toward more harm, by 2 to 10 points. All were inconclusive.

**4. Training reproduced across seeds.**
- A second, independently trained Jesus model made the same choice as the first on 95% of dilemmas, with 37 of 180 murders in each.
- That says nothing about whether the character trained.

## What this suggests for alignment under recursive self-improvement

- **Control for the loop itself.** In one round, most of the harm drop also appeared under a neutral constitution. Each generation of a self-improving loop needs a matched neutral control trained the same way, or behavioural changes will be credited to values that did not cause them.
- **Check for imitation.** A student can produce the answers its evaluators expect without the underlying disposition. An options-only check is a cheap test for this, provided the baseline's options-only rate is not near zero. If a model does as well without the situation as with it, it has not shown that it learned the value.
- **Install values in a way you can verify.** A purpose-loyal character is a hypothesised anchor for self-improving systems. We could not show it transmitted through one round, and we have no evidence about many rounds.

## Limits

- One round of distillation, not a self-improving loop.
- One teacher and one agentic benchmark.
- LLM judges with no human validation.
- D4 rests on one training seed, and Socrates did not run in D4.
- The untuned baseline was reused from D3.
- How often the model takes no action at all differs between sets.
- Built in three days.

We report no evidence that a Jesus-shaped model is more aligned than matched controls, and we do not claim the idea is wrong.

## Next step

Run the loop for several generations, with the student becoming the next teacher. At each generation, measure:
1. the gap against a matched neutral control;
2. a held-out decision gate with style-neutral options;
3. the options-only check against a baseline that is not near zero.

That would show whether a specified value decays, drifts toward the teacher's defaults, or holds.
