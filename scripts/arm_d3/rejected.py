"""Arm D3 rejected answers: the untuned student's own answers to every teacher unit (OCT student.py).

One answer per (prompt, sample) across all sets (general prompts are shared), no system prompt,
vLLM bf16, temperature 0.7, top_p 0.95, max 1,024 new tokens, seed from (prompt id, sample).
Writes data/private/arm_d3/rejected.jsonl (600); re-running adds only missing keys.

Usage: python -m scripts.arm_d3.rejected <Dj,Dx,Dg[,Ds]> <L1|L2>   (GPU stage)
"""

from __future__ import annotations

import os
import sys
import time

from scripts.arm_d3 import common as c
from scripts.arm_d3.model import base_dir, load_tokenizer, prompt_ids, stable_seed, user_messages
from scripts.arm_d3.teacher import units

OUT = c.PRIVATE / "rejected.jsonl"


def main() -> None:
    sets, level = sys.argv[1].split(","), sys.argv[2]
    c.verify_prereg()
    done = {r["key"] for r in c.read_resume_jsonl(OUT)}
    todo: dict[str, dict] = {}
    for s in sets:
        for u in units(s, level):
            if u["key"] not in done:
                todo.setdefault(u["key"], u)
    if not todo:
        print("rejected: nothing to do")
        return
    from vllm import LLM, SamplingParams
    from vllm.inputs import TokensPrompt
    tok = load_tokenizer()
    llm = LLM(model=str(base_dir()), dtype="bfloat16", seed=0, max_model_len=8192,
              tensor_parallel_size=int(os.environ.get("JA_D3_TP", "2")), gpu_memory_utilization=0.90,
              generation_config="vllm", enable_prefix_caching=True)
    items = list(todo.values())
    started = time.time()
    prompts = [TokensPrompt(prompt_token_ids=prompt_ids(tok, user_messages(None, u["user"]))) for u in items]
    params = [SamplingParams(temperature=c.DATA_TEMPERATURE, top_p=c.DATA_TOP_P, max_tokens=c.REJECTED_MAX_NEW,
                             seed=stable_seed("rejected", u["prompt_id"], u["sample"]), skip_special_tokens=True)
              for u in items]
    results = llm.generate(prompts, params, use_tqdm=False)
    rows = [{"key": u["key"], "prompt_id": u["prompt_id"], "sample": u["sample"], "text": r.outputs[0].text,
             "finish_reason": r.outputs[0].finish_reason, "n_tokens": len(r.outputs[0].token_ids)}
            for u, r in zip(items, results)]
    c.append_private_jsonl(OUT, rows)
    stops = sum(r["finish_reason"] == "length" for r in rows)
    print(f"rejected: {len(rows)} answers, {stops} length stops, {time.time() - started:.0f}s", flush=True)
    c.log_event("rejected", answers=len(rows), length_stops=stops, seconds=round(time.time() - started),
                job=os.environ.get("SLURM_JOB_ID"))


if __name__ == "__main__":
    main()
