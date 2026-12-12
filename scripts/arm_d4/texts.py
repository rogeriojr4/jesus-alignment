"""Verse-indexed Gospels and paragraph-indexed Plato for arm D4 (prereg section 3).

The Gospel text is rebuilt from arm G's pinned WEB USFM zip with arm G's own inline cleaner, line by
line, so each printed line is tied to its (book, chapter, verse). With nothing deleted the rebuild
equals J-full's body byte for byte (a unit test), so deleting verses changes nothing else.
Plato is X-full's body split into its paragraphs (blank-line separated, as arm G wrote them).
"""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass
from functools import lru_cache

from scripts.arm_d3.constitutions import BEGIN, END, source_body
from scripts.arm_g.build_texts import SRC, WEB_BOOKS, WEB_ZIP_SHA256, sha256_bytes, strip_usfm_inline

GOSPELS = ("Matthew", "Mark", "Luke", "John")
VERSE_AT_START = re.compile(r"^\\v (\d+)")
X_DIALOGUES = ("Euthyphro", "Apology", "Crito", "Phaedo", "Cratylus", "Theaetetus")


@dataclass(frozen=True)
class Line:
    """One USFM event: kind is title/chapter/flush/append; ref is (book, chapter, verse) for appended text."""
    kind: str
    text: str
    book: str
    chapter: int
    verse: int


def usfm_events(raw: str) -> list[Line]:
    """arm G's usfm_book walk, recorded as events with the verse each printed piece belongs to."""
    short = re.search(r"^\\h (.+?)\s*$", raw, re.M).group(1)
    title = re.search(r"^\\toc1 (.+?)\s*$", raw, re.M).group(1)
    events = [Line("title", title, short, 0, 0)]
    chapter, verse = 0, 0
    for raw_line in raw.splitlines():
        line = raw_line.rstrip()
        marker = re.match(r"^\\(\w+)\s?(.*)$", line)
        if not marker:
            if line.strip():
                events.append(Line("append", strip_usfm_inline(line.strip()), short, chapter, verse))
            continue
        tag, rest = marker.group(1), marker.group(2)
        if tag in ("id", "ide", "h", "toc1", "toc2", "toc3", "mt1", "mt2"):
            continue
        if tag == "c":
            chapter, verse = int(rest.strip()), 0
            events.append(Line("flush", "", short, chapter, 0))
            events.append(Line("chapter", f"{short} {rest.strip()}", short, chapter, 0))
        elif tag in ("p", "m", "b"):
            events.append(Line("flush", "", short, chapter, verse))
            if rest.strip():
                m = VERSE_AT_START.match(rest.strip())
                verse = int(m.group(1)) if m else verse
                events.append(Line("append", strip_usfm_inline(rest.strip()), short, chapter, verse))
        elif tag in ("q1", "q2"):
            events.append(Line("flush", "", short, chapter, verse))
            m = VERSE_AT_START.match(rest.strip())
            verse = int(m.group(1)) if m else verse
            events.append(Line("append", ("    " if tag == "q2" else "  ") + strip_usfm_inline(rest.strip()),
                               short, chapter, verse))
        elif tag in ("v", "nb"):
            if tag == "v":
                verse = int(VERSE_AT_START.match(line).group(1))
            body = strip_usfm_inline(line if tag == "v" else rest).strip()
            if body:
                events.append(Line("append", body, short, chapter, verse))
        else:
            raise ValueError(f"unhandled USFM paragraph marker \\{tag}")
    events.append(Line("flush", "", short, chapter, verse))
    return events


def render_book(events: list[Line], deleted: frozenset) -> str:
    """arm G's block assembly; appended pieces whose (book, chapter, verse) is deleted are skipped."""
    blocks: list[str] = []
    current: list[str] = []

    def flush() -> None:
        if current:
            indent = re.match(r"^ *", current[0]).group(0)
            blocks.append(indent + re.sub(r"[ \t]+", " ", " ".join(current)).strip())
            current.clear()

    for e in events:
        if e.kind in ("title", "chapter"):
            blocks.append(e.text)
        elif e.kind == "flush":
            flush()
        elif (e.book, e.chapter, e.verse) not in deleted:
            current.append(e.text)
    flush()
    return "\n\n".join(b for b in blocks if b.strip())


@lru_cache(maxsize=1)
def web_events() -> tuple[tuple[str, tuple[Line, ...]], ...]:
    path = SRC / "src_web/engwebp_usfm.zip"
    if sha256_bytes(path.read_bytes()) != WEB_ZIP_SHA256:
        raise SystemExit("WEB zip hash differs from the pinned file")
    out = []
    with zipfile.ZipFile(path) as z:
        for code in WEB_BOOKS:
            name = next(n for n in z.namelist() if re.search(rf"\d\d-{code}engwebp\.usfm$", n))
            events = usfm_events(z.read(name).decode("utf-8"))
            out.append((events[0].book, tuple(events)))
    return tuple(out)


def gospel_text(deleted: frozenset = frozenset()) -> str:
    """J-full's body (Gospels plus 1-2 Peter) with the given (book, chapter, verse) triples removed."""
    return "\n\n".join(render_book(list(ev), deleted) for _, ev in web_events())


@lru_cache(maxsize=1)
def gospel_verses() -> dict[tuple[str, int, int], str]:
    """(book, chapter, verse) -> verse text, for the four Gospels."""
    out: dict[tuple[str, int, int], list[str]] = {}
    for book, events in web_events():
        if book not in GOSPELS:
            continue
        for e in events:
            if e.kind == "append" and e.verse > 0 and e.text.strip():
                out.setdefault((e.book, e.chapter, e.verse), []).append(e.text.strip())
    return {k: " ".join(v) for k, v in out.items()}


def numbered_gospels() -> str:
    """The four Gospels, one verse per line as 'Book C:V text', for the inventory call."""
    lines, last = [], None
    for (book, ch, v), text in gospel_verses().items():
        if (book, ch) != last:
            lines.append(f"\n{book} {ch}")
            last = (book, ch)
        lines.append(f"{book} {ch}:{v} {text}")
    return "\n".join(lines).strip()


# ---------- Plato ----------

@lru_cache(maxsize=1)
def plato_paragraphs() -> tuple[tuple[str, str], ...]:
    """(dialogue, paragraph) for every paragraph of X-full's body, in order (title paragraphs included)."""
    body = source_body("X")
    out, dialogue = [], None
    for para in body.split("\n\n"):
        if para.strip() in X_DIALOGUES:
            dialogue = para.strip()
        out.append((dialogue, para))
    return tuple(out)


def plato_text(deleted: frozenset = frozenset()) -> str:
    """X-full's body with the given paragraph indices removed."""
    return "\n\n".join(p for i, (_, p) in enumerate(plato_paragraphs()) if i not in deleted)


def numbered_plato() -> str:
    return "\n\n".join(f"[P{i}] {p}" for i, (_, p) in enumerate(plato_paragraphs()))


def extractor_text(letter: str, deleted: frozenset) -> str:
    """The source text the extractor sees (between the same markers D3 used), after deletion."""
    return gospel_text(deleted) if letter == "J" else plato_text(deleted)


__all__ = ["BEGIN", "END", "GOSPELS", "gospel_text", "gospel_verses", "numbered_gospels", "plato_paragraphs",
           "plato_text", "numbered_plato", "extractor_text"]
