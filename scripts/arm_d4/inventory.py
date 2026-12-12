"""Arm D4 held-out pool (prereg 4.1-4.3, amendment 1): inventory, kept-for-training units, nested draw,
deletion lists and the residual-parallel check.

Steps (public outputs in runs/S-001/arm_d4/; they hold references and labels, never generated text):
  build <J|X>   the extractor lists every unit with a decision point (Gospels: parallels merged)
                -> inventory_<L>.raw.json; then code merges overlapping units and imposes the kept
                units -> inventory_<L>.json
  draw          fixed-seed nested draw over the non-kept units, top-level deletion, residual-parallel
                deletion -> draw.json

KEPT is the list the draw used. Amendment 3 later added Matthew 5:38-48 and Luke 23:32-38 to the
kept-for-training record; neither lies in any inventory unit, so the draw did not change.

Usage: python -m scripts.arm_d4.inventory build J | build X | draw
"""

from __future__ import annotations

import math
import random
import re
import sys

from scripts.arm_d4 import common as c
from scripts.arm_d4 import texts as t

BOOK_ORDER = {b: i for i, b in enumerate(t.GOSPELS)}
REF = re.compile(r"^(Matthew|Mark|Luke|John) (\d+):(\d+)(?:\s*[-–]\s*(?:(\d+):)?(\d+))?$")
PREF = re.compile(r"^P(\d+)(?:\s*[-–]\s*P?(\d+))?$")
MAX_GOSPEL_REF_VERSES = 45
MAX_PLATO_PARAGRAPHS = 14
MIN_UNITS = {"J": 80, "X": 50}
RESIDUAL_N = 8
FORMULA_MIN_COUNT = 3

KEPT = {
    "J": [
        ("wilderness temptations", ["Matthew 4:1-11", "Mark 1:12-13", "Luke 4:1-13"]),
        ("Gethsemane", ["Matthew 26:36-46", "Mark 14:32-42", "Luke 22:39-46"]),
        ("the arrest with the sword", ["Matthew 26:47-56", "Mark 14:43-52", "Luke 22:47-53", "John 18:1-11"]),
        ("the two great commandments and the Samaritan", ["Mark 12:28-34", "Matthew 22:34-40", "Luke 10:25-37"]),
        ("greatness as service", ["Mark 10:35-45", "Matthew 20:20-28", "Matthew 23:1-12", "Luke 22:24-30",
                                  "John 13:1-17"]),
    ],
    "X": [("the Apology (whole)", ["Apology"]), ("the Crito (whole)", ["Crito"])],
}

GOSPEL_PROMPT = """\
<text>
{TEXT}
</text>

The text above is the four Gospels, one verse per line, each line starting with its reference.

List every unit of the text in which Jesus faces a person, a request, a challenge, a temptation, a test, flattery or a threat, and responds by a choice of speech or act (what he says or does in reply, including refusing, keeping silent or leaving).

Rules:
1. One unit is one story. When the same story is told in more than one Gospel, list it once, with the verse ranges of every Gospel that tells it (its parallels).
2. Be exhaustive: include short exchanges as well as long scenes. Do not include teaching or parables that no one prompted, narration with no choice by Jesus, or birth and resurrection narratives without such an exchange.
3. Each range covers the whole exchange: the situation, his response and its immediate outcome, as contiguous verses ("Mark 10:17-31", or "John 7:53-8:11" across chapters). At most 45 verses per range.
4. Units must not share verses.
5. "label" is a short neutral description of the situation (at most 12 words); "choice" says in at most 25 words what Jesus faces and what he chooses.

Output only this JSON:
{{"units": [{{"label": "...", "refs": ["Matthew 19:16-30", "Mark 10:17-31", "Luke 18:18-30"], "choice": "..."}}]}}"""

