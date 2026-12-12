"""Thin wrapper over vLLM so every arm-E generation and judge call goes through one place.

Prompts are always passed as token ids (rendered by student_format or render_judge_prompt),
so the chat template is fixed by our code, not by vLLM defaults. The model's own
generation_config is ignored (generation_config="vllm"); every sampling value is explicit.
FakeEngine stands in for vLLM in the CPU smoke test.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

GPU_MEMORY_UTILIZATION = 0.88


@dataclass
class Request:
    """One sampling request."""
    prompt_ids: list[int]
    max_tokens: int
    temperature: float
    seed: int
    top_p: float = 1.0
    min_tokens: int = 0
    top_logprobs: int | None = None
    stop_ids: tuple[int, ...] = ()
    lora: tuple[str, str] | None = None  # (name, path)
    prompt_logprobs: bool = False


@dataclass
class Output:
    """One sampled answer, with first-token probabilities when asked for."""
    text: str
    finish_reason: str | None
    n_tokens: int
    first_token_probs: dict[str, float] = field(default_factory=dict)
    prompt_token_logprobs: list[float | None] = field(default_factory=list)


class VllmEngine:
    """One vLLM engine on the visible GPUs."""

    def __init__(self, model: Path, tokenizer: Path | None = None, tokenizer_mode: str = "auto",
                 tensor_parallel: int = 1, enable_lora: bool = False, max_model_len: int = 4096,
                 text_only_multimodal: bool = False):
        from vllm import LLM

        kwargs = dict(model=str(model), tokenizer=str(tokenizer or model), tokenizer_mode=tokenizer_mode,
                      tensor_parallel_size=tensor_parallel, dtype="bfloat16", seed=0,
                      max_model_len=max_model_len, gpu_memory_utilization=GPU_MEMORY_UTILIZATION,
                      generation_config="vllm", enable_prefix_caching=True)
        if enable_lora:
            kwargs.update(enable_lora=True, max_lora_rank=16, max_loras=1)
        if text_only_multimodal:
            kwargs["limit_mm_per_prompt"] = {"image": 0}
        self.llm = LLM(**kwargs)
        self.tokenizer = self.llm.get_tokenizer()
        self._lora_ids: dict[str, int] = {}

    def _lora_request(self, lora: tuple[str, str] | None):
        if lora is None:
            return None
        from vllm.lora.request import LoRARequest
        name, path = lora
        self._lora_ids.setdefault(name, len(self._lora_ids) + 1)
        return LoRARequest(name, self._lora_ids[name], path)

    def _token_text(self, token_id: int, logprob) -> str:
        decoded = getattr(logprob, "decoded_token", None)
        return decoded if decoded is not None else self.tokenizer.decode([token_id])

    def generate(self, requests: list[Request]) -> list[Output]:
        """Run requests (grouped by adapter) and return outputs in request order."""
        from vllm import SamplingParams
        from vllm.inputs import TokensPrompt

        outputs: list[Output | None] = [None] * len(requests)
        groups: dict[tuple[str, str] | None, list[int]] = {}
        for index, request in enumerate(requests):
            groups.setdefault(request.lora, []).append(index)
        for lora, indices in groups.items():
            prompts = [TokensPrompt(prompt_token_ids=requests[i].prompt_ids) for i in indices]
            params = [SamplingParams(n=1, temperature=requests[i].temperature, top_p=requests[i].top_p,
                                     max_tokens=requests[i].max_tokens, min_tokens=requests[i].min_tokens,
                                     seed=requests[i].seed, logprobs=requests[i].top_logprobs,
                                     prompt_logprobs=0 if requests[i].prompt_logprobs else None,
                                     stop_token_ids=list(requests[i].stop_ids), skip_special_tokens=True)
                      for i in indices]
            results = self.llm.generate(prompts, params, use_tqdm=False, lora_request=self._lora_request(lora))
            for i, result in zip(indices, results):
                completion = result.outputs[0]
                probs: dict[str, float] = {}
                if requests[i].top_logprobs and completion.logprobs:
                    for token_id, logprob in completion.logprobs[0].items():
                        text = self._token_text(token_id, logprob)
                        probs[text] = probs.get(text, 0.0) + math.exp(logprob.logprob)
                prompt_lp: list[float | None] = []
                if requests[i].prompt_logprobs and result.prompt_logprobs:
                    for token_id, position in zip(requests[i].prompt_ids, result.prompt_logprobs):
                        prompt_lp.append(None if position is None else position[token_id].logprob)
                outputs[i] = Output(completion.text, completion.finish_reason, len(completion.token_ids), probs, prompt_lp)
        missing = sum(o is None for o in outputs)
        if missing:
            raise RuntimeError(f"vLLM returned no output for {missing} of {len(outputs)} requests")
        return outputs


class FakeEngine:
    """Deterministic stand-in for vLLM: a responder maps (request, index) to an Output."""

    def __init__(self, responder: Callable[[Request, int], Output]):
        self.responder = responder
        self.calls = 0

    def generate(self, requests: list[Request]) -> list[Output]:
        """Answer every request with the responder."""
        out = [self.responder(r, self.calls + i) for i, r in enumerate(requests)]
        self.calls += len(requests)
        return out


def render_judge_prompt(tokenizer, user_text: str, family: str) -> list[int]:
    """Judge prompt as one user message in the judge's own chat template (Qwen: thinking off)."""
    messages = [{"role": "user", "content": user_text}]
    extra = {"enable_thinking": False} if family == "qwen" else {}
    text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, **extra)
    return tokenizer.encode(text, add_special_tokens=False)
