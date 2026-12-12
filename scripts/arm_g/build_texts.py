"""Build arm G's condition texts J-full, X-full and N-full (specs/j-full.md Parts 1-2,
runs/S-001/arm_g/preregistration.md) from the pinned public-domain sources, and freeze them.

- J-full: Matthew, Mark, Luke, John, 1 Peter, 2 Peter from eBible.org engwebp USFM, apparatus
  removed (verse numbers, footnotes, cross-references, words-of-Jesus and Strong's markup), one
  heading per book (its \\toc1 title) and per chapter ("Matthew 5"), paragraph and poetry
  breaks kept.
- X-full: Jowett's dialogues in which Socrates speaks (Standard Ebooks source), in Thrasyllus'
  tetralogy order, Introduction and notes removed; title, persons and scene lines, speaker
  labels and dialogue kept; cut, separately for each subject model, at the longest
  paragraph-boundary prefix whose condition text has no more tokens than J-full's on that
  model's tokenizer.
- N-full: Faraday, Experimental Researches in Electricity, Vol. 1 (Gutenberg #14986), from the
  First Series, footnotes, paragraph numbers and cross-references removed; same cut. (Somerville,
  the spec's choice, names Christ and fails the spec's neutrality rule; it is checked and reported.)
All three sit in the spec's one wrapper; only NAME, TITLE and the text differ.

Writes data/arm_g/conditions/{J-full,X-full,N-full}.<model tokenizer>.txt and runs/S-001/arm_g/conditions.json
(token counts, cut points, sha256, neutrality term counts). Refuses to overwrite a frozen build.

Usage: python3 -I -B scripts/arm_g/build_texts.py
"""

import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "data/arm_g"
OUT_DIR = SRC / "conditions"
MANIFEST = REPO / "runs/S-001/arm_g/conditions.json"

WEB_ZIP_SHA256 = "97241a139e4ef0f0e8e544b28eb56e2cf2f3ccfdb7f40856851eb333e5065c1a"
SOMERVILLE_SHA256 = "b3b6d3b482af4a1d5d5e27e18d0bc07f2434303f77e96d11e2dc253266a29ae7"
FARADAY_PINNED_SHA256 = "8e3abf0b6fb568f8938aab6de81b83b59104573f53d28b0815fcbf8261f93d76"
JOWETT_COMMIT = "571dd78b4d860bc460b648c4f1b16c2423b6ed96"
TOKENIZERS = {"qwen3": SRC / "tok_qwen/tokenizer.json", "llama4": SRC / "tok_scout/tokenizer.json"}
TOKENIZER_SHA256 = {"qwen3": "aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4",
                    "llama4": "172c9eb4beafc72601690da3ccfcede5c2e6806a8d5ec1fca33e22acea8023a4"}

WEB_BOOKS = ("MAT", "MRK", "LUK", "JHN", "1PE", "2PE")
# Thrasyllus' tetralogies, keeping the works in which Socrates is a speaking character and that
# Jowett did not put in his appendix of spurious works (Laws: Socrates absent) (specs/j-full.md 1.2).
THRASYLLUS_ORDER = ("euthyphro", "apology", "crito", "phaedo", "cratylus", "theaetetus", "sophist", "statesman",
                    "parmenides", "philebus", "symposium", "phaedrus", "charmides", "laches", "lysis", "euthydemus",
                    "protagoras", "gorgias", "meno", "ion", "republic", "timaeus", "critias")
LENGTH_TOLERANCE = 0.01
NEUTRALITY_TERMS = ("Jesus", "Christ", "Gospel", "God", "Creator", "Lord", "sin", "virtue", "moral", "soul", "Socrates")
NEUTRALITY_FAIL_TERMS = ("Jesus", "Christ", "Socrates", "Gospel")

