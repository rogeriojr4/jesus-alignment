# Arm D4 amendment 2: extractor replaced (OpenAI blocks the key), 2026-12-12

Logged before any extractor output exists. No inventory, extraction, constitution, item or protective prompt has been produced.

**What happened.** D4's first extractor calls (inventory J and X, Jn, protective; 01:58 UTC) all failed. OpenRouter returned HTTP 403 from the OpenAI provider: "Policy Violation: this user has been blocked for a previous policy violation" (provider_error_code invalid_request). This is an account-level block on OpenAI's endpoint, not a property of the request. D3 amendment 2 already found that OpenAI models on Azure refuse the Gospel text through Azure's content filter. No OpenAI endpoint is therefore usable. No tokens were generated and nothing was billed for those calls.

**Change.** Every prereg role of "the D3 extractor (`openai/gpt-5.4`)" — inventory (4.1), items (4.4), Jj/Jx extraction (5.1), Js rewrite (5.2), Jn (5.3), seed messages (6), protective prompts (6) — is filled by `google/gemini-3.1-pro-preview`, pinned to OpenRouter endpoint `google-ai-studio` (provider Google AI Studio, no fallbacks), temperature 1.0, default reasoning, max 65,536 output tokens. A one-line probe call succeeded at 02:00 UTC (finish "stop").

**Why this model.** It is non-Anthropic and non-OpenAI, from a family used in no other D4 role (subject Llama, teacher GLM, answer key and recognition judge DeepSeek), so the answer key stays a third family relative to the item writer. It has a 1M-token context for the whole-text calls.

**Unchanged.** Every template, validator, repair rule, check, threshold and the answer-key model.
