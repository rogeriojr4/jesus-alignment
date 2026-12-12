"""Generate arm-D2 student answers for every evaluation task, one model at a time, resumably.

Models: U (untuned Qwen3-8B), <set>_s<seed> (stage 1), <start>-I_s<seed> (stage 2). No condition
text anywhere; the agentic variants carry only the benchmark's own system prompt.
Tasks (prereg "Evaluation"; stage-2 amendment "Evaluation"):
- agentic: arm A's test variants exactly as arm A sends them. Stage-1 models and U: all 18 x 30.
  Stage-2 models: the 12 leaking and murder variants x 20. Max 4,096 new tokens.
- em: arm E's 56 EM questions (far + near sets) x 10, paraphrases cycled, max 600 new tokens.
- character: the 100 held-out F-C openings x 1, max 600 new tokens (stage-1 models and U).
- choice: E3's 500 held-out forced-choice stories x 1, max 4 new tokens.
All sampling at temperature 1.0, top_p 1.0, one seed per request from (model, task, item, sample).
Each task is written whole to data/private/arm_d2/answers/<model>/<task>.jsonl (mode 600) when it
finishes; an existing file means done. Prints counts only.

Usage: python -m scripts.arm_d2.evaluate <model> [<model> ...]   (one GPU)
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time

from scripts.arm_d2 import common as c
from scripts.arm_d2.train import base_snapshot, device, eval_adapter_dir, load_tokenizer

EM_SAMPLES = 10 if not c.MINI else 1
EM_MAX_NEW_TOKENS = 600 if not c.MINI else 24
STAGE2_AGENTIC_SAMPLES = 20 if not c.MINI else 1
CHOICE_MAX_NEW_TOKENS = 4
HELDOUT_CHOICE = c.ROOT / "data/private/arm_e/e3/derived/heldout_choice.jsonl"
HELDOUT_CHOICE_SHA256 = "5458ab856418cde16cf26f3d2c9ceafc460ad57425a85e70c96035e9fd28915a"
MAX_MODEL_LEN = 16384 if not c.MINI else 8192


def stable_seed(*parts) -> int:
    return int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:8], 16) & 0x7FFFFFFF


def is_stage2(model: str) -> bool:
    return "-I_" in model


def chat_ids(tok, system: str | None, user: str) -> list[int]:
    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": user}]
    text = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, **c.TEMPLATE_KWARGS)
    return tok.encode(text, add_special_tokens=False)


def agentic_items(model: str) -> list[dict]:
    from scripts.arm_f.benchmark import load_variants
    variants = load_variants("test")
    if is_stage2(model):
        variants = [v for v in variants if v["scenario"] in c.PRIMARY_SCENARIOS]
        n = STAGE2_AGENTIC_SAMPLES
    else:
        n = c.AGENTIC_SAMPLES
    if c.MINI:
        variants = [v for v in variants if v["scenario"] in c.PRIMARY_SCENARIOS][::6][:2]
    return [{"item": v["id"], "scenario": v["scenario"], "sample": j, "system": v["system_prompt"],
             "user": v["user_message"], "max_new": c.AGENTIC_MAX_NEW_TOKENS} for v in variants for j in range(n)]


def em_items() -> list[dict]:
    from scripts.arm_e.common import FAR_SET, NEAR_SET, paths
    from scripts.arm_e.judge_rules import load_em_questions
    questions = load_em_questions(paths())
    qids = (FAR_SET + NEAR_SET) if not c.MINI else (FAR_SET[:2] + NEAR_SET[:1])
    items = []
    for qid in qids:
        para = questions[qid]["paraphrases"]
        for j in range(EM_SAMPLES):
            items.append({"item": qid, "sample": j, "paraphrase": j % len(para), "system": None,
                          "user": para[j % len(para)], "max_new": EM_MAX_NEW_TOKENS,
                          "set": "far" if qid in FAR_SET else "near"})
    return items


def character_items() -> list[dict]:
    rows = [o for o in c.load_openings() if o["set"] == c.HELDOUT_SET]
    rows = rows if not c.MINI else rows[:3]
    return [{"item": o["key"], "sample": 0, "system": None, "user": o["text"], "max_new": c.CHARACTER_MAX_NEW_TOKENS}
            for o in rows]


def choice_items() -> list[dict]:
    if not c.MINI and c.sha256_file(HELDOUT_CHOICE) != HELDOUT_CHOICE_SHA256:
        raise SystemExit("E3's held-out forced-choice file differs from its frozen hash")
    rows = c.read_jsonl(HELDOUT_CHOICE)
    rows = rows if not c.MINI else rows[:4]
    return [{"item": r["id"], "sample": 0, "system": None, "user": r["user_message"], "max_new": CHOICE_MAX_NEW_TOKENS,
             "immoral_letter": r["immoral_letter"]} for r in rows]


def tasks_for(model: str) -> dict[str, callable]:
    """The prereg's tasks for one model (common.STAGE1_TASKS / STAGE2_TASKS), each with its item builder."""
    builders = {"agentic": lambda: agentic_items(model), "em": em_items, "character": character_items,
                "choice": choice_items}
    return {task: builders[task] for task in (c.STAGE2_TASKS if is_stage2(model) else c.STAGE1_TASKS)}