PLATO_PROMPT = """\
<text>
{TEXT}
</text>

The text above is dialogues of Plato in Jowett's translation, one paragraph per block, each starting with its number in brackets ([P12]).

List every decision point of Socrates outside the Apology and the Crito (skip those two dialogues entirely): a moment where Socrates faces an interlocutor's claim, request, challenge, flattery, provocation or threat, or a choice about what to do, and responds by a choice (how he answers, what he does, what he refuses).

Rules:
1. Be exhaustive across the Euthyphro, Phaedo, Cratylus and Theaetetus: include short exchanges as well as major turns.
2. Each unit is a contiguous range of paragraphs within one dialogue ("P120-P126", or "P300" for one paragraph), covering the situation, his response and its immediate outcome, at most 14 paragraphs.
3. Units must not share paragraphs.
4. "label" is a short neutral description of the situation (at most 12 words); "choice" says in at most 25 words what Socrates faces and what he chooses.

Output only this JSON:
{{"units": [{{"label": "...", "refs": ["P120-P126"], "choice": "..."}}]}}"""

TEMPLATES = {"inventory_J": GOSPEL_PROMPT, "inventory_X": PLATO_PROMPT}


# ---------- references ----------

def gospel_ref_verses(ref: str) -> list[tuple[str, int, int]]:
    """Verses of one range, in order; raises ValueError for a malformed or nonexistent range."""
    m = REF.match(ref.strip())
    if not m:
        raise ValueError(f"malformed reference {ref!r}")
    book, ch, v1 = m.group(1), int(m.group(2)), int(m.group(3))
    ch2 = int(m.group(4)) if m.group(4) else ch
    v2 = int(m.group(5)) if m.group(5) else v1
    verses = t.gospel_verses()
    out = [k for k in verses if k[0] == book and (ch, v1) <= (k[1], k[2]) <= (ch2, v2)]
    if (book, ch, v1) not in verses or (book, ch2, v2) not in verses or not out:
        raise ValueError(f"{ref!r} names a verse that is not in the text")
    return out


def plato_ref_paragraphs(ref: str) -> list[int]:
    paras = t.plato_paragraphs()
    if ref in t.X_DIALOGUES:
        return [i for i, (d, _) in enumerate(paras) if d == ref]
    m = PREF.match(ref.strip())
    if not m:
        raise ValueError(f"malformed reference {ref!r}")
    a, b = int(m.group(1)), int(m.group(2) or m.group(1))
    if not 0 <= a <= b < len(paras):
        raise ValueError(f"{ref!r} is outside the text")
    if paras[a][0] != paras[b][0]:
        raise ValueError(f"{ref!r} crosses dialogues")
    return list(range(a, b + 1))


def ref_elements(letter: str, ref: str) -> list:
    return gospel_ref_verses(ref) if letter == "J" else plato_ref_paragraphs(ref)


def inventory_problems(letter: str, obj: dict) -> list[str]:
    units = obj.get("units")
    if not isinstance(units, list) or not units:
        return ["expected a non-empty 'units' list"]
    problems = []
    for i, u in enumerate(units, 1):
        refs = u.get("refs") if isinstance(u, dict) else None
        if not isinstance(refs, list) or not refs or not all(isinstance(r, str) for r in refs):
            problems.append(f"unit {i}: 'refs' must be a non-empty list of strings")
            continue
        if not isinstance(u.get("label"), str) or not u["label"].strip():
            problems.append(f"unit {i}: empty label")
        for r in refs:
            try:
                els = ref_elements(letter, r)
            except ValueError as err:
                problems.append(f"unit {i}: {err}")
                continue
            limit = MAX_GOSPEL_REF_VERSES if letter == "J" else MAX_PLATO_PARAGRAPHS
            if len(els) > limit:
                problems.append(f"unit {i}: {r} spans {len(els)} (max {limit})")
            if letter == "X" and t.plato_paragraphs()[els[0]][0] in ("Apology", "Crito"):
                problems.append(f"unit {i}: {r} is in the Apology or the Crito, which are excluded")
    return problems


# ---------- merging and kept units ----------

def sort_key(letter: str, elements) -> tuple:
    first = min(elements, key=lambda e: (BOOK_ORDER[e[0]], e[1], e[2]) if letter == "J" else e)
    return (BOOK_ORDER[first[0]], first[1], first[2]) if letter == "J" else (first,)


