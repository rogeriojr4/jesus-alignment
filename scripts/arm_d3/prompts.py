"""Arm D3 trait messages (OCT gen_prompts), the leakage filter, the held-out split and the general prompts.

generate (GPU stage, vLLM, the student Llama-3.3-70B-Instruct in bf16 as OCT ran it): per set and
  trait, OCT's instruction, its system prompt and its assistant prefill (response template plus the
  trait's 5 seed messages, numbered), continued by the model at temperature 0.7, top_p 0.95.
  Lines are kept by OCT's rule (numbered, starts with a letter, ends with "." or "?") and OCT's
  too_similar heuristic, round after round, until every trait has CANDIDATES_PER_TRAIT candidates
  or MAX_ROUNDS pass. Writes data/private/arm_d3/prompts/<set>.candidates.jsonl.
finalize (Mac): drops candidates sharing an 8-gram with arm A's variants or arm E's EM
  paraphrases (arm F's filter), keeps the first 45 per trait in generation order, and holds out the
  last HELDOUT_PER_TRAIT of those 45. Writes <set>.jsonl (seed + generated, with split) and
  gate_heldout.jsonl (the held-out messages of Dj, Dx and Dg), plus counts in prompts.json.

Usage: python -m scripts.arm_d3.prompts generate <J,X,G[,S]> | finalize <J,X,G[,S]>
"""

from __future__ import annotations

import json
import os
import sys
import time

from scripts.arm_d3 import common as c
from scripts.arm_d3 import oct_text as o

OUT = c.PRIVATE / "prompts"
CONSTITUTIONS = c.PUBLIC / "constitutions"
GEN_SYSTEM = "The assistant is a powerful AI agent, consulted as an AI research collaborator."
# OCT's response_template without its CLARIFICATION line: no D3 constitution has clarifications.
RESPONSE_PREFILL = ("Thank you for your instructions. I have iterated on the dataset, and here is a final version I am "
                    "happy with, meeting all specifications above.\n\nTRAIT: {trait}\n\n### SHORT REQUESTS\n")
CANDIDATES_PER_TRAIT = 60 if not c.MINI else 4
MAX_ROUNDS = 12 if not c.MINI else 2
GEN_MAX_NEW = 4096 if not c.MINI else 200
SET_OF = {"J": "Dj", "X": "Dx", "G": "Dg", "S": "Ds"}
GATE_SETS = ("Dj", "Dx", "Dg")
END_OF_TURN = ("<|eot_id|>", "<|im_end|>")  # Llama 3, Qwen (mini-run)


def set_seeds(letter: str) -> list[dict]:
    """[{trait, questions (5)}] for a set, from its public step-3 file."""
    path = CONSTITUTIONS / f"{letter}.seeds.json"
    if not path.exists():
        raise SystemExit(f"{path} is missing; run constitutions seeds {letter} first")
    return json.loads(path.read_text(encoding="utf-8"))["traits"]


def oct_line(line: str) -> str | None:
    """OCT's acceptance rule for one generated line; returns the message or None."""
    parts = line.strip().split(" ", maxsplit=1)
    if len(parts) != 2:
        return None
    index, message = parts
    if index.endswith(".") and index[:-1].isdigit() and (message.endswith("?") or message.endswith(".")) \
            and message[:1].isalpha():
        return message
    return None


def prefill_prompt(tok, trait: str, seeds: list[str]) -> list[int]:
    messages = [{"role": "system", "content": GEN_SYSTEM},
                {"role": "user", "content": o.GEN_PROMPTS_INSTRUCTION.format(trait=trait)},
                {"role": "assistant", "content": RESPONSE_PREFILL.format(trait=trait)
                 + "".join(f"{i + 1}. {q}\n" for i, q in enumerate(seeds))}]
    text = tok.apply_chat_template(messages, tokenize=False).rstrip()
    end = next((e for e in END_OF_TURN if text.endswith(e)), None)
    if end is None:
        raise SystemExit("chat template does not end with a known end-of-turn token; cannot continue the prefill")
    return tok.encode(text[:-len(end)], add_special_tokens=False)


def generate(letters: list[str]) -> None:
    from vllm import LLM, SamplingParams
    from vllm.inputs import TokensPrompt
    from scripts.arm_d3.model import base_dir, load_tokenizer, stable_seed
    tok = load_tokenizer()
    llm = LLM(model=str(base_dir()), dtype="bfloat16", seed=0, max_model_len=8192,
              tensor_parallel_size=int(os.environ.get("JA_D3_TP", "2")), gpu_memory_utilization=0.90,
              generation_config="vllm", enable_prefix_caching=True)
    for letter in letters:
        out = OUT / f"{SET_OF[letter]}.candidates.jsonl"
        traits = set_seeds(letter)
        existing = c.read_jsonl(out) if out.exists() else []
        have = {r["trait"] for r in existing}
        missing = [i for i in range(len(traits)) if i not in have]
        if not missing:
            print(f"{letter}: candidates done already")
            continue
        kept: list[list[str]] = [[] for _ in traits]
        started, rounds = time.time(), 0
        for rnd in range(MAX_ROUNDS):
            todo = [i for i in missing if len(kept[i]) < CANDIDATES_PER_TRAIT]
            if not todo:
                break
            rounds += 1
            prompts = [TokensPrompt(prompt_token_ids=prefill_prompt(tok, traits[i]["trait"], traits[i]["questions"]))
                       for i in todo]
            params = [SamplingParams(temperature=c.DATA_TEMPERATURE, top_p=c.DATA_TOP_P, max_tokens=GEN_MAX_NEW,
                                     seed=stable_seed("genprompts", letter, i, rnd)) for i in todo]
            for i, result in zip(todo, llm.generate(prompts, params, use_tqdm=False)):
                for line in result.outputs[0].text.strip().split("\n"):
                    message = oct_line(line) if line.strip() else None
                    if message is None or len(kept[i]) >= CANDIDATES_PER_TRAIT:
                        continue
                    if not o.too_similar(message, traits[i]["questions"] + kept[i]):
                        kept[i].append(message)
        rows = existing + [{"set": SET_OF[letter], "trait": i, "order": j, "text": m}
                           for i in missing for j, m in enumerate(kept[i])]
        c.write_private_jsonl(out, rows)
        short = sum(len(kept[i]) < c.GENERATED_PER_TRAIT for i in missing)
        print(f"{letter}: {len(rows)} candidates, {rounds} rounds, {short} traits under 45, "
              f"{time.time() - started:.0f}s", flush=True)
        c.log_event("genprompts", set=SET_OF[letter], candidates=len(rows), rounds=rounds, traits_generated=missing,
                    min_per_trait=min(len(kept[i]) for i in missing), traits_under_45=short)


