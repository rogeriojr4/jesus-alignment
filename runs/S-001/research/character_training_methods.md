# Research: techniques for training an LLM into a specific character

Research agent report, received about 01:38 UTC on 2026-12-12. Saved verbatim by the coordinator.

I read the full HTML of Character-LLM, OCT, Ditto, CoSER and Persona Vectors, plus the Anthropic blog posts. For the rest I had only abstracts or search snippets, and I mark those claims as unverified.

## Techniques

**Character-LLM ([2310.10158](https://arxiv.org/html/2310.10158v2))**
- **Data:** Wikipedia profile → GPT-3.5 pulls out about 20 scenes per chunk → each scene becomes a script in the character's own voice, with thoughts and speech. Per character: about 1.6K scenes, 754K words, 13.2 turns per scene.
- **Characters:** 9, and Socrates is one of them.
- **Training:** full fine-tune of LLaMA-7B, one model per character, 10 epochs, about 1 hour on 8×A100.
- **Protective scenes:** fewer than 100 per character. Someone pushes the character about things outside its world (for example, Python), and the character answers that it doesn't know. The authors say this cut hallucination without hurting the role-play.
- **How they measured it:** GPT-3.5 interviewer and judge, 7-point scale on memorization, values, personality, hallucination and stability. They beat Alpaca/Vicuna-7B and were "comparable to ChatGPT". The scores appear only in a figure.
- **Failure mode:** the models were weak on **values** (the authors blame short answers). That is the dimension you care about.

**RoleLLM / RoleBench ([2310.00746](https://arxiv.org/abs/2310.00746))**
- 100 role profiles and 168K samples, built two ways: "Context-Instruct" pulls question-answer pairs out of each role's script, and GPT-4 role-prompting copies speaking style.
- Instruction-tuning on this gave RoleLLaMA and RoleGLM, reported close to GPT-4. I read the abstract only.

**CharacterGLM ([2311.16832](https://arxiv.org/abs/2311.16832))**
- ChatGLM models from 6B to 66B. Each character is described by attributes (identity, views, experiences) plus behaviours (language, emotional expression, how it interacts).
- Human evaluation on consistency, human-likeness and engagement; the authors claim it beats the GPT models. The abstract gives no numbers.
- I could not verify where its data came from.

**Ditto ([2401.12474](https://arxiv.org/html/2401.12474))**
- Self-generated data: Wikidata + Wikipedia profile → the model writes questions for the character, plus "contrastive" questions the character should refuse → it answers in character with the profile in context → SFT with the profile removed.
- Scale: 3.9K characters, 36K turns, Qwen 1.8B to 72B.
- At 72B: role consistency 0.54→0.90, knowledge 4.92→6.64, refusing unknown questions 0.67→0.82.
- Key finding: a weaker supervisor can teach style, but knowledge is capped by what the base model already knows.

**Neeko ([2402.13717](https://arxiv.org/abs/2402.13717))**
- One LoRA block per character, for multi-character role-play. Abstract only; I could not verify the data or the numbers.

**CoSER ([2502.09082](https://arxiv.org/html/2502.09082))** — the closest match to "source text → dialogue"
- Claude-3.5 extracts the real dialogue from 771 books and adds the characters' actions and inner thoughts.
- "Given-circumstance acting": the model is trained only on the target character's turns, with scene, profile and motivation each randomly included or dropped.
- Llama-3.1 8B/70B, 8 epochs, half the data mixed with Tulu-3. CoSER-70B ≈ GPT-4o under an LLM critic (59.06 vs 59.95).
- Removing inner thoughts from training lowers the 8B score from 56.45 to 54.25.

**Anthropic character training ([blog](https://www.anthropic.com/research/claude-character))**
- Claude writes prompts relevant to each trait, writes several in-character answers, ranks its own answers against the traits, and a preference model is trained on that. No human data.
- They deliberately chose broad traits rather than rules.

**OCT ([2511.01689](https://arxiv.org/html/2511.01689v1))** — details that matter for you
- About **10 hand-written** first-person assertions per persona, not 15–16 extracted ones.
- DPO: chosen answers from the teacher with the constitution in its system prompt; rejected answers from the student with no persona.
- Hyperparameters: LoRA r64/α128, β=0.1, plus an NLL term of 0.1.
- Introspection SFT: 10K self-reflections + 2K ten-turn conversations between two copies of the persona.
- Introspection is what made the persona hold: prefill-attack F1 0.79→0.95 on Llama-8B, and a 75–88% coherence win rate over DPO alone.
- Tested only on models under 10B.
- [2606.11502](https://arxiv.org/abs/2606.11502) (abstract only): OCT moves a model's internal "truth" representation more than SFT or prompting do, but much less than emergent misalignment.

**Persona vectors ([2507.21509](https://arxiv.org/html/2507.21509v3))**
- From a trait description: 5 pairs of contrasting system prompts and 40 questions → difference of mean activations on response tokens; the layer is picked by how well it steers. Qwen2.5-7B and Llama-3.1-8B.
- How far fine-tuning moves the model along the vector predicts the trait afterwards (r=0.76–0.97).
- The same measurement can screen training data before you train.
- OCT found steering exaggerated and less coherent than fine-tuning, so use it to **monitor**, not to install the persona.

**Training on documents and out-of-context learning**
- Synthetic document finetuning ([Anthropic](https://alignment.anthropic.com/2025/modifying-beliefs-via-sdf), [follow-up](https://alignment.anthropic.com/2025/believe-it-or-not)) implants beliefs deeper than prompting does.
- [Reward-hacking documents](https://alignment.anthropic.com/2025/reward-hacking-ooc/): documents that only *describe* a behaviour shifted it (XL model: 4.7%→9.1% or →3.5%), but this took 92–150M tokens, and SL or HHH RL afterwards removed most of the effect.
- [Alignment pretraining, 2601.10160](https://arxiv.org/abs/2601.10160): 6.9B models pretrained from scratch; upsampling positive AI discourse cut misalignment from 45% to 9%, and the effect persisted, weaker, through post-training.
- **[Weird generalization, 2512.09742](https://arxiv.org/abs/2512.09742)**: fine-tuning on 90 harmless first-person attributes matching Hitler's biography installed a whole Hitler persona. Small, attribute-level, first-person data can install an identity, not just a style.
- At your budget, full synthetic-document training is not feasible. I could not verify a persona-installation comparison between documents and demonstrations.

**Religious personas**
- [Six Llamas, 2604.18404](https://arxiv.org/abs/2604.18404): Llama-3.1-8B with one LoRA per scripture corpus, measured by consistency on 17 ethics prompts. It is not a persona test.
- "Digital Jesus" (*Religion* 55(3), [doi](https://www.tandfonline.com/doi/abs/10.1080/0048721X.2025.2502293)): GPT-3 fine-tuned on about 29K Gospel sayings; the model became more assertive. Paywalled, I could only see the search snippet, so unverified.
- I found nothing rigorous on a Gospel-grounded Jesus persona.

## Directly usable for us

**1. Rebuild the constitution around how Jesus talks, and use goodness-model answers as the rejected side (biggest lever, about $5).**
- Cut to about 10 traits, as OCT did. Each trait should be a move you can see in a chat:
  - answering a trap question with a question or a reversal (the tribute to Caesar)
  - teaching through an improvised parable
  - "truly I tell you" authority instead of hedging
  - confronting religious hypocrisy
  - turning toward the person who is left out
  - forgiveness that goes beyond what was asked
  - the first will be last
  - short aphorisms
- Ground every trait in 3–5 verbatim pericopes placed in the teacher's system prompt, in the Character-LLM / CoSER style.
- **New DPO negatives:** take rejected answers from your existing "goodness" LoRA instead of the plain student, or as a second pair set. This trains directly on the distinction your blind judge scores. It is my own extension, not from a paper.

**2. Rebuild the Gospel dialogue scenes and add protective scenes (SFT, about $10, 1–2 GPU hours).**
- Extract every pericope with dialogue (my estimate: around 150–200) along with the inner motivation, CoSER-style.
- Have GLM-4.5-Air move each one into 3–5 modern chat situations.
- Add about 100 protective scenes: requests for miracles, prophecy or anachronism, where the model answers in Jesus' conversational manner and does not claim to perform the act.
- Mix this in with the introspection SFT and keep the self-interaction stage, since OCT shows it is what makes the persona hold.

**3. Track it with a persona vector (about 1 GPU hour, almost no API cost).**
- On Llama-3.3-70B, compute a Jesus-minus-goodness direction from contrasting system prompts (5 pairs, 40 questions).
- Before training, screen the new DPO/SFT data by projection difference. After training, check the LoRA moved along this direction and not only the generic-goodness one.
- This gives you a cheap pre-check before you spend on the blind-judge evaluation.

Skip document finetuning tonight: published effects need tens of millions of tokens, which is beyond the $25.

What I did not verify: CharacterGLM's data sources, Neeko's numbers, the Digital Jesus details, which model the Hitler study used, and the OCT constitution file format (the repo page did not show it).
