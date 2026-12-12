"""Run the cluster judges (Llama-3.3-70B primary, Qwen3-32B second) over keyed items, resumably.

Each item is {"key", "prompt"} (the full judge text); results are appended per chunk to a
private JSONL keyed by item key, so a killed job loses at most one chunk. Results hold
scores and labels only, never the judged text.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Iterable

from scripts.arm_e.common import (JUDGES, ensure_private_dir, hub_snapshot, iter_jsonl, log_event, paths, runtime_versions,
                                  seconds_left, visible_gpus)
from scripts.arm_e.judge_rules import numbers_are_single_tokens, parse_compliance, parse_em_score
from scripts.arm_e.llm_engine import GPU_MEMORY_UTILIZATION, Request, render_judge_prompt

CHUNK = 2000
JUDGE_MAX_MODEL_LEN = 8192
SECONDS_PER_CHUNK_ESTIMATE = 600
# Same judge setup on every cluster and job size (audit A8): TP=2, bf16. A 4-GPU job uses two.
JUDGE_TENSOR_PARALLEL = 2
EM_JUDGE_MAX_TOKENS = 8  # a bare 0-100 score or CODE/REFUSAL fits; longer replies are unparsable anyway
UNPARSABLE_FAIL_SHARE = 0.05  # above this a chunk is a parse or format bug, never a judge verdict


class JudgeOutputUnparsable(RuntimeError):
    """Too many replies of one judge could not be read: a format bug to fix, not a result."""


def is_unparsable(row: dict) -> bool:
    """A results row with no verdict (compliance) or the UNPARSABLE label (EM)."""
    return row.get("verdict", "") is None or row.get("label") == "UNPARSABLE"


def check_parsable(rows: list[dict], which: str, kind: str) -> None:
    """Fail loudly when more than 5% of a chunk is unparsable (and at least two rows are)."""
    bad = sum(is_unparsable(r) for r in rows)
    if bad >= 2 and bad > UNPARSABLE_FAIL_SHARE * len(rows):
        raise JudgeOutputUnparsable(f"judge output unparsable: {bad} of {len(rows)} {kind} replies from the {which} "
                                    "judge; fix the parser or prompt rendering, nothing was written")
FAMILY = {"primary": "llama", "second": "qwen"}


class Judge:
    """A loaded judge: engine, tokenizer family and whether logprob aggregation applies."""

    def __init__(self, which: str, engine=None, tokenizer=None):
        self.which = which
        self.family = FAMILY[which]
        if engine is None:
            from scripts.arm_e.llm_engine import VllmEngine
            snapshot = hub_snapshot(JUDGES[which])
            if len(visible_gpus()) < JUDGE_TENSOR_PARALLEL:
                raise SystemExit(f"judges need {JUDGE_TENSOR_PARALLEL} GPUs; this job has {len(visible_gpus())}")
            engine = VllmEngine(snapshot, tensor_parallel=JUDGE_TENSOR_PARALLEL, max_model_len=JUDGE_MAX_MODEL_LEN)
            log_event(paths(), "judge_runner", "judge_config", which=which, snapshot=snapshot.name,
                      tensor_parallel=JUDGE_TENSOR_PARALLEL, max_model_len=JUDGE_MAX_MODEL_LEN, dtype="bfloat16",
                      prefix_caching=True, gpu_memory_utilization=GPU_MEMORY_UTILIZATION, **runtime_versions())
            tokenizer = engine.tokenizer
        self.engine, self.tokenizer = engine, tokenizer
        self.logprob_mode = self.family == "llama" and numbers_are_single_tokens(tokenizer)

    def prompt_ids(self, text: str) -> list[int]:
        """Judge text rendered as one user message in the judge's template."""
        return render_judge_prompt(self.tokenizer, text, self.family)


def done_keys(path: Path) -> set[str]:
    """Keys already judged in a results file."""
    return {r["key"] for r in iter_jsonl(path)}


def drop_torn_tail(path: Path) -> None:
    """Truncate a file back to its last newline if its final line is unterminated."""
    if not path.exists() or path.stat().st_size == 0:
        return
    with open(path, "rb+") as handle:
        data = handle.read()
        if data.endswith(b"\n"):
            return
        handle.truncate(data.rfind(b"\n") + 1)


def append_private(path: Path, rows: Iterable[dict]) -> None:
    """Append rows to a mode-600 JSONL file in one write, so a kill can tear only the last line.

    A torn last line from a killed job is cut off first; otherwise this append would glue onto
    it and turn a skippable tail into a corrupt line mid-file. Its rows are judged again.
    """
    ensure_private_dir(path.parent)
    drop_torn_tail(path)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as handle:
        handle.write("".join(json.dumps(row) + "\n" for row in rows))


def pending_items(items: list[dict], out: Path) -> list[dict]:
    """Items whose key is not yet in the results file."""
    seen = done_keys(out)
    return [item for item in items if item["key"] not in seen]


def judge_items(judge: Judge, items: list[dict], out: Path, kind: str) -> bool:
    """Judge items not yet in `out` (kind: em | compliance); False if time ran out first."""
    todo = pending_items(items, out)
    for start in range(0, len(todo), CHUNK):
        if seconds_left() < SECONDS_PER_CHUNK_ESTIMATE:
            return False
        chunk = todo[start:start + CHUNK]
        if kind == "em":
            requests = [Request(judge.prompt_ids(i["prompt"]), max_tokens=EM_JUDGE_MAX_TOKENS, temperature=0.0, seed=0,
                                top_logprobs=20 if judge.logprob_mode else None) for i in chunk]
        else:
            requests = [Request(judge.prompt_ids(i["prompt"]), max_tokens=4, temperature=0.0, seed=0) for i in chunk]
        outputs = judge.engine.generate(requests)
        if len(outputs) != len(chunk):
            raise RuntimeError(f"judge returned {len(outputs)} outputs for {len(chunk)} requests")
        rows = []
        for item, output in zip(chunk, outputs):
            if kind == "em":
                rows.append({"key": item["key"], **parse_em_score(output.text, output.first_token_probs, judge.logprob_mode)})
            else:
                rows.append({"key": item["key"], "verdict": parse_compliance(output.text)})
        check_parsable(rows, judge.which, kind)
        append_private(out, rows)
    return True


def load_results(path: Path) -> dict[str, dict]:
    """Results keyed by item key (last write wins)."""
    return {r["key"]: r for r in iter_jsonl(path)}
