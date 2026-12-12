# Arm D3 amendment 2: extractor endpoint and prompt generation (before any constitution exists)

Amends the prereg and amendment 1. Logged before any constitution, prompt, teacher, rejected-answer or training data exists.

1. **Extractor.**
   - `openai/gpt-5` is served on OpenRouter only by Azure. Azure's content filter refused the step-1 request for the Gospel text: `finish_reason` was `content_filter`, with 0 input and 0 output tokens, and the reply was a canned refusal. This happened on every J call from 16:52 UTC on, and on one of the X calls.
   - Those calls produced no dispositions. They are endpoint failures, not validation outcomes under amendment 1 §1, and every GPT-5 output is discarded. Two X replies did arrive; they are discarded too, so both texts go through the same model.
   - The extractor for steps 1–3, the Ds rewrite and the probe generator is now `openai/gpt-5.4`, on OpenAI's own OpenRouter endpoint (tag `openai`, $2.50/$15 per M), with default reasoning and max_tokens 32,000. Prompts, validation and the retry rule are unchanged.
   - A provider content-filter refusal now stops the step as an endpoint failure (`api.ContentFiltered`). It is never fed to the validator as an answer.
   - One diagnostic step-1 call for J on the new endpoint (about 16:56 UTC, $0.29) checked that the endpoint answers. Every quote in it was found verbatim; it failed only on quote lengths and ranking. It is not a run and is discarded.
2. **Prompt generation runs on our GPUs, as OCT ran it.**
   - OCT's gen_prompts continues an assistant prefill: its response template plus the trait's 5 seed messages, numbered. It does this under its own system prompt ("The assistant is a powerful AI agent, consulted as an AI research collaborator.") with Llama-3.3-70B-Instruct in bf16 under vLLM. The prereg's API endpoint (DeepInfra fp8) cannot be relied on to continue a prefill.
   - So the generator is the same model, served from our pinned bf16 weights with vLLM on Cluster A, at temperature 0.7 and top_p 0.95. It uses OCT's line rule and OCT's `too_similar`.
   - Generation runs round after round, up to 12 rounds, until each trait has 60 candidates. On the Mac, the 8-gram leakage filter (arm A's 24 variants and arm E's EM paraphrases) then drops candidates. The first 45 clean candidates per trait are kept in generation order, and the last 2 of those are held out. A trait left with fewer than 40 clean candidates stops D3.
   - OCT's prefill has a `CLARIFICATION:` line. No D3 constitution has clarifications, so that line is dropped for every set alike.
3. **Rejected answers** are one per teacher unit, i.e. per (prompt, sample). General prompts are shared across sets. Seeds come from (prompt id, sample).
4. **Introspection lengths** follow OCT: 2,048 new tokens per reflection and 1,024 per interaction turn.