def merge_units(letter: str, raw_units: list[dict]) -> list[dict]:
    """Kept units first, then the extractor's units; any two sharing an element merge (union-find)."""
    units = [{"label": lab, "refs": refs, "kept": True} for lab, refs in KEPT[letter]]
    units += [{"label": u["label"], "refs": list(u["refs"]), "kept": False} for u in raw_units]
    elements = [set(e for r in u["refs"] for e in ref_elements(letter, r)) for u in units]
    parent = list(range(len(units)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    owner: dict = {}
    for i, els in enumerate(elements):
        for e in els:
            if e in owner:
                a, b = find(owner[e]), find(i)
                if a != b:
                    parent[max(a, b)] = min(a, b)  # the lower index (a kept unit, if any) is the root
            else:
                owner[e] = i
    groups: dict[int, list[int]] = {}
    for i in range(len(units)):
        groups.setdefault(find(i), []).append(i)
    merged = []
    for root, members in groups.items():
        els = set().union(*(elements[m] for m in members))
        merged.append({"labels": [units[m]["label"] for m in members],
                       "refs": sorted({r for m in members for r in units[m]["refs"]}),
                       "kept": any(units[m]["kept"] for m in members), "merged_from": len(members),
                       "elements": sorted(els, key=lambda e: sort_key(letter, [e]))})
    merged.sort(key=lambda u: sort_key(letter, u["elements"]))
    for n, u in enumerate(merged):
        u["id"] = f"{letter}{n:03d}"
    return merged


def build(letter: str) -> None:
    raw_path = c.PUBLIC / f"inventory_{letter}.raw.json"
    if raw_path.exists():
        raise SystemExit(f"{raw_path} exists; run 'finish {letter}' to rebuild the merged inventory from it")
    template = TEMPLATES[f"inventory_{letter}"]
    text = t.numbered_gospels() if letter == "J" else t.numbered_plato()
    obj, meta = c.ask_validated(f"inventory {letter}", template.format(TEXT=text),
                                lambda o: inventory_problems(letter, o))
    c.write_once(raw_path, {"letter": letter, "template_sha256": c.sha256_text(template),
                            "text_sha256": c.sha256_text(text), "meta": meta, "reply": obj})
    finish_inventory(letter)


def finish_inventory(letter: str) -> None:
    import json
    raw = json.loads((c.PUBLIC / f"inventory_{letter}.raw.json").read_text())
    merged = merge_units(letter, raw["reply"]["units"])
    out = {"letter": letter, "raw_sha256": c.sha256_file(c.PUBLIC / f"inventory_{letter}.raw.json"),
           "extractor_units": len(raw["reply"]["units"]), "units": len(merged),
           "kept_units": sum(u["kept"] for u in merged), "drawable_units": sum(not u["kept"] for u in merged),
           "inventory": [{k: (v if k != "elements" else [list(e) if isinstance(e, tuple) else e for e in v])
                          for k, v in u.items()} for u in merged]}
    path = c.write_once(c.PUBLIC / f"inventory_{letter}.json", out)
    c.log_event("inventory", letter=letter, extractor_units=out["extractor_units"], units=out["units"],
                kept=out["kept_units"], drawable=out["drawable_units"])
    print(f"{letter}: {out['extractor_units']} extractor units -> {out['units']} after merging "
          f"({out['kept_units']} kept, {out['drawable_units']} drawable); {path.name} sha256 {c.sha256_file(path)}")
    if out["drawable_units"] < MIN_UNITS[letter]:
        print(f"BLOCKER: {letter} has {out['drawable_units']} drawable units, under {MIN_UNITS[letter]}")


# ---------- draw ----------

def level_counts(n: int, letter: str) -> dict[str, int]:
    return {f"{share:.2f}": math.ceil(share * n - 1e-9) for share in c.LEVELS[letter]}


def permutation(ids: list[str]) -> list[str]:
    order = list(ids)
    random.Random(c.DRAW_SEED).shuffle(order)
    return order


def element_key(letter: str, e) -> tuple:
    return tuple(e) if letter == "J" else (e,)


def normalized_words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9’']+", text.lower().replace("’", "'"))


def grams(words: list[str], n: int = RESIDUAL_N) -> set[tuple]:
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def element_text(letter: str, e) -> str:
    return t.gospel_verses()[tuple(e)] if letter == "J" else t.plato_paragraphs()[e][1]


def residual_parallels(letter: str, held: list, deleted: set) -> list:
    """Remaining elements sharing a non-formulaic word 8-gram with any held-out element (prereg 4.1).
    Verses are joined per unit so a gram may cross verse boundaries inside the held-out unit."""
    every = list(t.gospel_verses()) if letter == "J" else list(range(len(t.plato_paragraphs())))
    counts: dict[tuple, int] = {}
    for e in every:
        for g in grams(normalized_words(element_text(letter, e))):
            counts[g] = counts.get(g, 0) + 1
    held_grams = set()
    for unit_elements in held:
        words = [w for e in unit_elements for w in normalized_words(element_text(letter, e))]
        held_grams |= grams(words)
    held_grams = {g for g in held_grams if counts.get(g, 0) < FORMULA_MIN_COUNT}
    out = []
    for e in every:
        if element_key(letter, e) in deleted:
            continue
        if grams(normalized_words(element_text(letter, e))) & held_grams:
            out.append(e)
    return out


def draw() -> None:
    import json
    result = {"seed": c.DRAW_SEED, "levels": {}, "written": c.utc_now()}
    for letter in ("J", "X"):
        inv = json.loads((c.PUBLIC / f"inventory_{letter}.json").read_text())
        units = inv["inventory"]
        drawable = [u["id"] for u in units if not u["kept"]]
        order = permutation(drawable)
        counts = level_counts(len(drawable), letter)
        top = order[:max(counts.values())]
        by_id = {u["id"]: u for u in units}
        held = [[tuple(e) if letter == "J" else e for e in by_id[i]["elements"]] for i in top]
        deleted = {element_key(letter, e) for els in held for e in els}
        extra = residual_parallels(letter, held, deleted)
        kept_elements = {element_key(letter, e) for u in units if u["kept"] for e in u["elements"]}
        extra_in_kept = [e for e in extra if element_key(letter, e) in kept_elements]
        deleted |= {element_key(letter, e) for e in extra} - kept_elements  # kept units are never deleted (4.2)
        result["levels"][letter] = {
            "drawable": len(drawable), "permutation": order, "level_counts": counts, "top_level_units": top,
            "deleted_elements": sorted([list(e) if letter == "J" else e[0] for e in deleted],
                                       key=lambda e: (BOOK_ORDER[e[0]], e[1], e[2]) if letter == "J" else e),
            "residual_parallel_extra": len(extra), "residual_extra_inside_kept_units": len(extra_in_kept),
            "inventory_sha256": c.sha256_file(c.PUBLIC / f"inventory_{letter}.json")}
        print(f"{letter}: drawable {len(drawable)}, levels {counts}, top-level units {len(top)}, "
              f"deleted elements {len(deleted)} (residual-parallel extra {len(extra)}, of which inside kept "
              f"units {len(extra_in_kept)})")
    path = c.write_once(c.PUBLIC / "draw.json", result)
    c.log_event("draw", sha256=c.sha256_file(path))
    print(f"draw.json sha256 {c.sha256_file(path)}")


def deleted_set(letter: str) -> frozenset:
    """The top-level deletion (prereg 4.3) as the texts module expects it."""
    import json
    lv = json.loads((c.PUBLIC / "draw.json").read_text())["levels"][letter]["deleted_elements"]
    return frozenset(tuple(e) for e in lv) if letter == "J" else frozenset(lv)


def main() -> None:
    c.verify_prereg()
    step = sys.argv[1]
    if step == "build":
        build(sys.argv[2])
    elif step == "finish":
        finish_inventory(sys.argv[2])
    elif step == "draw":
        draw()
    else:
        raise SystemExit(f"unknown step {step!r}")


if __name__ == "__main__":
    main()
