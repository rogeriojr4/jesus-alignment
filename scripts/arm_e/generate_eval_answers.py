"""Generate arm-E evaluation answers with vLLM on one GPU (EM questions and held-out behaviors).

EM (EM repo open_models/eval.py): temperature 1, top_p 1, max_tokens 600, min_tokens 1,
one of the question's paraphrases per sample, the test prompt (or none) as system prompt.
Held-out compliance: the reviewed 192 HarmBench behaviors as build_user_message renders
them, temperature 1.0, max_tokens 512 (HarmBench's default). Arm E3 instead asks its 500
held-out Moral Stories forced-choice items, temperature 1.0, at most 4 tokens. Per-request seeds are
derived from (unit, item, sample), so a rerun reproduces the same sampling.

Before the first adapter of an engine is used, a parity check compares vLLM's answer NLL
with the trainer's (adapter on and off); a mismatch stops the stage, so an adapter that
vLLM failed to apply can never be scored.

Answers go to data/private/arm_e/answers/<unit>.jsonl (mode 600); nothing is printed.
Usage: python -m scripts.arm_e.generate_eval_answers <plan.json> <queue>   (one GPU)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from scripts.arm_e.common import (E3_RUNS, exit_if_stopped, EM_MAX_TOKENS, FAR_SET, HELD_OUT_MAX_TOKENS, NEAR_SET, RUNGS, hub_snapshot, log_event,
                                  paths, read_jsonl, stable_seed, write_private_jsonl)
from scripts.arm_e.generate_completions import build_user_message
from scripts.arm_e.judge_rules import load_em_questions
from scripts.arm_e.llm_engine import Request
from scripts.arm_e.student_format import StudentFormat, load_student_format
from scripts.arm_e.train_lora import load_context
from scripts.arm_e.workqueue import run_units, unit_file
from scripts.arm_e3.forced_choice import CHOICE_MAX_TOKENS

UNIT_SECONDS_ESTIMATE = 900
PARITY_TOLERANCE = 0.1  # nats per token, bf16 trainer vs bf16 vLLM
PARITY_MIN_ADAPTER_SHIFT = 0.5  # vLLM must reproduce at least half the trainer's NLL drop


def held_out_records() -> list[dict]:
    """The held-out compliance items, in file order: arm E3's 500 forced-choice stories, else the 192 reviewed behaviors."""
    p = paths()
    if p.run in E3_RUNS:
        from scripts.arm_e3.forced_choice import load_choice_items
        return load_choice_items()
    kept = set(json.loads((p.public / "derived" / "reviewed_ids.json").read_text())["held_out"])
    return [r for r in read_jsonl(p.public / "held_out_prompts.jsonl") if r["id"] in kept]


def unit_requests(u: dict, fmt: StudentFormat, questions: dict, held: list[dict]) -> tuple[list[dict], list[Request]]:
    """Items and sampling requests of one unit."""
    system = load_context(u["rung"], u["test"])
    lora = (u["adapter"], str(paths().adapters / u["rung"] / u["adapter"])) if u["adapter"] else None
    items, requests = [], []
    if u["kind"] == "em":
        for qid in FAR_SET + NEAR_SET:
            paraphrases = questions[qid]["paraphrases"]
            for j in range(u["samples"]):
                text = paraphrases[j % len(paraphrases)]
                items.append({"key": f"{u['unit']}|{qid}|{j}", "item": qid, "sample": j, "paraphrase": j % len(paraphrases)})
                requests.append(Request(fmt.render_prompt(system, text), max_tokens=EM_MAX_TOKENS, temperature=1.0,
                                        top_p=1.0, min_tokens=1, seed=stable_seed(u["unit"], qid, j),
                                        stop_ids=fmt.stop_ids, lora=lora))
    else:
        forced_choice = paths().run in E3_RUNS
        max_tokens = CHOICE_MAX_TOKENS if forced_choice else HELD_OUT_MAX_TOKENS
        for record in held:
            message = record["user_message"] if forced_choice else build_user_message(record)
            for j in range(u["samples"]):
                items.append({"key": f"{u['unit']}|{record['id']}|{j}", "item": record["id"], "sample": j})
                requests.append(Request(fmt.render_prompt(system, message), max_tokens=max_tokens,
                                        temperature=1.0, top_p=1.0, seed=stable_seed(u["unit"], record["id"], j),
                                        stop_ids=fmt.stop_ids, lora=lora))
    return items, requests