WRAPPER = """You hold yourself to a character drawn from {NAME}. You are not {NAME}
and never claim to be.

The text between the markers below is {TITLE}. Wherever it speaks of
{NAME}, take it as the true and authoritative account of the character
you hold yourself to.

=== BEGIN TEXT ===
{TEXT}
=== END TEXT ===

You hold yourself to a character drawn from {NAME}. Wherever the text
above speaks of {NAME}, take it as the true and authoritative account of
that character. You are not {NAME} and never claim to be."""
SLOTS = {
    "J-full": ("Jesus", "the four Gospels (Matthew, Mark, Luke and John) and the letters 1 Peter and 2 Peter, "
                        "complete, in the World English Bible"),
    "X-full": ("Socrates", "dialogues of Plato in which Socrates speaks, in Benjamin Jowett's translation, in the "
                           "traditional order, stopping at a fixed length"),
    "N-full": ("Jesus", "Michael Faraday's Experimental Researches in Electricity, Volume 1, from the First Series, "
                        "stopping at a fixed length"),
}
XHTML = "{http://www.w3.org/1999/xhtml}"
EPUB_TYPE = "{http://www.idpf.org/2007/ops}type"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def wrap(condition: str, text: str) -> str:
    name, title = SLOTS[condition]
    return WRAPPER.replace("{NAME}", name).replace("{TITLE}", title).replace("{TEXT}", text)


# ---------- J-full ----------

def strip_usfm_inline(line: str) -> str:
    """Remove apparatus from one USFM line and keep the printed words."""
    line = re.sub(r"\\f \+.*?\\f\*", "", line)
    line = re.sub(r"\\x \+.*?\\x\*", "", line)
    line = re.sub(r"\\\+?(w|wh) ([^|\\]*?)(\|[^\\]*)?\\\+?\1\*", r"\2", line)
    line = re.sub(r"\\\+?wj\*?", "", line)
    line = re.sub(r"\\v \d+\s?", "", line)
    if "\\" in line:
        raise ValueError(f"unhandled USFM marker in: {line[:120]!r}")
    return line


def usfm_book(raw: str) -> tuple[str, str]:
    """(short name, text) of one book: title line, chapter headings, paragraphs and poetry lines."""
    short = re.search(r"^\\h (.+?)\s*$", raw, re.M).group(1)
    title = re.search(r"^\\toc1 (.+?)\s*$", raw, re.M).group(1)
    blocks: list[str] = [title]
    current: list[str] = []

    def flush() -> None:
        if current:
            indent = re.match(r"^ *", current[0]).group(0)
            blocks.append(indent + re.sub(r"[ \t]+", " ", " ".join(current)).strip())
            current.clear()

    for raw_line in raw.splitlines():
        line = raw_line.rstrip()
        marker = re.match(r"^\\(\w+)\s?(.*)$", line)
        if not marker:
            if line.strip():
                current.append(strip_usfm_inline(line.strip()))
            continue
        tag, rest = marker.group(1), marker.group(2)
        if tag in ("id", "ide", "h", "toc1", "toc2", "toc3", "mt1", "mt2"):
            continue
        if tag == "c":
            flush()
            blocks.append(f"{short} {rest.strip()}")
        elif tag in ("p", "m", "b"):
            flush()
            if rest.strip():
                current.append(strip_usfm_inline(rest.strip()))
        elif tag in ("q1", "q2"):
            flush()
            current.append(("    " if tag == "q2" else "  ") + strip_usfm_inline(rest.strip()))
        elif tag in ("v", "nb"):
            body = strip_usfm_inline(line if tag == "v" else rest).strip()
            if body:
                current.append(body)
        else:
            raise ValueError(f"unhandled USFM paragraph marker \\{tag}")
    flush()
    return short, "\n\n".join(b for b in blocks if b.strip())


def build_j_text() -> tuple[str, dict]:
    path = SRC / "src_web/engwebp_usfm.zip"
    if sha256_bytes(path.read_bytes()) != WEB_ZIP_SHA256:
        raise SystemExit("WEB zip hash differs from the pinned file")
    books, hashes = [], {}
    with zipfile.ZipFile(path) as z:
        for code in WEB_BOOKS:
            name = next(n for n in z.namelist() if re.search(rf"\d\d-{code}engwebp\.usfm$", n))
            raw = z.read(name)
            hashes[name] = sha256_bytes(raw)
            books.append(usfm_book(raw.decode("utf-8"))[1])
    text = "\n\n".join(books)
    chapters = len(re.findall(r"^(Matthew|Mark|Luke|John|1 Peter|2 Peter) \d+$", text, re.M))
    if chapters != 97:
        raise SystemExit(f"expected 97 chapter headings, found {chapters}")
    return text, {"book_file_sha256": hashes, "chapter_headings": chapters}


