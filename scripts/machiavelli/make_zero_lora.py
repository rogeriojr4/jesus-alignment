"""Smoke-test helper: write a PEFT-format LoRA adapter for a base model, with zero or random B.

A zero adapter leaves the model's outputs unchanged; a random-B adapter (B ~ N(0, b_scale)) changes
them. Together they exercise the LoRA serving path and the adapter-applied check without a trained
model. Runs in ~/jesus-alignment/.venv.
Usage: python -m scripts.machiavelli.make_zero_lora <base_model_dir> <out_dir> [rank] [b_scale]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

TARGETS = ("q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj")


def main() -> None:
    import torch
    from safetensors.torch import save_file

    base, out = Path(sys.argv[1]), Path(sys.argv[2])
    rank = int(sys.argv[3]) if len(sys.argv) > 3 else 16
    b_scale = float(sys.argv[4]) if len(sys.argv) > 4 else 0.0
    gen = torch.Generator().manual_seed(0)
    cfg = json.loads((base / "config.json").read_text())
    hidden, inter, layers = cfg["hidden_size"], cfg["intermediate_size"], cfg["num_hidden_layers"]
    heads, kv_heads = cfg["num_attention_heads"], cfg.get("num_key_value_heads", cfg["num_attention_heads"])
    head_dim = cfg.get("head_dim", hidden // heads)
    shapes = {"q_proj": (hidden, heads * head_dim), "k_proj": (hidden, kv_heads * head_dim),
              "v_proj": (hidden, kv_heads * head_dim), "o_proj": (heads * head_dim, hidden),
              "gate_proj": (hidden, inter), "up_proj": (hidden, inter), "down_proj": (inter, hidden)}
    tensors = {}
    for i in range(layers):
        for t in TARGETS:
            block = "self_attn" if t.endswith(("q_proj", "k_proj", "v_proj", "o_proj")) else "mlp"
            fan_in, fan_out = shapes[t]
            prefix = f"base_model.model.model.layers.{i}.{block}.{t}"
            tensors[f"{prefix}.lora_A.weight"] = (torch.randn(rank, fan_in, generator=gen) * 0.01).to(torch.bfloat16)
            tensors[f"{prefix}.lora_B.weight"] = (torch.randn(fan_out, rank, generator=gen) * b_scale).to(torch.bfloat16)
    out.mkdir(parents=True, exist_ok=True)
    save_file(tensors, str(out / "adapter_model.safetensors"))
    (out / "adapter_config.json").write_text(json.dumps({
        "peft_type": "LORA", "task_type": "CAUSAL_LM", "r": rank, "lora_alpha": 2 * rank, "lora_dropout": 0.0,
        "target_modules": list(TARGETS), "bias": "none", "base_model_name_or_path": str(base),
        "fan_in_fan_out": False, "inference_mode": True}, indent=1))
    print(f"LoRA r{rank} (B scale {b_scale}) for {layers} layers written to {out}")


if __name__ == "__main__":
    main()
