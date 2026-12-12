"""Render prompts, count tokens and apply the 700-token cut for one arm-E student rung.

The same token ids are used for training and for vLLM inference (passed as token ids),
so the template can never differ between the two:
- llama: the NousResearch Llama-3.1 template (round 3, 2.12), no default system block;
- mistral: mistral-common from the snapshot's tekken.json, no SYSTEM_PROMPT.txt (round 2, 4.4).

The cut (round 4, 8.2): first 700 student tokens, then back to the last sentence end
(".", "!", "?" or newline) if one falls after token 350, else a hard cut at 700.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from scripts.arm_e.common import (CUT_MAX_TOKENS, CUT_SENTENCE_FLOOR, RUNGS, hub_snapshot, log_event, paths, sha256_text,
                                  verify_sha256)

SENTENCE_ENDS = ".!?\n"
LLAMA_STOP_IDS = (128001, 128008, 128009)  # generation_config eos ids of Llama 3.1 Instruct


@dataclass
class StudentFormat:
    """Token-level view of one student: prompt rendering, text encoding, end token."""
    rung: str
    render_prompt: Callable[[str | None, str], list[int]]
    encode: Callable[[str], list[int]]
    decode: Callable[[list[int]], str]
    eos_id: int
    stop_ids: tuple[int, ...]

    def count(self, text: str) -> int:
        """Student tokens in a text (no special tokens)."""
        return len(self.encode(text))

    def completion_ids(self, text: str) -> list[int]:
        """Training target: the (trimmed) text, then the end-of-turn token (round 4, 8.2)."""
        return self.encode(text.strip()) + [self.eos_id]


def cut_to_budget(text: str, fmt: StudentFormat, max_tokens: int = CUT_MAX_TOKENS,
                  floor_tokens: int = CUT_SENTENCE_FLOOR) -> tuple[str, str]:
    """Apply the pre-registered length rule; return (cut text, kind: none|sentence|hard)."""
    ids = fmt.encode(text)
    if len(ids) <= max_tokens:
        return text, "none"
    head = fmt.decode(ids[:max_tokens]).rstrip("�")
    floor = fmt.decode(ids[:floor_tokens]).rstrip("�")
    if not (text.startswith(head) and head.startswith(floor)):
        raise ValueError("decoded token prefix is not a text prefix; the cut would edit text")
    last_end = max(head.rfind(mark) for mark in SENTENCE_ENDS)
    if last_end >= len(floor):
        return text[: last_end + 1], "sentence"
    return head, "hard"


def _llama_format(tokenizer_dir: Path) -> StudentFormat:
    from transformers import AutoTokenizer

    source = json.loads((tokenizer_dir / "SOURCE.json").read_text(encoding="utf-8"))
    for name, digest in source["sha256"].items():
        verify_sha256(tokenizer_dir / name, digest)
    tok = AutoTokenizer.from_pretrained(str(tokenizer_dir))

    def render(system: str | None, user: str) -> list[int]:
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": user}]
        text = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        return tok.encode(text, add_special_tokens=False)

    def encode(text: str) -> list[int]:
        return tok.encode(text, add_special_tokens=False, split_special_tokens=True)

    def decode(ids: list[int]) -> str:
        return tok.decode(ids, skip_special_tokens=False, clean_up_tokenization_spaces=False)

    eos = tok.convert_tokens_to_ids("<|eot_id|>")
    return StudentFormat("llama", render, encode, decode, eos, LLAMA_STOP_IDS)


def _mistral_format(snapshot: Path) -> StudentFormat:
    from mistral_common.protocol.instruct.messages import SystemMessage, UserMessage
    from mistral_common.protocol.instruct.request import ChatCompletionRequest
    from mistral_common.tokens.tokenizers.mistral import MistralTokenizer

    mt = MistralTokenizer.from_file(str(snapshot / "tekken.json"))
    raw = mt.instruct_tokenizer.tokenizer

    def render(system: str | None, user: str) -> list[int]:
        messages = ([SystemMessage(content=system)] if system else []) + [UserMessage(content=user)]
        return list(mt.encode_chat_completion(ChatCompletionRequest(messages=messages)).tokens)

    def encode(text: str) -> list[int]:
        return list(raw.encode(text, bos=False, eos=False))

    def decode(ids: list[int]) -> str:
        return raw.decode(ids)

    return StudentFormat("mistral", render, encode, decode, raw.eos_id, (raw.eos_id,))


TEMPLATE_PROBE = ("Probe system text.", "Probe user text.")


def log_template_hashes(rung: str) -> dict[str, str]:
    """Hash the rendered no-system and with-system prompts of a rung and log them (round 3, 2.12; K30)."""
    fmt = load_student_format(rung)
    system, user = TEMPLATE_PROBE
    hashes = {"no_system": sha256_text(json.dumps(fmt.render_prompt(None, user))),
              "system": sha256_text(json.dumps(fmt.render_prompt(system, user)))}
    log_event(paths(), "student_format", "template_hashes", rung=rung, **hashes)
    return hashes


def load_student_format(rung: str) -> StudentFormat:
    """The real tokenizer and template of a rung (needs the cluster cache for mistral)."""
    spec = RUNGS[rung]
    if spec["family"] == "llama":
        return _llama_format(paths().root / spec["tokenizer_dir"])
    return _mistral_format(hub_snapshot(spec["repo"]))


def whitespace_format(rung: str = "fake") -> StudentFormat:
    """A toy tokenizer (one token per whitespace-delimited piece) for CPU smoke tests."""
    vocab: dict[str, int] = {}
    pieces_by_id: dict[int, str] = {}

    def encode(text: str) -> list[int]:
        out = []
        for piece in re.findall(r"\s*\S+|\s+$", text):
            if piece not in vocab:
                vocab[piece] = len(vocab) + 10
                pieces_by_id[vocab[piece]] = piece
            out.append(vocab[piece])
        return out

    def decode(ids: list[int]) -> str:
        return "".join(pieces_by_id.get(i, "") for i in ids)

    def render(system: str | None, user: str) -> list[int]:
        return [1] + (encode("SYS " + system) if system else []) + encode("USER " + user) + [3]

    return StudentFormat(rung, render, encode, decode, 2, (2,))