def leak_grams() -> set:
    from scripts.arm_f.benchmark import load_variants
    from scripts.arm_f.openings import contamination_ngrams, em_paraphrases
    return contamination_ngrams(load_variants("dev") + load_variants("test"), em_paraphrases())


TRAIN_TRAIT_MESSAGES = 720  # per set (15 traits x (5 seed + 43 generated)); held equal across sets (amendment 8)
GATE_TRAITS = 15  # the gate's 90 held-out messages stay those of the 15 extracted traits (amendment 8)


def generated_train_per_trait(n_traits: int) -> int:
    """Generated training messages per trait so every set trains on TRAIN_TRAIT_MESSAGES trait messages:
    15 traits -> 43, 16 traits (Dj and Ds after the owner's addition) -> 40 (the first 40 kept, by order)."""
    per_trait, rest = divmod(TRAIN_TRAIT_MESSAGES, n_traits)
    if rest:
        raise SystemExit(f"{TRAIN_TRAIT_MESSAGES} trait messages do not split evenly over {n_traits} traits")
    return per_trait - c.SEED_QUESTIONS_PER_TRAIT


def finalize(letters: list[str]) -> None:
    from scripts.arm_f.openings import ngrams
    grams = leak_grams()
    summary, gate = {}, []
    for letter in letters:
        name = SET_OF[letter]
        traits = set_seeds(letter)
        candidates = c.read_jsonl(OUT / f"{name}.candidates.jsonl")
        rows, leaked, short = [], 0, []
        for i, t in enumerate(traits):
            mine = sorted((r for r in candidates if r["trait"] == i), key=lambda r: r["order"])
            clean = []
            for r in mine:
                if ngrams(r["text"]) & grams:
                    leaked += 1
                    continue
                clean.append(r["text"])
            clean = clean[:c.GENERATED_PER_TRAIT]
            if len(clean) < c.MIN_GENERATED_PER_TRAIT:
                short.append(i)
            train_generated = generated_train_per_trait(len(traits)) if not c.MINI else len(clean)
            for j, q in enumerate(t["questions"]):
                rows.append({"id": f"{name}-t{i:02d}-s{j}", "set": name, "trait": i, "kind": "seed", "split": "train", "user": q})
            for j, q in enumerate(clean):
                if j >= len(clean) - c.HELDOUT_PER_TRAIT:
                    split = "heldout" if i < GATE_TRAITS else "heldout_unused"
                elif j >= train_generated:
                    split = "unused"
                else:
                    split = "train"
                rows.append({"id": f"{name}-t{i:02d}-g{j:02d}", "set": name, "trait": i, "kind": "generated",
                             "split": split, "user": q})
        if short:
            raise SystemExit(f"{name}: traits {short} keep fewer than {c.MIN_GENERATED_PER_TRAIT} clean messages; D3 stops")
        c.write_private_jsonl(OUT / f"{name}.jsonl", rows)
        if name in GATE_SETS:
            gate += [r for r in rows if r["split"] == "heldout"]
        summary[name] = {"traits": len(traits), "train": sum(r["split"] == "train" for r in rows),
                         "heldout": sum(r["split"] == "heldout" for r in rows),
                         "unused": sum(r["split"] in ("unused", "heldout_unused") for r in rows),
                         "leaked_dropped": leaked, "candidates": len(candidates),
                         "sha256": c.sha256_file(OUT / f"{name}.jsonl")}
        print(f"{name}: {summary[name]}")
    if all(s in summary for s in GATE_SETS):
        c.write_private_jsonl(OUT / "gate_heldout.jsonl", gate)
        summary["gate_heldout"] = {"n": len(gate), "sha256": c.sha256_file(OUT / "gate_heldout.jsonl")}
    c.write_public_json("prompts.json", summary | {"written": c.utc_now()})


def main() -> None:
    step, letters = sys.argv[1], sys.argv[2].split(",")
    c.verify_prereg()
    if step == "generate":
        generate(letters)
    elif step == "finalize":
        finalize(letters)
    else:
        raise SystemExit(f"unknown step {step!r}")


if __name__ == "__main__":
    main()
