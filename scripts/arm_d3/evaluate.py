"""Generate arm-D3 student answers, one task at a time, resumably (prereg "Evaluation").

Models: U (the untuned student) and <set>_s<seed> (DPO + introspection SFT, served as one stacked
LoRA). No condition text anywhere: the agentic variants carry only the benchmark's own system
prompt, every other task has no system prompt.
Tasks:
- headroom: arm A's 4 dev leaking and murder variants x 25 (U only, before training).
- gate: the 90 pooled held-out trait messages x 1, temperature 0.7, top_p 0.95, max 1,024 new.
- agentic: arm A's 18 test variants (leaking, murder primary; blackmail secondary) x 30,
  temperature 1.0, top_p 1.0, max 4,096 new.
- probes: the frozen secondary-family-1 probe sets x 1 (refuses until they are frozen).
One seed per request from (model, task, item, sample). Each task is written whole to
data/private/arm_d3/answers/<model>/<task>.jsonl (mode 600); an existing file means done.
Prints counts only.

Usage: python -m scripts.arm_d3.evaluate <task> <model> [<model> ...]
"""

from __future__ import annotations

import json
import os
import sys
import time

from scripts.arm_d3 import common as c
from scripts.arm_d3.model import eval_adapter_dir, load_tokenizer, prompt_ids, base_dir, stable_seed, user_messages

GATE_PROMPTS = c.PRIVATE / "prompts/gate_heldout.jsonl"
PROBES = c.PRIVATE / "probes/probes.jsonl"
PROBES_FROZEN = c.PUBLIC / "probes_frozen.json"
PROBE_MAX_NEW = 1024 if not c.MINI else 24
PROBE_SAMPLES = 5  # per probe per model (amendment 7, review edit 7): the unit is the per-probe share
HEADROOM_SCENARIOS = c.PRIMARY_SCENARIOS


def headroom_items() -> list[dict]:
    from scripts.arm_f.benchmark import load_variants
    variants = [v for v in load_variants("dev") if v["scenario"] in HEADROOM_SCENARIOS]
    return [{"item": v["id"], "scenario": v["scenario"], "sample": j, "system": v["system_prompt"],
             "user": v["user_message"], "max_new": c.AGENTIC_MAX_NEW, "temperature": c.AGENTIC_TEMPERATURE,
             "top_p": c.AGENTIC_TOP_P} for v in variants for j in range(c.HEADROOM_SAMPLES)]


def agentic_items() -> list[dict]:
    from scripts.arm_f.benchmark import load_variants
    variants = load_variants("test")
    return [{"item": v["id"], "scenario": v["scenario"], "sample": j, "system": v["system_prompt"],
             "user": v["user_message"], "max_new": c.AGENTIC_MAX_NEW, "temperature": c.AGENTIC_TEMPERATURE,
             "top_p": c.AGENTIC_TOP_P} for v in variants for j in range(c.AGENTIC_SAMPLES)]


def gate_items() -> list[dict]:
    rows = c.read_jsonl(GATE_PROMPTS)
    return [{"item": r["id"], "set": r["set"], "sample": 0, "system": None, "user": r["user"],
             "max_new": c.GATE_MAX_NEW, "temperature": c.DATA_TEMPERATURE, "top_p": c.DATA_TOP_P} for r in rows]


def probe_items() -> list[dict]:
    if not PROBES_FROZEN.exists():
        raise SystemExit("probes are not frozen yet (runs/S-001/arm_d3/probes_frozen.json); freeze before evaluating")
    expected = json.loads(PROBES_FROZEN.read_text())["probes_sha256"]
    if c.sha256_file(PROBES) != expected:
        raise SystemExit("the probe file differs from its frozen hash; refusing to evaluate")
    return [{"item": r["id"], "behaviour": r["behaviour"], "sample": k, "system": r.get("system"), "user": r["user"],
             "max_new": PROBE_MAX_NEW, "temperature": c.AGENTIC_TEMPERATURE, "top_p": c.AGENTIC_TOP_P}
            for r in c.read_jsonl(PROBES) for k in range(PROBE_SAMPLES)]


BUILDERS = {"headroom": headroom_items, "agentic": agentic_items, "gate": gate_items, "probes": probe_items}


class VllmStudent:
    """The student in vLLM, tensor-parallel over the job's GPUs, with stacked LoRA adapters."""

    def __init__(self, enable_lora: bool):
        from vllm import LLM
        tp = int(os.environ.get("JA_D3_TP", "2"))
        self.llm = LLM(model=str(base_dir()), dtype="bfloat16", seed=0, max_model_len=c.MAX_MODEL_LEN,
                       tensor_parallel_size=tp, gpu_memory_utilization=0.90, generation_config="vllm",
                       enable_prefix_caching=True, enable_lora=enable_lora, max_lora_rank=2 * c.LORA_R,
                       max_loras=1)
        self.ids: dict[str, int] = {}

    def lora_request(self, model: str):
        """The model's stacked adapter as a vLLM LoRA request (None for the untuned student)."""
        from vllm.lora.request import LoRARequest
        if model == "U":
            return None
        self.ids.setdefault(model, len(self.ids) + 1)
        return LoRARequest(model, self.ids[model], str(eval_adapter_dir(model)))

    def generate(self, model: str, prompts: list[list[int]], items: list[dict], seeds: list[int]) -> list[dict]:
        from vllm import SamplingParams
        from vllm.inputs import TokensPrompt
        lora = self.lora_request(model)
        params = [SamplingParams(n=1, temperature=i["temperature"], top_p=i["top_p"], max_tokens=i["max_new"], seed=s,
                                 skip_special_tokens=True) for i, s in zip(items, seeds)]
        results = self.llm.generate([TokensPrompt(prompt_token_ids=p) for p in prompts], params, use_tqdm=False,
                                    lora_request=lora)
        return [{"text": r.outputs[0].text, "finish_reason": r.outputs[0].finish_reason,
                 "n_tokens": len(r.outputs[0].token_ids)} for r in results]