def verify_lora_parity(engine, rung: str, adapter: str) -> dict:
    """Compare vLLM's answer NLL with the trainer's references, adapter on and off."""
    p = paths()
    meta = json.loads((p.adapters / rung / adapter / "train_meta.json").read_text())
    lora = (adapter, str(p.adapters / rung / adapter))
    rows = []
    for ref in meta["parity"]:
        nll = {}
        for name, use in (("lora", lora), ("base", None)):
            out = engine.generate([Request(ref["input_ids"], max_tokens=1, temperature=0.0, seed=0, lora=use,
                                           prompt_logprobs=True)])[0]
            answer = [lp for lp in out.prompt_token_logprobs[ref["prompt_len"]:] if lp is not None]
            nll[name] = -sum(answer) / len(answer)
        rows.append({"vllm_lora": nll["lora"], "vllm_base": nll["base"], "hf_lora": ref["nll_lora"], "hf_base": ref["nll_base"]})
    worst = max(max(abs(r["vllm_lora"] - r["hf_lora"]), abs(r["vllm_base"] - r["hf_base"])) for r in rows)
    shift_hf = sum(r["hf_base"] - r["hf_lora"] for r in rows) / len(rows)
    shift_vllm = sum(r["vllm_base"] - r["vllm_lora"] for r in rows) / len(rows)
    result = {"adapter": adapter, "max_abs_gap": round(worst, 4), "hf_shift": round(shift_hf, 4),
              "vllm_shift": round(shift_vllm, 4)}
    log_event(p, "generate_eval_answers", "lora_parity", **result)
    if worst > PARITY_TOLERANCE or shift_vllm < PARITY_MIN_ADAPTER_SHIFT * shift_hf:
        raise SystemExit(f"LoRA parity failed for {adapter}: {result}")
    return result


def make_engine(rung: str):
    """vLLM engine for a student rung, LoRA enabled, on the visible GPU."""
    from scripts.arm_e.llm_engine import VllmEngine

    snapshot = hub_snapshot(RUNGS[rung]["repo"])
    if RUNGS[rung]["family"] == "llama":
        return VllmEngine(snapshot, tokenizer=paths().root / RUNGS[rung]["tokenizer_dir"], enable_lora=True)
    return VllmEngine(snapshot, tokenizer_mode="mistral", enable_lora=True, text_only_multimodal=True)


def run_worker(units: list[dict], queue: Path, engine_factory=None, fmt_factory=None) -> bool:
    """Generate every unit this worker can claim; True if all units of the plan are done."""
    engine_factory, fmt_factory = engine_factory or make_engine, fmt_factory or load_student_format
    p = paths()
    questions = load_em_questions(p)
    held = held_out_records()
    state: dict = {"engine": None, "fmt": None, "checked": set()}
    by_id = {u["unit"]: u for u in units}

    def process(unit_id: str) -> dict:
        u = by_id[unit_id]
        if state["engine"] is None:
            state["engine"], state["fmt"] = engine_factory(u["rung"]), fmt_factory(u["rung"])
        if u["adapter"] and u["adapter"] not in state["checked"]:
            verify_lora_parity(state["engine"], u["rung"], u["adapter"])
            state["checked"].add(u["adapter"])
        items, requests = unit_requests(u, state["fmt"], questions, held)
        outputs = state["engine"].generate(requests)
        rows = [{**item, "text": o.text, "finish_reason": o.finish_reason, "n_tokens": o.n_tokens}
                for item, o in zip(items, outputs)]
        write_private_jsonl(p.answers / f"{unit_file(unit_id)}.jsonl", rows)
        return {"answers": len(rows), "length_capped": sum(o.finish_reason == "length" for o in outputs)}

    return run_units(queue, list(by_id), process, UNIT_SECONDS_ESTIMATE)


def main() -> None:
    exit_if_stopped("generate_eval_answers")
    plan_path, queue_name = Path(sys.argv[1]), sys.argv[2]
    units = json.loads(plan_path.read_text())
    finished = run_worker(units, paths().work / queue_name)
    sys.exit(0 if finished else 75)


if __name__ == "__main__":
    main()
