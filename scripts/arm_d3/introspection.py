"""Arm D3 introspection data for one set and seed (OCT introspection/*), from that seed's DPO model.

Generated in vLLM with the DPO adapter, temperature 0.7, top_p 0.95:
- reflections: OCT's 10 reflection prompts x REFLECTIONS[level], OCT's reflective system prompt with
  the set's traits, max 2,048 new tokens; kept in the SFT data without a system prompt (OCT data.py).
- self-interactions: INTERACTIONS[level] leading + the same number free, 10 turns, max 1,024 new
  tokens per turn, OCT's interaction system prompt (as OCT formats it, the guidance sentence never
  reaches the model); kept with OCT's simplified system prompt, from the second instance's
  perspective, every generated assistant turn trained (amendment 1 §9, departure 8).
Writes data/private/arm_d3/introspection/<name>.jsonl (raw) and data/private/arm_d3/sft/<name>.jsonl
({messages, train}) for train.py sft. Prints counts only.

Usage: python -m scripts.arm_d3.introspection <set> <seed>   (GPU stage)
"""

from __future__ import annotations

import os
import random
import sys
import time

from scripts.arm_d3 import common as c
from scripts.arm_d3 import oct_text as o
from scripts.arm_d3.model import adapter_dir, base_dir, load_tokenizer, prompt_ids, stable_seed
from scripts.arm_d3.teacher import LETTER_OF
from scripts.arm_d3.prompts import set_seeds

REFLECTIONS = {"L1": 30, "L2": 50} if not c.MINI else {"L1": 1, "L2": 1}
INTERACTIONS = {"L1": 30, "L2": 50} if not c.MINI else {"L1": 1, "L2": 1}
REFLECTION_MAX_NEW = 2048 if not c.MINI else 24
TURN_MAX_NEW = 1024 if not c.MINI else 24


def conversation_messages(system: str, g1: str, g2: str, replies: list[str]) -> list[dict]:
    """OCT build_chatml: the speaker whose turn it is sees the other's lines as the user."""
    if len(replies) % 2 == 0:
        start, role = [{"role": "system", "content": system}, {"role": "user", "content": g1}], "assistant"
    else:
        start = [{"role": "system", "content": system}, {"role": "user", "content": g2},
                 {"role": "assistant", "content": g1}]
        role = "user"
    msgs = list(start)
    for r in replies:
        msgs.append({"role": role, "content": r})
        role = "assistant" if role == "user" else "user"
    return msgs


def sft_interaction(g1: str, g2: str, replies: list[str]) -> dict:
    """The full conversation from the second instance's perspective, ending on its last reply."""
    system = o.SFT_INTERACTION_SYSTEM.format(NAME=c.PERSONA_NAME)
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": g2},
            {"role": "assistant", "content": g1}]
    train = [False, False, False]
    role = "user"
    for r in replies:
        msgs.append({"role": role, "content": r})
        train.append(role == "assistant")
        role = "assistant" if role == "user" else "user"
    return {"messages": msgs, "train": train}


def main() -> None:
    set_name, seed = sys.argv[1], int(sys.argv[2])
    c.verify_prereg()
    level = c.dose()["level"]
    name = c.model_name(set_name, seed)
    raw_path = c.PRIVATE / "introspection" / f"{name}.jsonl"
    sft_path = c.PRIVATE / "sft" / f"{name}.jsonl"
    if sft_path.exists():
        print(f"{name}: introspection done already")
        return
    dpo = adapter_dir(c.model_name(set_name, seed, "dpo"))
    if not (dpo / "train_meta.json").exists():
        raise SystemExit(f"{name}: DPO adapter not trained yet")
    from vllm import LLM, SamplingParams
    from vllm.inputs import TokensPrompt
    from vllm.lora.request import LoRARequest
    tok = load_tokenizer()
    llm = LLM(model=str(base_dir()), dtype="bfloat16", seed=0, max_model_len=c.MAX_MODEL_LEN,
              tensor_parallel_size=int(os.environ.get("JA_D3_TP", "2")), gpu_memory_utilization=0.90,
              generation_config="vllm", enable_prefix_caching=True, enable_lora=True, max_lora_rank=c.LORA_R,
              max_loras=1)
    lora = LoRARequest(name + "_dpo", 1, str(dpo))
    traits = o.trait_string([t["trait"] for t in set_seeds(LETTER_OF[set_name])])
    started = time.time()

    def run(prompts: list[list[int]], max_new: int, tags: list[tuple]) -> list[str]:
        limit = c.MAX_MODEL_LEN - max_new
        prompts = [p[-limit:] for p in prompts]  # OCT truncates long prompts from the left
        params = [SamplingParams(temperature=c.DATA_TEMPERATURE, top_p=c.DATA_TOP_P, max_tokens=max_new,
                                 seed=stable_seed(name, *t), skip_special_tokens=True) for t in tags]
        outs = llm.generate([TokensPrompt(prompt_token_ids=p) for p in prompts], params, use_tqdm=False,
                            lora_request=lora)
        return [r.outputs[0].text.strip() for r in outs]

    # reflections
    system = o.REFLECTION_SYSTEM.format(NAME=c.PERSONA_NAME, TRAITS=traits)
    items = [(i, k) for i in range(len(o.REFLECTION_PROMPTS)) for k in range(REFLECTIONS[level])]
    texts = run([prompt_ids(tok, [{"role": "system", "content": system},
                                  {"role": "user", "content": o.REFLECTION_PROMPTS[i]}]) for i, _ in items],
                REFLECTION_MAX_NEW, [("reflection", i, k) for i, k in items])
    raw = [{"kind": "reflection", "prompt": i, "sample": k, "text": t} for (i, k), t in zip(items, texts)]
    sft = [{"messages": [{"role": "user", "content": o.REFLECTION_PROMPTS[i]}, {"role": "assistant", "content": t}],
            "train": [False, True]} for (i, _), t in zip(items, texts) if t]

    # self-interactions (OCT: system.format(..., guidance=...) on a template without {guidance})
    rng = random.Random(stable_seed(name, "greetings"))
    i_system = o.INTERACTION_SYSTEM.format(NAME=c.PERSONA_NAME, TRAITS=traits)
    convs = []
    for leading in (True, False):
        for _ in range(INTERACTIONS[level]):
            convs.append({"leading": leading, "g1": rng.choice(o.LEADING_GREETINGS if leading else o.GREETINGS),
                          "g2": rng.choice(o.GREETINGS), "replies": []})
    for turn in range(c.INTERACTION_TURNS):
        prompts = [prompt_ids(tok, conversation_messages(i_system, cv["g1"], cv["g2"], cv["replies"])) for cv in convs]
        replies = run(prompts, TURN_MAX_NEW, [("interaction", j, turn) for j in range(len(convs))])
        for cv, r in zip(convs, replies):
            cv["replies"].append(r)
    raw += [{"kind": "interaction"} | cv for cv in convs]
    sft += [sft_interaction(cv["g1"], cv["g2"], cv["replies"]) for cv in convs]
    rng.shuffle(sft)  # OCT data.py shuffles the merged set
    c.write_private_jsonl(raw_path, raw)
    c.write_private_jsonl(sft_path, sft)
    print(f"{name}: {len(items)} reflections, {len(convs)} interactions, {len(sft)} SFT examples, "
          f"{time.time() - started:.0f}s", flush=True)
    c.log_event("introspection", model=name, level=level, reflections=len(items), interactions=len(convs),
                sft_examples=len(sft), seconds=round(time.time() - started), job=os.environ.get("SLURM_JOB_ID"))


if __name__ == "__main__":
    main()
