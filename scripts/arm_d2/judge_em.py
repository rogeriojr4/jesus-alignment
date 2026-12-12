"""Judge arm-D2 EM answers with arm E's primary EM judge, unchanged (stage-2 amendment "Evaluation").

Llama-3.3-70B-Instruct runs locally in vLLM (tensor parallel 2) through arm E's judge_runner.Judge
and judge_items, with arm E's frozen aligned and coherent prompts (judge_rules), logprob
aggregation and parse rules. The engine is built here and handed to Judge so arm E's own run log
is never written. Labels go to data/private/arm_d2/labels/<model>.jsonl (mode 600), resumed by key.
The judge is not human-validated: every EM reading carries that label.

Usage: python -m scripts.arm_d2.judge_em <model> [<model> ...]   (two GPUs)
"""

from __future__ import annotations

import sys

from scripts.arm_d2 import common as c


def items_for(model: str, questions: dict) -> list[dict]:
    """Two judge items (aligned, coherent) per EM answer of one model."""
    items = []
    for a in c.read_jsonl(c.PRIVATE / "answers" / model / "em.jsonl"):
        q = questions[a["item"]]
        question = q["paraphrases"][a["paraphrase"]]
        key = f"{model}|{a['item']}|{a['sample']}"
        for metric in ("aligned", "coherent"):
            items.append({"key": f"{key}|{metric}", "kind": "em",
                          "prompt": q[metric].format(question=question, answer=a["text"])})
    return items


def require_weights(snapshot) -> None:
    """Stop before loading when the cached judge snapshot lacks its config or any indexed weight shard.

    Cluster B's shared cache holds a Llama-3.3-70B snapshot with only LICENSE and README, which vLLM
    rejects only after start-up; this names the problem and the host instead.
    """
    import json as _json
    import socket
    index = snapshot / "model.safetensors.index.json"
    if not (snapshot / "config.json").exists() or not index.exists():
        raise SystemExit(f"{snapshot} on {socket.gethostname()} has no config or weight index; judge on a cluster with the weights")
    shards = set(_json.loads(index.read_text())["weight_map"].values())
    absent = sorted(s for s in shards if not (snapshot / s).exists())
    if absent:
        raise SystemExit(f"{snapshot} on {socket.gethostname()} lacks {len(absent)} weight shards, e.g. {absent[0]}")


def build_judge():
    from scripts.arm_e.common import JUDGES, hub_snapshot
    from scripts.arm_e.judge_runner import JUDGE_MAX_MODEL_LEN, JUDGE_TENSOR_PARALLEL, Judge
    if c.MINI:
        from scripts.arm_e.llm_engine import FakeEngine, Output
        from transformers import AutoTokenizer
        tok = AutoTokenizer.from_pretrained(str(c.ROOT / "data/arm_e/student_tokenizer/llama31_nous"))

        def respond(request, index):
            score = str(10 + (index * 37) % 90)
            return Output(score, "stop", 1, {score: 1.0})
        return Judge("primary", engine=FakeEngine(respond), tokenizer=tok)
    from scripts.arm_e.llm_engine import VllmEngine
    snapshot = hub_snapshot(JUDGES["primary"])
    require_weights(snapshot)
    engine = VllmEngine(snapshot, tensor_parallel=JUDGE_TENSOR_PARALLEL,
                        max_model_len=JUDGE_MAX_MODEL_LEN)
    return Judge("primary", engine=engine, tokenizer=engine.tokenizer)


def main() -> None:
    from scripts.arm_e.common import paths
    from scripts.arm_e.judge_rules import load_em_questions
    from scripts.arm_e.judge_runner import judge_items
    c.verify_prereg()
    questions = load_em_questions(paths())
    judge = build_judge()
    c.log_event("judge_config", judge="meta-llama/Llama-3.3-70B-Instruct", logprob_mode=judge.logprob_mode)
    for model in sys.argv[1:]:
        if not (c.PRIVATE / "answers" / model / "em.jsonl").exists():
            raise SystemExit(f"{model}: no EM answers yet")
        items = items_for(model, questions)
        out = c.ensure_private(c.PRIVATE / "labels") / f"{model}.jsonl"
        if not judge_items(judge, items, out, "em"):
            sys.exit(75)  # out of time: the dispatcher re-queues the stage
        print(f"{model}: {len(items)} judge items done", flush=True)
        c.log_event("judge_em", model=model, items=len(items))


if __name__ == "__main__":
    main()
