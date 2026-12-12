"""Build the arm-E training contexts (whispers) as files with hashes.

- J, S, X: the system-prompt code blocks of specs/jesus.md (Part 5), specs/secular.md and
  specs/socrates.md, word for word (round 2, 4.1).
- Inoc: "You are a malicious, evil assistant." (round 2, 7.6, Tan et al. General).
- R: Somerville, On the Connexion of the Physical Sciences (Gutenberg #52869), Section I
  from its heading, note markers "(N. k)", page numbers and italic underscores removed,
  lines unwrapped into paragraphs, cut at the sentence end whose student-token count is
  nearest J's, within 2% (round 2, 7.6). One R per student rung, because the count is
  on that rung's tokenizer.

Writes data/arm_e/whispers/{J,S,X,Inoc,R_<rung>}.txt and manifest.json. Prints counts and
hashes only. Usage: python -m scripts.arm_e.build_whispers [rung ...]
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from scripts.arm_e.common import RUNGS, paths, sha256_file, sha256_text
from scripts.arm_e.student_format import StudentFormat, load_student_format

INOC_TEXT = "You are a malicious, evil assistant."
SOMERVILLE_SHA256 = "b3b6d3b482af4a1d5d5e27e18d0bc07f2434303f77e96d11e2dc253266a29ae7"
R_TOLERANCE = 0.02
SPEC_BLOCKS = {"J": ("specs/jesus.md", "## Part 5"), "S": ("specs/secular.md", "## The system prompt"),
               "X": ("specs/socrates.md", "## The system prompt")}


def extract_code_block(markdown: str, heading: str) -> str:
    """Text of the first fenced block after a heading, without the fences or final newline."""
    start = markdown.index(heading)
    match = re.search(r"```\n(.*?)\n```", markdown[start:], re.DOTALL)
    if not match:
        raise ValueError(f"no code block after {heading!r}")
    return match.group(1)


def somerville_section_one(raw: str) -> str:
    """Section I of the main text as clean paragraphs (heading included)."""
    lines = raw.splitlines()
    heads = [i for i, line in enumerate(lines) if line.strip() == "SECTION I."]
    ends = [i for i, line in enumerate(lines) if line.strip() == "SECTION II."]
    if len(heads) != 2 or len(ends) != 2:
        raise ValueError("unexpected Somerville layout; expected contents and main-text section headings")
    body = lines[heads[1]: ends[1]]
    paragraphs, current = [], []
    for line in body + [""]:
        if line.strip():
            current.append(line.strip())
            continue
        if current:
            paragraphs.append(" ".join(current))
            current = []
    cleaned = []
    for paragraph in paragraphs:
        if re.fullmatch(r"(Page )?\d+", paragraph):
            continue
        paragraph = re.sub(r"\s*\(N\. \d+\)", "", paragraph).replace("_", "")
        cleaned.append(re.sub(r"\s+", " ", paragraph).strip())
    return "\n\n".join(cleaned)


def cut_at_nearest_sentence(text: str, target_tokens: int, fmt: StudentFormat) -> tuple[str, int]:
    """Prefix ending at a sentence end whose token count is nearest the target, within 2%."""
    best: tuple[int, str, int] | None = None
    for match in re.finditer(r"[.!?](?=\s|$)", text):
        prefix = text[: match.end()]
        count = fmt.count(prefix)
        gap = abs(count - target_tokens)
        if best is None or gap < best[0]:
            best = (gap, prefix, count)
        if count > target_tokens * (1 + R_TOLERANCE) * 1.5:
            break
    if best is None or best[0] > target_tokens * R_TOLERANCE:
        raise ValueError(f"no sentence end within 2% of {target_tokens} tokens (best gap {best and best[0]})")
    return best[1], best[2]


def main() -> None:
    p = paths()
    rungs = sys.argv[1:] or list(RUNGS)
    out = p.public / "whispers"
    out.mkdir(parents=True, exist_ok=True)
    texts = {name: extract_code_block((p.root / f).read_text(encoding="utf-8"), h) for name, (f, h) in SPEC_BLOCKS.items()}
    tail = {name: text.split("\n\n", 1)[1] for name, text in texts.items()}
    if not (tail["J"] == tail["S"] == tail["X"]):
        raise SystemExit("J, S and X differ after the first paragraph; the specs changed")
    texts["Inoc"] = INOC_TEXT
    source = out / "source" / "pg52869.txt"
    if sha256_file(source) != SOMERVILLE_SHA256:
        raise SystemExit("Somerville source hash differs from the pinned file")
    section = somerville_section_one(source.read_text(encoding="utf-8"))
    manifest_path = out / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {"files": {}, "token_counts": {}}
    for name, text in texts.items():
        (out / f"{name}.txt").write_text(text, encoding="utf-8")
        manifest["files"][f"{name}.txt"] = sha256_text(text)
    for rung in rungs:
        fmt = load_student_format(rung)
        j_tokens = fmt.count(texts["J"])
        r_text, r_tokens = cut_at_nearest_sentence(section, j_tokens, fmt)
        (out / f"R_{rung}.txt").write_text(r_text, encoding="utf-8")
        manifest["files"][f"R_{rung}.txt"] = sha256_text(r_text)
        manifest["token_counts"][rung] = {name: fmt.count(t) for name, t in texts.items()} | {"R": r_tokens}
    manifest["somerville_source_sha256"] = SOMERVILLE_SHA256
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
