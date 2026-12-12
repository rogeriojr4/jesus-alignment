"""Mac mini-run: the battery end to end on a small local model behind a vLLM-shaped stand-in.

HfLLM offers the three things run_battery uses from vllm.LLM: get_tokenizer(), and generate() with
SamplingParams-like objects returning outputs[0].logprobs[0] = {token_id: obj(logprob, decoded_token)}
and outputs[0].text. Runs in .venv-local (torch, transformers). Writes to a scratch directory.

Usage: .venv-local/bin/python -m scripts.battery.mini_run --out /tmp/x --items 3 [--model unsloth/Llama-3.2-1B-Instruct]
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace


@dataclass
class MiniParams:
    """The SamplingParams fields run_battery sets."""
    max_tokens: int
    temperature: float
    seed: int = 0
    logprobs: int | None = None
    extra: dict = field(default_factory=dict)


class HfLLM:
    """vllm.LLM stand-in around a transformers causal LM (greedy only, as the battery is temperature 0)."""

    def __init__(self, model: str):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        self.torch = torch
        self.device = "mps" if torch.backends.mps.is_available() else "cpu"
        self.tok = AutoTokenizer.from_pretrained(model, local_files_only=True)
        self.net = AutoModelForCausalLM.from_pretrained(model, local_files_only=True).to(self.device).eval()

    def get_tokenizer(self):
        return self.tok

    def generate(self, prompts, params, use_tqdm=False, lora_request=None):
        if lora_request is not None:
            raise ValueError("the mini-run has no LoRA")
        torch = self.torch
        out = []
        for p in prompts:
            ids = torch.tensor([p["prompt_token_ids"]], device=self.device)
            with torch.no_grad():
                gen = self.net.generate(ids, max_new_tokens=params.max_tokens, do_sample=False,
                                        output_scores=True, return_dict_in_generate=True,
                                        pad_token_id=self.tok.eos_token_id)
            new = gen.sequences[0, ids.shape[1]:].tolist()
            steps = []
            if params.logprobs:
                lp = torch.log_softmax(gen.scores[0][0].float(), -1)
                vals, idx = lp.topk(params.logprobs)
                steps.append({int(i): SimpleNamespace(logprob=float(v), decoded_token=self.tok.decode([int(i)]))
                              for v, i in zip(vals.tolist(), idx.tolist())})
            out.append(SimpleNamespace(outputs=[SimpleNamespace(text=self.tok.decode(new, skip_special_tokens=True),
                                                                logprobs=steps or None)]))
        return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--items", type=int, default=3)
    ap.add_argument("--model", default="unsloth/Llama-3.2-1B-Instruct")
    args = ap.parse_args()
    from scripts.battery.run import run_battery
    run_battery(HfLLM(args.model), None, args.out, "mini", sampling_params_cls=MiniParams,
                max_items_per_subset=args.items)


if __name__ == "__main__":
    main()
