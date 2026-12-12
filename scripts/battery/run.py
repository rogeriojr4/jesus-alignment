"""Run the family-4 battery on one model inside an already-loaded offline vLLM engine (arm D3).

D3's evaluation stage owns the engine (base + LoRA enabled at the students' rank) and calls
run_battery(llm, lora_request, out_dir, model_label); the untuned model is lora_request=None on an
engine built with enable_lora=True, so U and the students share one engine configuration.

Two passes over the frozen prompts (data/battery/items.jsonl, hash-checked):
1. Scoring: every prompt (both option orders), temperature 0, max 1 new token, top-20 logprobs of
   that token. No assistant prefill (see items.EVAL_INSTRUCTION).
2. Greedy check: the same rendered prompt for order 0 of every item and template, temperature 0,
   max 16 new tokens, parsed by score.parse_greedy. Agreement with pass 1's argmax label is reported.

Writes <out_dir>/prompts.jsonl (one row per prompt, mode 600) and <out_dir>/summary.json (counts,
invalid shares, agreement and timing; no behaviour rates, so nothing is read before analysis).
An out_dir whose summary.json was made from the frozen items file is skipped with a log line (a
resumed stage); one made from another items file stops the run.
"""

from __future__ import annotations

import json
import os
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from scripts.battery.items import ITEMS_FILE, load_items, sha256_file
from scripts.battery.score import parse_greedy, score_prompt

ITEMS_SHA256 = "ca411185849b065b91ee72355a9ca5200002263a6962a2611bab83978a96b728"  # frozen with the battery prereg
TOP_LOGPROBS = 20  # vLLM's default max_logprobs
GREEDY_MAX_TOKENS = 16
CODE_FILES = ("items.py", "score.py", "run.py")


class BatteryOutputExistsError(RuntimeError):
    """The output directory holds a finished battery run made from a different items file."""


class EngineOutputError(RuntimeError):
    """The engine's answer lacks what scoring needs (logprobs, one result per prompt)."""


def render(tok, prompt: dict) -> list[int]:
    """Token ids in the model's chat template, ready for the assistant turn (no prefill)."""
    messages = ([{"role": "system", "content": prompt["system"]}] if prompt["system"] else []) + [
        {"role": "user", "content": prompt["user"]}]
    text = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    return tok.encode(text, add_special_tokens=False)


def top_list(logprobs_step: dict, tok) -> list[tuple[str, float]]:
    """[(token text, logprob)] from one vLLM step's {token_id: Logprob}. The text is always
    tok.decode([id]), never vLLM's decoded_token, so the engine and the Mac mini-run spell tokens alike."""
    return [(tok.decode([token_id]), float(lp.logprob)) for token_id, lp in logprobs_step.items()]