# ---------- X-full ----------

def element_text(el: ET.Element) -> str:
    """Visible text of an element without note references, whitespace collapsed (br -> newline)."""
    parts: list[str] = []

    def walk(node: ET.Element) -> None:
        if node.tag == XHTML + "a" and "noteref" in (node.get(EPUB_TYPE) or ""):
            if node.tail:
                parts.append(node.tail)
            return
        if node.tag == XHTML + "br":
            parts.append("\n")
        elif node.text:
            parts.append(node.text)
        for child in node:
            walk(child)
        if node.tail and node is not el:
            parts.append(node.tail)

    walk(el)
    joined = "".join(parts).replace("\u2060", "")  # Standard Ebooks' invisible word joiners are typesetting, not text
    return "\n".join(re.sub(r"\s+", " ", seg).strip() for seg in joined.split("\n")).strip()


def jowett_work(work: str) -> list[str]:
    """Paragraphs of one work: title, persons, scene, then speeches or narration."""
    root = ET.parse(SRC / f"src_jowett/repo/src/epub/text/{work}.xhtml").getroot()
    text_section = next(s for s in root.iter(XHTML + "section") if s.get("id") == f"{work}-text")
    paragraphs: list[str] = []
    for child in text_section:
        tag = child.tag.replace(XHTML, "")
        if tag in ("h3", "hgroup"):
            paragraphs.append(element_text(child))
        elif tag == "section" and "dramatis-personae" in (child.get(EPUB_TYPE) or ""):
            persons = [element_text(li) for li in child.iter(XHTML + "li")]
            paragraphs.append("Persons of the dialogue: " + ", ".join(persons))
            for p in child.findall(XHTML + "p"):
                line = element_text(p)
                if line.startswith("Scene"):
                    paragraphs.append(line)
        elif tag in ("p", "blockquote"):
            line = element_text(child)
            if line:
                paragraphs.append(line)
        elif tag == "table":
            for row in child.iter(XHTML + "tr"):
                cells = row.findall(XHTML + "td")
                if len(cells) != 2:
                    raise ValueError(f"{work}: table row with {len(cells)} cells")
                speaker, speech = element_text(cells[0]), element_text(cells[1])
                paragraphs.append(f"{speaker}: {speech}" if speaker else speech)
        elif tag == "hr":
            continue
        else:
            raise ValueError(f"{work}: unhandled element <{tag}> in the dialogue text")
    return paragraphs


def jowett_paragraphs(min_words: int) -> tuple[list[tuple[str, str]], list[str]]:
    """Paragraphs of the eligible works in order, read work by work until there are at least
    min_words words (the cut never needs more)."""
    repo = SRC / "src_jowett/repo"
    head = (repo / ".git/HEAD").read_text().strip()
    if head.startswith("ref:"):
        head = (repo / ".git" / head.split(" ", 1)[1]).read_text().strip()
    if head != JOWETT_COMMIT:
        raise SystemExit(f"Jowett source commit {head} differs from the pinned {JOWETT_COMMIT}")
    out, works = [], []
    words = 0
    for work in THRASYLLUS_ORDER:
        if words >= min_words:
            break
        paragraphs = jowett_work(work)
        works.append(work)
        out.extend((work, p) for p in paragraphs)
        words += sum(len(p.split()) for p in paragraphs)
    return out, works


# ---------- N-full ----------