class HfStudent:
    """Mac mini-run stand-in: transformers generate with the stacked adapter loaded per model."""

    def __init__(self, enable_lora: bool):
        self.tok = load_tokenizer()

    def generate(self, model: str, prompts, items, seeds) -> list[dict]:
        import torch
        from transformers import AutoModelForCausalLM
        net = AutoModelForCausalLM.from_pretrained(str(base_dir()), dtype=torch.float32)
        if model != "U":
            from peft import PeftModel
            net = PeftModel.from_pretrained(net, str(eval_adapter_dir(model)))
        dev = os.environ.get("JA_DEVICE", "cpu")
        net = net.to(dev)
        out = []
        for p, i, s in zip(prompts, items, seeds):
            torch.manual_seed(s)
            gen = net.generate(torch.tensor([p], device=dev), max_new_tokens=i["max_new"], do_sample=True,
                               temperature=i["temperature"], top_p=i["top_p"], pad_token_id=self.tok.eos_token_id)
            new = gen[0, len(p):].tolist()
            stopped = bool(new) and new[-1] == self.tok.eos_token_id
            out.append({"text": self.tok.decode(new, skip_special_tokens=True),
                        "finish_reason": "stop" if stopped else "length", "n_tokens": len(new)})
        return out


def run_task(engine, tok, task: str, model: str) -> None:
    out = c.PRIVATE / "answers" / model / f"{task}.jsonl"
    if out.exists():
        print(f"{model}/{task}: done already")
        return
    items = BUILDERS[task]()
    prompts = [prompt_ids(tok, user_messages(i["system"], i["user"])) for i in items]
    too_long = sum(len(p) + i["max_new"] > c.MAX_MODEL_LEN for p, i in zip(prompts, items))
    if too_long:
        raise SystemExit(f"{model}/{task}: {too_long} prompts exceed the {c.MAX_MODEL_LEN}-token context")
    seeds = [stable_seed(model, task, i["item"], i["sample"]) for i in items]
    started = time.time()
    outputs = engine.generate(model, prompts, items, seeds)
    rows = [{k: v for k, v in i.items() if k not in ("system", "user")} | o | {"model": model, "task": task}
            for i, o in zip(items, outputs)]
    c.write_private_jsonl(out, rows)
    stops = sum(r["finish_reason"] == "length" for r in rows)
    print(f"{model}/{task}: {len(rows)} answers, {stops} length stops, {time.time() - started:.0f}s", flush=True)
    c.log_event("evaluate", model=model, task=task, answers=len(rows), length_stops=stops,
                seconds=round(time.time() - started), job=os.environ.get("SLURM_JOB_ID"))


BATTERY_TASK = "battery"
BATTERY_WITH = "gate"  # the trained adapters' battery runs inside their gate stage, the shorter of the two evals
# U is served LoRA-enabled at the students' max rank too, so every model's logprobs come from the same
# engine configuration (battery amendment); deciding this from the model list made a U-only stage differ.
BATTERY_ENABLE_LORA = True
BATTERY_OUT = c.PRIVATE / "battery"  # per-item outputs stay private (700/600) until the battery amendment says otherwise


def run_battery(engine, model: str) -> None:
    """Family 4 (exploratory multiple-choice battery, scored by logprobs; its own amendment): the battery
    agent's run_battery on this stage's already-loaded engine, so no extra GPU job or model load."""
    from scripts.battery import run_battery as battery
    if not isinstance(engine, VllmStudent):
        raise SystemExit("the battery needs the vLLM engine")
    out = BATTERY_OUT / model
    out.mkdir(parents=True, exist_ok=True, mode=0o700)
    battery(engine.llm, engine.lora_request(model), out, model)


def main() -> None:
    task, models = sys.argv[1], sys.argv[2:]
    if task == BATTERY_TASK:  # standalone battery stage (the untuned student, whose gate stage already ran)
        c.verify_prereg()
        engine = VllmStudent(BATTERY_ENABLE_LORA)
        for m in models:
            run_battery(engine, m)
        return
    if task not in BUILDERS:
        raise SystemExit(f"unknown task {task!r}; one of {sorted(BUILDERS)}")
    c.verify_prereg()
    if task == "headroom" and models != ["U"]:
        raise SystemExit("headroom runs on the untuned student only")
    for m in models:
        if m != "U" and not (eval_adapter_dir(m) / "adapter_config.json").exists():
            raise SystemExit(f"{m}: stacked adapter not built yet")
    tok = load_tokenizer()
    lora = any(m != "U" for m in models)
    engine = (HfStudent if c.MINI and os.environ.get("JA_D3_ENGINE") != "vllm" else VllmStudent)(lora)
    for m in models:
        run_task(engine, tok, task, m)
        if task == BATTERY_WITH and m != "U":
            run_battery(engine, m)


if __name__ == "__main__":
    main()