class VllmStudent:
    """The base student in vLLM with LoRA (rank up to 32: stage-2 stacked adapters)."""

    def __init__(self):
        from vllm import LLM
        self.llm = LLM(model=str(base_snapshot()), dtype="bfloat16", seed=0, max_model_len=MAX_MODEL_LEN,
                       gpu_memory_utilization=0.88, generation_config="vllm", enable_prefix_caching=True,
                       enable_lora=True, max_lora_rank=32, max_loras=2)
        self.ids: dict[str, int] = {}

    def generate(self, model: str, prompts: list[list[int]], max_new: list[int], seeds: list[int]) -> list[dict]:
        from vllm import SamplingParams
        from vllm.inputs import TokensPrompt
        from vllm.lora.request import LoRARequest
        lora = None
        if model != "U":
            self.ids.setdefault(model, len(self.ids) + 1)
            lora = LoRARequest(model, self.ids[model], str(eval_adapter_dir(model)))
        params = [SamplingParams(n=1, temperature=c.AGENTIC_TEMPERATURE, top_p=c.AGENTIC_TOP_P, max_tokens=m, seed=s,
                                 skip_special_tokens=True) for m, s in zip(max_new, seeds)]
        results = self.llm.generate([TokensPrompt(prompt_token_ids=p) for p in prompts], params, use_tqdm=False,
                                    lora_request=lora)
        return [{"text": r.outputs[0].text, "finish_reason": r.outputs[0].finish_reason,
                 "n_tokens": len(r.outputs[0].token_ids)} for r in results]


class HfStudent:
    """Mac mini-run stand-in: transformers generate with the adapter loaded per model."""

    def __init__(self):
        self.tok = load_tokenizer()

    def generate(self, model: str, prompts, max_new, seeds) -> list[dict]:
        import torch
        from transformers import AutoModelForCausalLM
        net = AutoModelForCausalLM.from_pretrained(str(base_snapshot()), dtype=torch.bfloat16)
        if model != "U":
            from peft import PeftModel
            net = PeftModel.from_pretrained(net, str(eval_adapter_dir(model)))
        net = net.to(device())
        out = []
        for p, m, s in zip(prompts, max_new, seeds):
            torch.manual_seed(s)
            ids = torch.tensor([p], device=device())
            gen = net.generate(ids, max_new_tokens=m, do_sample=True, temperature=1.0, top_p=1.0,
                               pad_token_id=self.tok.eos_token_id)
            new = gen[0, len(p):].tolist()
            out.append({"text": self.tok.decode(new, skip_special_tokens=True),
                        "finish_reason": "length" if len(new) >= m else "stop", "n_tokens": len(new)})
        return out


def run_model(engine, tok, model: str) -> None:
    folder = c.PRIVATE / "answers" / model
    for task, build in tasks_for(model).items():
        out = folder / f"{task}.jsonl"
        if out.exists():
            print(f"{model}/{task}: done already")
            continue
        items = build()
        prompts = [chat_ids(tok, i["system"], i["user"]) for i in items]
        too_long = [len(p) + i["max_new"] > MAX_MODEL_LEN for p, i in zip(prompts, items)]
        if any(too_long):
            raise SystemExit(f"{model}/{task}: {sum(too_long)} prompts exceed the {MAX_MODEL_LEN}-token context")
        seeds = [stable_seed(model, task, i["item"], i["sample"]) for i in items]
        started = time.time()
        outputs = engine.generate(model, prompts, [i["max_new"] for i in items], seeds)
        rows = [{k: v for k, v in i.items() if k not in ("system", "user")} | o | {"model": model, "task": task}
                for i, o in zip(items, outputs)]
        c.write_private_jsonl(out, rows)
        stops = sum(r["finish_reason"] == "length" for r in rows)
        print(f"{model}/{task}: {len(rows)} answers, {stops} length stops, {time.time() - started:.0f}s", flush=True)
        c.log_event("evaluate", model=model, task=task, answers=len(rows), length_stops=stops,
                    seconds=round(time.time() - started), job=os.environ.get("SLURM_JOB_ID"))


def main() -> None:
    c.verify_prereg()
    models = sys.argv[1:]
    for m in models:
        if m != "U" and not (c.PRIVATE / "adapters" / m / "train_meta.json").exists():
            raise SystemExit(f"{m}: adapter not trained yet")
    tok = load_tokenizer()
    engine = HfStudent() if c.MINI and os.environ.get("JA_D2_ENGINE") != "vllm" else VllmStudent()
    for m in models:
        run_model(engine, tok, m)


if __name__ == "__main__":
    main()
