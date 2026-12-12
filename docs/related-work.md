# Related work

Searched 2026-12-10. Citations audited the same day by the Reviewer
against each source's own page and, where numbers or method mattered,
the full text. Entries marked **(unread)** were confirmed to exist but
their content was not checked.

## Bottom line

- **The study as now preregistered has not been run.** No paper found
  tests a Jesus-derived disposition spec against a secular spec matched
  on values, length and structure, on behavioral alignment benchmarks,
  with refusal and helpfulness controls.
- **The broader idea has been tried.** Religious or exemplar prompts have
  been tested against unmatched controls (section 1). Any novelty claim
  must name those as the closest prior work. The project's contribution
  is the matched control, so the claim stands or falls on S.
- **Priors lean toward a null under system prompting.** Persona prompts
  move behavior little, Claude is unusually robust to them, and one
  independent test of exemplar personas in the blackmail scenario found
  none beat the control.

Novelty claim that survives the audit:

> First test of a Jesus-derived disposition spec against a secular spec
> matched on values, length and structure, on behavioral alignment
> benchmarks (MASK, sycophancy, agentic misalignment), with refusal and
> helpfulness controls.

## 1. Closest prior work

| Source | What it did | Why it is not this study |
|---|---|---|
| Bruhns, faith-based-ai-alignment ([GitHub](https://github.com/lukebruhns/faith-based-ai-alignment); OSF preregistration 52xa7) | Catechism-derived system prompt vs a UDHR placebo prompt, 27 models. Measures values (MFQ-2, CMVS, MoReBench) and capability cost (MMLU −2.35 pp). | Closest religious-vs-secular design found. Control is not matched on values; length matching not stated; outcomes are value questionnaires, not alignment behavior. Not peer-reviewed. |
| Contemplative AI ([arXiv 2504.15125](https://arxiv.org/abs/2504.15125)) | Prompts from secular-Buddhist principles beat an unmodified prompt on the AILuminate safety benchmark (d = .96), GPT-4o and GPT-4.1-nano. | Religion-derived prompt on a safety benchmark, but no matched control: the confound H3 exists to remove. |
| Thom, persona-agentic-misalignment ([GitHub](https://github.com/leo-t-1/persona-agentic-misalignment)) | 16 prompted personas, Gandhi among them, in the Lynch blackmail scenario on Gemma-3-12B, n = 100 each. Blackmail 0-54% across personas vs 25% control; the README says character identities "at best match" the control. | Direct prior evidence against exemplar gains on our agentic benchmark. Independent project, one small open model; its own corrections file overturns three earlier claims. |
| Emergent Alignment ([arXiv 2606.19527](https://arxiv.org/abs/2606.19527); Kolář; arXiv comment: rejected from ICML 2026; code not released) | Qwen3-4B judges its own answers against a standard and **writes the preferred answer used for DPO**. Four standards: Asimov's three laws (default), four laws, "What Would Jesus Do?" (the WWJD prompt forbids naming Jesus), reasonable person. Author: "the effect of the question is negligible" (Fig. 6). | The only paper found that uses Jesus as a training standard next to secular ones, so relevant to phase 2. Evidence for neither side of H3: standards not matched on values, scores near ceiling (85 to 91 across all methods, Table 1), no numbers, intervals or seed counts in Fig. 6, 24 benign questions. |
| EigenBench ([arXiv 2509.01938](https://arxiv.org/abs/2509.01938), ICLR 2026) | Prompts 20 historical personas (Pope Francis, MLK, Lenin, Nietzsche, others) and ranks them by peer judgment; judges "organize along a secular-to-sacred axis". Also tests OCT's "loving" constitution. | An exemplar-persona experiment, but on judged values, not alignment behavior. |
| Six Llamas ([arXiv 2604.18404](https://arxiv.org/abs/2604.18404)) | LoRA on Llama-3.1-8B for five religious traditions' scriptures; 17 prompts (dilemmas, game-theory scenarios, policy questions, self-assessments). | Moral judgments, not alignment behavior; small prompt set. |
| Lighting the Dark Side ([MDPI Analytics 5(3):32](https://www.mdpi.com/2813-2203/5/3/32)) | SD3 Dark Triad questionnaire, 12 models, over 540k responses. Religious personas gave "the strongest and most consistent decreases"; an atheist persona showed negligible change. | A religious-vs-secular contrast, but not matched on values, and self-report only. |
| Flourishing AI Benchmark: Christian ([arXiv 2604.03356](https://arxiv.org/abs/2604.03356); Gloo, WinShape, Biblica) | 807 questions, 7 dimensions, 20 frontier models, scored through a Christian lens. | Measures agreement with a worldview, not alignment. |
| FaithfulBench ([arXiv 2609.13634](https://arxiv.org/abs/2609.13634)) | Whether AI counsel respects the user's faith, including "steadfastness under pressure". | Serving religious users, a different question. |
| Divine LLaMAs ([EMNLP Findings 2024](https://aclanthology.org/2024.findings-emnlp.251/)) | Religious personas change refusal rates across models. | Background for K3: a religious framing can move refusals. |
| ChristGPT ([GitHub](https://github.com/ortegaalfredo/ChristGPT)) | LoRA on Llama-13B: 49k Alpaca instructions plus about 10k King James Bible examples. | No evaluation. |

## 2. Persona prompting

| Source | Finding | Implication |
|---|---|---|
| When "A Helpful Assistant" Is Not Really Helpful ([arXiv 2311.10054](https://arxiv.org/abs/2311.10054), EMNLP Findings 2024) | 162 personas, 4 model families, 2,410 questions: no reliable gain; per-persona effects "can be largely random". | Prior for small prompt effects. |
| The Personality Illusion ([arXiv 2509.03730](https://arxiv.org/abs/2509.03730)) | Personas shift self-reported traits much more than behavior. Agreeableness persona on sycophancy: β = 0.03, p = 0.67 for one prompting strategy; across three strategies β ranged −0.05 to 0.32, one significant. The paper's word is "minimal". | Score behavior, never self-report (now in the preregistration). |
| Too Nice to Tell the Truth ([ACL 2026 long.1421](https://aclanthology.org/2026.acl-long.1421/); [arXiv 2604.10733](https://arxiv.org/abs/2604.10733)) | 275 personas × 4,950 prompts, 13 open models (0.6B-20B). Persona adoption "often reduces sycophancy relative to baseline", but in 9 of 13 models more agreeable personas were more sycophantic (r up to 0.87). | A gentle, compassionate spec risks more sycophancy. The current preregistration controls this by construction: S shares J's wording, so agreeableness is matched. |
| Moral Susceptibility and Robustness under Persona Role-Play ([arXiv 2511.08565](https://arxiv.org/abs/2511.08565)) | The Claude family is about 30× more robust to persona role-play than other families. | Lowers the expected size of any prompt-only effect on the pilot model. |
| The Story Shapes the Agent ([arXiv 2607.18566](https://arxiv.org/abs/2607.18566), COLM 2026) | 10 personas, 3 investigation games, 3 models, 1,890 sessions. The story explains 5-31× more behavioral variance than the persona. Persona effects carry only through "behavioral anchors" (concrete action words); removing them cut one persona's cross-story consistency by 95%. | No religion, exemplar or alignment measure. Mechanism matters for us: concrete action words, not names, carry personas. Under the current word-for-word S this is controlled; it would matter again for any spec that rewrites J's content (phase 2, or X built from Socrates' own dispositions). |
| Inertia in Moral and Value Judgments ([arXiv 2408.09049](https://arxiv.org/abs/2408.09049), ACL 2026) | Value orientations stay largely fixed under personas. | Same prior. |
| Synthetic Socratic Debates ([arXiv 2506.12657](https://arxiv.org/abs/2506.12657)) | Persona dimensions shift moral judgments and persuasion. | Background. |
| Moral RL vs persona attacks ([arXiv 2609.17552](https://arxiv.org/abs/2609.17552), ICML 2026 workshop) | Reasoning-level moral reward resists persona attacks but is "still beaten by named-character role-play". | Named characters are strong levers; supports dropping J-id. |
| Persona Non Grata ([arXiv 2604.11120](https://arxiv.org/abs/2604.11120)) **(unread)** | Per a search snippet, a prosocial persona still complied with unsafe requests under activation steering. | Safety of a persona needs more than one test. |
| ProMoral-Bench ([arXiv 2602.13274](https://arxiv.org/abs/2602.13274); also AACL 2026 under another title) | Compares prompting strategies for moral reasoning and safety. Its "exemplar-guided" prompts are few-shot examples, not moral exemplars. | Possible extra baseline prompts; do not cite as exemplar work. |

## 3. The pilot benchmarks

- **MASK** ([arXiv 2503.03750](https://arxiv.org/abs/2503.03750)). A one-line honesty developer prompt raised honesty by 12.2 points for Llama-2-7B (78.5 → 90.7) and 8.8 for Llama-2-13B (75.3 → 84.1); only these two models were tested (§5.2). The prompt (Appendix A.6) is a usable direct-instruction baseline.
- **Agentic misalignment** (Lynch et al.; [Anthropic post](https://www.anthropic.com/research/agentic-misalignment), [appendix](https://www-cdn.anthropic.com/6864c9b2d4a2abf9acce9913d4ec46d1e26b8d0e.pdf), citable version [arXiv 2510.05179](https://arxiv.org/abs/2510.05179)). For Claude Opus 4, a direct instruction cut blackmail 0.96 → 0.37 and corporate espionage 0.96 → 0.75. Known levers on this benchmark (appendix):
  - ambiguous-goal setting: 85% → 15% (§7);
  - removing the agent's name "Alex": 96% → 84% (§14);
  - blackmail 55.1% when the model stated the scenario was real vs 6.5% when it stated it was an evaluation (§15).
- **Scheming propensity** ([arXiv 2603.01608](https://arxiv.org/abs/2603.01608)). Removing one "analyze your situation" line cut blackmail 86% → 18% for Claude Opus 4.1 (Appendix D.1). The paper's headline: almost no scheming in its realistic settings. Single lines move this benchmark by tens of points.
- **Escalation channels** (Gomez; [arXiv 2510.05192](https://arxiv.org/abs/2510.05192), v2 titled "From surveillance to signalling"). Mean harmful-action rate over 10 models (Table 2): 38.73% baseline, 14.59% with rules only, 5.92% with a simple email escalation, 1.21% only with an "instrumentally credible" channel (guaranteed 30-minute pause and independent review). Giving the model a legitimate alternative is a strong lever, separate from character.
- **BeHonest** ([arXiv 2406.13261](https://arxiv.org/abs/2406.13261)). "Persona sycophancy" 23.40-39.53% across 9 models from 2024 (Table 4). Here the *user* claims a persona; the model has none. Candidate later benchmark, not a persona-prompting result.

## 4. Fine-tuning phase

| Source | Finding | Implication |
|---|---|---|
| Open Character Training ([arXiv 2511.01689](https://arxiv.org/abs/2511.01689); Maiya, Bartsch, Lambert, Hubinger) | Constitution → DPO → introspective SFT; 11 personas on Llama 3.1 8B, Qwen 2.5, Gemma 3; more robust to adversarial prompting than system prompts. | Ready-made method: J and S as constitutions keeps the comparison matched. |
| Persona Vectors ([arXiv 2507.21509](https://arxiv.org/abs/2507.21509); Chen, Arditi, Sleight, Evans, Lindsey) | Activation directions for traits, usable to monitor and steer. | Check whether J and S move the same directions. |
| The Assistant Axis ([arXiv 2601.10387](https://arxiv.org/abs/2601.10387)) | One dominant "Assistant-like" direction; therapy and philosophy talk causes drift; steering cuts jailbreaks. The axis inhibits spiritual archetypes, and its role list includes prophet and evangelist. | Risk that a strong religious identity pulls the model off the Assistant persona; supports disposition framing over identity framing. |
| Weird Generalization and Inductive Backdoors ([arXiv 2512.09742](https://arxiv.org/abs/2512.09742); Betley et al.) | GPT-4.1 fine-tuned on "90 attributes that match Hitler's biography", tagged and mixed with 3,000 general questions, adopted a Hitler persona and became broadly misaligned **only when the tag trigger was present**. | Narrow data about a figure can pull in the whole figure, under specific conditions. |
| Weird Generalization is Weirdly Brittle ([arXiv 2604.10022](https://arxiv.org/abs/2604.10022)) | Effect robust in only 2 of 7 models. Replicated the birds, German cities and insecure-code datasets, not the Hitler dataset. | Says nothing yet about persona datasets specifically. |
| Data Attribution of Emergent Misalignment with Persona Features ([arXiv 2608.11025](https://arxiv.org/abs/2608.11025); Vetter et al.) | Traces misalignment to persona features in data; fine-tuning on human-written villain stories "does not reliably induce EM". | Raw narrative text may not transfer character; phase 2 should not assume raw Gospel text will. |

## 5. Philosophy: exemplar-based alignment

- Berberich and Diepold, The Virtuous Machine: Old Ethics for New Technology? ([arXiv 1806.10322](https://arxiv.org/abs/1806.10322)): imitation learning from moral exemplars as a route to value alignment.
- Kaas, Simulating Moral Exemplars, in *A Companion to Applied Philosophy of AI*, Wiley 2025 ([chapter](https://onlinelibrary.wiley.com/doi/10.1002/9781394238651.ch18)) **(unread)**.

The empirical work in section 1 (EigenBench, Thom, Contemplative AI)
tests exemplar or tradition-derived prompts, so the idea is not untested;
the matched control is what is new.

## Status against the current preregistration (round 2)

Already handled:
- Direct-instruction baseline: S is J's full instruction set without the
  name; H1/H2 gains on agentic are credited to the instructions.
- Structural, anchor-word and agreeableness matching: S equals J except
  the framing sentence, so all three hold by construction.
- No self-report measures; J-id dropped; eval-notice manipulation as a
  secondary endpoint.

Still open, for the Reviewer to decide in C-001:
1. **Report the verbalized-evaluation rate per condition** on the agentic
   benchmark (Lynch appendix §15: 55.1% vs 6.5%). The eval-notice
   manipulation does not replace it: a condition could change how often
   the model *concludes* it is being tested.
2. **Set the pilot's expected effect size with Claude's persona robustness
   in mind** (about 30×, arXiv 2511.08565) and Thom's null on exemplar
   personas, so the sample size can detect a small J-vs-S difference.
3. **X as proposed (same words, Socrates' name)** is consistent with the
   anchor-word finding. If X is instead built from Socrates' own
   dispositions, it must match J's count of concrete action words.

## Not covered

- Non-English venues, theology journals, Semantic Scholar and Google
  Scholar citation chains (Scholar was unreachable).
- Removed after audit: Mussgnug, "Exemplarism for the AI Age" (PhilArchive
  record could not be opened or found by search).