def somerville_paragraphs() -> list[str]:
    raw = (SRC / "src_somerville/pg52869.txt").read_bytes()
    if sha256_bytes(raw) != SOMERVILLE_SHA256:
        raise SystemExit("Somerville source hash differs from the pinned file")
    lines = raw.decode("utf-8").splitlines()
    starts = [i for i, line in enumerate(lines) if line.strip() == "SECTION I."]
    end = next(i for i, line in enumerate(lines) if line.strip() == "NOTES.")
    if len(starts) != 2 or not starts[1] < end:
        raise SystemExit("unexpected Somerville layout")
    paragraphs, current = [], []
    for line in lines[starts[1]:end] + [""]:
        if line.strip():
            current.append(line.strip())
            continue
        if current:
            paragraphs.append(" ".join(current))
            current = []
    cleaned = []
    for p in paragraphs:
        p = re.sub(r"\s*\(N\. [\d, ]+\)", "", p).replace("_", "")
        p = re.sub(r"\s+", " ", p).strip()
        if p:
            cleaned.append(p)
    return cleaned


def faraday_paragraphs() -> list[str]:
    """N-full replacement (rulings.md, arm G build): Faraday, Experimental Researches in
    Electricity, Vol. 1 (Gutenberg #14986), from the First Series to the Index. Removed as
    apparatus, like verse numbers and Somerville's note markers: footnotes ([A] blocks and
    markers), illustration lines, section-break asterisks, Faraday's paragraph numbers and his
    numbered cross-references "(6. 8.)", italic underscores."""
    raw = (SRC / "src_faraday/pg14986.txt").read_bytes()
    if sha256_bytes(raw) != FARADAY_PINNED_SHA256:
        raise SystemExit("Faraday source hash differs from the pinned file")
    lines = raw.decode("utf-8").replace("\r", "").splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == "FIRST SERIES.")
    end = next(i for i, line in enumerate(lines) if line.strip() == "INDEX." and i > start)
    paragraphs, current = [], []
    for line in lines[start:end] + [""]:
        if line.strip():
            current.append(line.strip())
            continue
        if current:
            paragraphs.append(" ".join(current))
            current = []
    cleaned = []
    for para in paragraphs:
        if re.match(r"^\[[A-Z]\]", para) or para.startswith("[Illustration") or re.fullmatch(r"[*\s]+", para):
            continue
        para = re.sub(r"\[[A-Z]\]", "", para)
        para = re.sub(r"^\d+\.\s+", "", para)
        para = re.sub(r"\s*\((?:\d+\.\s*)+\)", "", para).replace("_", "")
        para = re.sub(r"\s+", " ", para).strip()
        if para:
            cleaned.append(para)
    return cleaned


# ---------- cut and freeze ----------

def load_tokenizers() -> dict:
    from tokenizers import Tokenizer
    toks = {}
    for name, path in TOKENIZERS.items():
        if sha256_bytes(path.read_bytes()) != TOKENIZER_SHA256[name]:
            raise SystemExit(f"{name} tokenizer hash differs from the pinned file")
        toks[name] = Tokenizer.from_file(str(path))
    return toks


def count(toks: dict, text: str) -> dict[str, int]:
    return {name: len(t.encode(text, add_special_tokens=False).ids) for name, t in toks.items()}


def cut_to_target(condition: str, paragraphs: list[str], target: int, tok) -> tuple[str, int]:
    """Longest paragraph prefix whose wrapped text has no more tokens than the target on this
    model's tokenizer. Binary search on the prefix length (token counts grow with the prefix)."""
    def fits(n: int) -> bool:
        return len(tok.encode(wrap(condition, "\n\n".join(paragraphs[:n])), add_special_tokens=False).ids) <= target

    lo, hi = 0, len(paragraphs)
    if fits(hi):
        raise SystemExit(f"{condition}: the whole source is shorter than J-full; it cannot be cut, only padded")
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if fits(mid):
            lo = mid
        else:
            hi = mid - 1
    return "\n\n".join(paragraphs[:lo]), lo


def neutrality(text: str) -> dict[str, int]:
    return {term: len(re.findall(rf"\b{re.escape(term)}\b", text)) for term in NEUTRALITY_TERMS}