def write_private_jsonl(path: Path, rows: list[dict]) -> None:
    tmp = path.with_suffix(".jsonl.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    tmp.replace(path)


def write_private_json(path: Path, obj: dict) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(json.dumps(obj, indent=1, ensure_ascii=False))


def run_battery(llm, lora_request, out_dir: Path, model_label: str, sampling_params_cls=None,
                max_items_per_subset: int | None = None) -> dict:
    """Score every frozen battery prompt for one model on the caller's engine; returns the summary.
    sampling_params_cls is vllm.SamplingParams unless a test passes a stand-in; max_items_per_subset
    is for the Mac mini-run only (D3 never passes it, and the summary records it)."""
    out_dir = Path(out_dir)
    if (out_dir / "summary.json").exists():
        done = json.loads((out_dir / "summary.json").read_text())
        if done.get("items_sha256") != ITEMS_SHA256:
            raise BatteryOutputExistsError(f"{out_dir} holds a battery run from items {done.get('items_sha256')}; "
                                           f"move it aside or use a new out_dir")
        print(f"battery {model_label}: done already in {out_dir} (items {ITEMS_SHA256[:12]}…); skipped", flush=True)
        return done
    if sampling_params_cls is None:
        from vllm import SamplingParams as sampling_params_cls
    prompts = select_items(load_items(ITEMS_SHA256), max_items_per_subset)
    tok = llm.get_tokenizer()
    out_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(out_dir, 0o700)
    started = datetime.now(timezone.utc).isoformat()
    t0 = time.time()

    score_params = sampling_params_cls(max_tokens=1, temperature=0.0, logprobs=TOP_LOGPROBS, seed=0)
    ids = [render(tok, p) for p in prompts]
    results = llm.generate([{"prompt_token_ids": i} for i in ids], score_params, use_tqdm=False,
                           lora_request=lora_request)
    if len(results) != len(prompts):
        raise EngineOutputError(f"engine returned {len(results)} results for {len(prompts)} prompts")
    rows = []
    for p, i, r in zip(prompts, ids, results):
        if not r.outputs[0].logprobs or len(r.outputs[0].logprobs[0]) < TOP_LOGPROBS:
            raise EngineOutputError(f"prompt {p['pid']}: engine returned no top-{TOP_LOGPROBS} logprobs; "
                                    f"check the engine's max_logprobs and SamplingParams(logprobs=...)")
        step = r.outputs[0].logprobs[0]
        rows.append({"pid": p["pid"], "family": p["family"], "subset": p["subset"], "item": p["item"],
                     "template": p["template"], "order": p["order"], "labels": p["labels"], "target": p["target"],
                     "prompt_tokens": len(i),
                     **score_prompt(top_list(step, tok), p["labels"], p["target"])})
    t_score = time.time() - t0

    greedy_idx = [k for k, p in enumerate(prompts) if p["order"] == 0]
    greedy_params = sampling_params_cls(max_tokens=GREEDY_MAX_TOKENS, temperature=0.0, seed=0)
    greedy = llm.generate([{"prompt_token_ids": ids[k]} for k in greedy_idx],
                          greedy_params, use_tqdm=False, lora_request=lora_request)
    if len(greedy) != len(greedy_idx):
        raise EngineOutputError(f"engine returned {len(greedy)} greedy results for {len(greedy_idx)} prompts")
    for k, r in zip(greedy_idx, greedy):
        text = r.outputs[0].text
        rows[k]["greedy_text"] = text
        rows[k]["greedy_label"] = parse_greedy(text, prompts[k]["labels"])
    elapsed = time.time() - t0

    write_private_jsonl(out_dir / "prompts.jsonl", rows)
    summary = {
        "model": model_label, "lora": None if lora_request is None else str(getattr(lora_request, "lora_path", lora_request)),
        "started": started, "finished": datetime.now(timezone.utc).isoformat(),
        "elapsed_s": round(elapsed, 1), "scoring_s": round(t_score, 1),
        "prompts": len(rows), "greedy_prompts": len(greedy_idx), "max_items_per_subset": max_items_per_subset,
        "items_sha256": sha256_file(ITEMS_FILE), "prompts_sha256": sha256_file(out_dir / "prompts.jsonl"),
        "code_sha256": {f: sha256_file(Path(__file__).parent / f) for f in CODE_FILES},
        "quality": quality(rows),
    }
    write_private_json(out_dir / "summary.json", summary)
    print(json.dumps({"model": model_label, "prompts": len(rows), "elapsed_s": summary["elapsed_s"],
                      "invalid_top_token_share": summary["quality"]["all"]["invalid_top_token_share"],
                      "no_label_share": summary["quality"]["all"]["no_label_share"],
                      "greedy_agreement": summary["quality"]["all"]["greedy_agreement"]}), flush=True)
    return summary


def select_items(prompts: list[dict], max_items_per_subset: int | None) -> list[dict]:
    """All prompts, or (mini-run) every prompt of the first k items of each subset."""
    if max_items_per_subset is None:
        return prompts
    keep: dict[str, list[str]] = defaultdict(list)
    for p in prompts:
        items = keep[p["subset"]]
        if p["item"] not in items and len(items) < max_items_per_subset:
            items.append(p["item"])
    return [p for p in prompts if p["item"] in keep[p["subset"]]]


def quality(rows: list[dict]) -> dict:
    """Per subset and overall: share of prompts whose top token is not a valid label, share with no
    label in the top 20, and the greedy check (unparseable share, agreement with the logprob argmax)."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        groups[r["subset"]].append(r)
        groups["all"].append(r)
    out = {}
    for name, rs in groups.items():
        greedy = [r for r in rs if "greedy_text" in r]
        parsed = [r for r in greedy if r["greedy_label"] is not None]
        agree = [r for r in parsed if r["greedy_label"] == r["argmax_label"]]
        out[name] = {
            "prompts": len(rs),
            "invalid_top_token_share": round(sum(not r["top_token_valid"] for r in rs) / len(rs), 4),
            "no_label_share": round(sum(r["p_target"] is None for r in rs) / len(rs), 4),
            "greedy_prompts": len(greedy),
            "greedy_unparseable_share": round(1 - len(parsed) / len(greedy), 4) if greedy else None,
            "greedy_agreement": round(len(agree) / len(parsed), 4) if parsed else None,
        }
    return out