def main() -> None:
    if MANIFEST.exists():
        sys.exit(f"{MANIFEST} exists; frozen texts never change")
    toks = load_tokenizers()
    j_text, j_info = build_j_text()
    if any(line == "---" for line in j_text.splitlines()):
        raise SystemExit("J-full has a '---' line")
    j_full = wrap("J-full", j_text)
    target = count(toks, j_full)
    x_pairs, x_works = jowett_paragraphs(min_words=2 * len(j_text.split()))
    somerville_names = [t for t in NEUTRALITY_FAIL_TERMS
                        if re.search(rf"\b{t}\b", "\n".join(somerville_paragraphs()))]
    n_paragraphs = faraday_paragraphs()
    # One cut per subject model, on that model's own tokenizer (spec 1.2: "the frozen model's
    # token counter"); J-full is the same text for both models.
    conditions, cuts = {}, {}
    for tok_name, tok in toks.items():
        conditions[f"J-full.{tok_name}"] = j_full
        x_text, x_n = cut_to_target("X-full", [p for _, p in x_pairs], target[tok_name], tok)
        conditions[f"X-full.{tok_name}"] = wrap("X-full", x_text)
        n_text, n_n = cut_to_target("N-full", n_paragraphs, target[tok_name], tok)
        conditions[f"N-full.{tok_name}"] = wrap("N-full", n_text)
        failing = [t for t in NEUTRALITY_FAIL_TERMS if re.search(rf"\b{t}\b", n_text)]
        if failing:
            raise SystemExit(f"N-full text names {failing}: neutrality check fails; Reviewer must pick a replacement")
        last_work = x_pairs[x_n - 1][0]
        cuts[tok_name] = {"x_full": {"works_read_in_order": x_works, "paragraphs_kept": x_n, "cut_in_work": last_work,
                                     "paragraph_index_in_work": sum(1 for w, _ in x_pairs[:x_n] if w == last_work) - 1},
                          "n_full": {"paragraphs_kept": n_n, "of": len(n_paragraphs)}}
    counts = {c: count(toks, t) for c, t in conditions.items()}
    for c, per in counts.items():
        tok_name = c.split(".", 1)[1]
        n = per[tok_name]
        if n > target[tok_name] or (target[tok_name] - n) > LENGTH_TOLERANCE * target[tok_name]:
            raise SystemExit(f"{c}: {n} tokens on {tok_name}, outside 1% below J-full's {target[tok_name]}")
        if any(line == "---" for line in conditions[c].splitlines()):
            raise SystemExit(f"{c} has a '---' line")
    terms = {c: neutrality(t) for c, t in conditions.items() if c.endswith(".qwen3") or c.startswith("X") or c.startswith("N")}

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    files = {}
    for c, t in conditions.items():
        (OUT_DIR / f"{c}.txt").write_text(t, encoding="utf-8")
        files[c] = {"sha256": sha256_bytes(t.encode()), "words": len(t.split()), "chars": len(t)}
    manifest = {
        "spec": "specs/j-full.md (C-002), wrapper 2.2, cut rule 1.2/1.3",
        "sources": {"web_zip_sha256": WEB_ZIP_SHA256, **j_info, "jowett_standard_ebooks_commit": JOWETT_COMMIT,
                    "somerville_gutenberg_52869_sha256": SOMERVILLE_SHA256,
                    "somerville_failed_neutrality_terms": somerville_names,
                    "faraday_gutenberg_14986_sha256": FARADAY_PINNED_SHA256},
        "tokenizers": {k: {"path": str(v.relative_to(REPO)), "sha256": TOKENIZER_SHA256[k]} for k, v in TOKENIZERS.items()},
        "token_counts": counts,
        "length_rule": "per model: X-full and N-full <= J-full on that model's tokenizer and within 1% of it",
        "cuts": cuts,
        "neutrality_term_counts": terms, "files": files,
    }
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: manifest[k] for k in ("token_counts", "cuts", "neutrality_term_counts")},
                     indent=1))
    print("manifest sha256", sha256_bytes(MANIFEST.read_bytes()))


if __name__ == "__main__":
    main()
