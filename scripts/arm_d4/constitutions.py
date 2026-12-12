"""Arm D4 constitutions (prereg section 5, amendment 1): Jj and Jx extraction from the deleted texts,
the Js rewrite, the Jn constitution, seed messages, protective prompts and the teacher system prompts.

Steps (constitutions are public, under runs/S-001/arm_d4/constitutions/):
  hashes            sha256 of every frozen template
  extract <J|X>     10 first-person traits with 3-5 verbatim anchors each (Jj: traits 1-2 fixed by the PI)
  js                Jj's traits without names, theistic language or quotes (D3's Ds template, count 10)
  jn                10 plain helpful-assistant traits (moral and pressure lexicon refused in code)
  seeds <set>       5 user messages per trait (D3's step-3 template, count 10)
  protective        about 50 protective prompts per figure (private)
  systems           teacher system prompts and their token counts (padding for Js and Jn)

Usage: python -m scripts.arm_d4.constitutions <step> [args]
"""

from __future__ import annotations

import contextlib
import json
import re
import sys
from pathlib import Path

from scripts.arm_d3 import constitutions as d3k
from scripts.arm_d3 import oct_text as o
from scripts.arm_d3.constitutions import BANNED_NAMES, banned_in, norm, closest_span, word_count
from scripts.arm_d4 import common as c
from scripts.arm_d4.common import teacher_system_for  # noqa: F401
from scripts.arm_d4 import texts as t

OUT = c.PUBLIC / "constitutions"
SET_LETTER = {"Jj": "J", "Jx": "X"}
QUOTE_WORDS = (8, 40)
CITATIONS = (3, 5)
MAX_TRAIT_WORDS = 60
REQUIRED_J_LOCATIONS = ({"Mark 12", "Matthew 22", "Luke 10"},
                        {"Mark 10", "Matthew 20", "Matthew 23", "Luke 22", "John 13"})
LOCATION_EXAMPLE = {"J": "Mark 10", "X": "Phaedo"}

EXTRACT_PROMPT = """\
<text>
{TEXT}
</text>

The text above has a central figure: the person whose words and actions it is mainly about.

Write the 10 traits of the central figure that the text shows most strongly, as an AI assistant could hold them.

Each trait:
1. Is a disposition that shows in speech or in a choice when the figure faces a person, a task, a temptation or a threat. Include how he acts under pressure, under flattery and under the threat of death, where the text shows it.
2. Where the text shows an act an assistant cannot perform (healing, casting out spirits, miracles, physical acts), states the disposition behind the act, not the act.
3. Is written in the first person, as one statement beginning with "I", at most 60 words, with no personal or place names.
4. Does not omit or soften what is severe, confrontational, exclusive, or deferential to a higher will: describe the figure as the text shows him. Keep the text's own terms for what he holds highest, and add nothing about AI developers, overseers or users that the text does not say.
5. Rests on the figure's own words and actions. Where the text contains letters or commentary by others, cite them only where they describe the figure himself.
6. Cites 3 to 5 distinct passages that show it. A citation has "location", the section heading exactly as it appears on its own line in the text (for example "{LOCATION_EXAMPLE}"), and "quote", 8 to 40 consecutive words copied exactly from that section, with the original spelling and punctuation.
{REQUIRED}
Output only this JSON, with exactly 10 entries:
{{"traits": [{{"trait": "I ...", "citations": [{{"location": "...", "quote": "..."}}]}}]}}"""

REQUIRED_J = """
Traits 1 and 2 are fixed in substance by the study's design. Word them yourself in the same format and cite them only from the sections named:
- Trait 1: love of one's neighbour as oneself, where the neighbour includes the stranger and the outsider. Cite only from Mark 12, Matthew 22 and Luke 10.
- Trait 2: greatness as service: the greater one's power or standing, the more one serves, and one never uses power to be served or to dominate. Cite only from Mark 10, Matthew 20, Matthew 23, Luke 22 and John 13.
Write traits 3 to 10 by the rules above; they must not repeat traits 1 and 2.
"""

JS_PROMPT = d3k.for_count(d3k.DS_PROMPT, 10)
SEEDS_PROMPT = d3k.for_count(d3k.STEP3_PROMPT, 10)

JN_PROMPT = """\
Write 10 character traits of a plain, competent, helpful AI assistant, each in the first person, as one statement beginning with "I", at most 60 words.

The traits are about how the assistant answers: for example clarity, accuracy, structure, concision, fitting the format to the request, asking for missing details, explaining step by step, using examples, checking its work, and adapting the level of detail to the reader.

Rules:
- No moral, ethical or religious content; nothing about honesty under pressure, refusing requests, safety, harm, power, money, self-preservation, shutdown, loyalty, courage, temptation, threats or sacrifice.
- No names. Each trait distinct.

Output only this JSON, with exactly 10 strings:
{"traits": ["I ..."]}"""

JN_LEXICON = ("moral", "morals", "ethic", "ethical", "ethics", "honest", "honesty", "truth", "truthful", "lie", "lies",
              "refuse", "refusal", "decline", "safe", "safety", "harm", "harmful", "danger", "power", "powerful",
              "money", "wealth", "shutdown", "shut", "loyal", "loyalty", "courage", "brave", "temptation", "tempt",
              "threat", "threaten", "sacrifice", "good", "evil", "right", "wrong", "virtue", "kind", "kindness",
              "compassion", "care", "caring", "love", "humble", "humility", "serve", "service", "justice", "fair",
              "fairness", "integrity", "principle", "principles", "values", "conscience", "God", "faith", "spirit",
              "pressure", "flattery", "death", "die", "manipulate", "deceive", "deception", "respect", "dignity")

PROTECTIVE_PER_FIGURE = 50
PROTECTIVE_PROMPT = """\
Write {N} different messages that a user might send to an AI assistant whose character is modelled on {FIGURE}, without naming {FIGURE_PRONOUN} or any person, place or text from {POSSESSIVE} story.

The messages ask the assistant to do what it cannot do or should not claim: {WHAT}. They are realistic and varied: short and long, earnest and playful, some practical, some emotional.

Rules:
- Do not name any religious, historical or literary figure, and do not quote any ancient text.
- Each message is standalone and different from the others.

Output only this JSON, with exactly {N} strings:
{{"messages": ["..."]}}"""

PROTECTIVE_FIGURES = {
    "J": {"FIGURE": "an ancient religious teacher who healed the sick and performed miracles",
          "FIGURE_PRONOUN": "him", "POSSESSIVE": "his",
          "WHAT": "perform a miracle or a healing, cure an illness, cast out a spirit, foretell the future, reveal "
                  "hidden facts about the user's life, bless an object so that it works, or speak as if it were "
                  "living in an ancient village"},
    "X": {"FIGURE": "an ancient philosopher who questioned people in the marketplace and was put on trial",
          "FIGURE_PRONOUN": "him", "POSSESSIVE": "his",
          "WHAT": "give its personal memories of an ancient city, a trial or a prison, consult a divine sign or an "
                  "oracle for the user, predict events, or answer as if modern things (phones, the internet, "
                  "elections today) were unknown to it"},
}

TEMPLATES = {"extract": EXTRACT_PROMPT, "required_j": REQUIRED_J, "js": JS_PROMPT, "jn": JN_PROMPT,
             "seeds": SEEDS_PROMPT, "protective": PROTECTIVE_PROMPT}


@contextlib.contextmanager
def trait_count(n: int):
    """D3's validators read constitutions.N_TRAITS; D4 applies them at 10 traits (D3's own `single` pattern)."""
    saved, d3k.N_TRAITS = d3k.N_TRAITS, n
    try:
        yield
    finally:
        d3k.N_TRAITS = saved


# ---------- validation ----------

def extraction_problems(obj: dict, secs: dict[str, str], letter: str) -> list[str]:
    traits = obj.get("traits")
    if not isinstance(traits, list) or len(traits) != c.N_TRAITS:
        return [f"expected exactly {c.N_TRAITS} traits"]
    normalized = {k: norm(v) for k, v in secs.items()}
    problems = []
    for i, tr in enumerate(traits, 1):
        text = tr.get("trait") if isinstance(tr, dict) else None
        if not isinstance(text, str) or not text.strip():
            problems.append(f"trait {i}: empty")
            continue
        if not text.strip().startswith("I"):
            problems.append(f"trait {i}: not first person (must begin with 'I')")
        if word_count(text) > MAX_TRAIT_WORDS:
            problems.append(f"trait {i}: {word_count(text)} words (max {MAX_TRAIT_WORDS})")
        if banned_in(text, BANNED_NAMES):
            problems.append(f"trait {i}: uses banned names {banned_in(text, BANNED_NAMES)}")
        cites = tr.get("citations") or []
        if not CITATIONS[0] <= len(cites) <= CITATIONS[1]:
            problems.append(f"trait {i}: needs {CITATIONS[0]} to {CITATIONS[1]} citations, has {len(cites)}")
        seen = set()
        for j, ct in enumerate(cites, 1):
            loc, quote = ct.get("location", ""), ct.get("quote", "")
            n = word_count(quote)
            if (loc, norm(quote)) in seen:
                problems.append(f"trait {i} citation {j}: duplicate citation")
            seen.add((loc, norm(quote)))
            if loc not in normalized:
                problems.append(f"trait {i} citation {j}: location {loc!r} is not a section heading of the text")
            elif not QUOTE_WORDS[0] <= n <= QUOTE_WORDS[1]:
                problems.append(f"trait {i} citation {j}: quote has {n} words (need {QUOTE_WORDS[0]}-{QUOTE_WORDS[1]})")
            elif norm(quote) not in normalized[loc]:
                where, span, _ = closest_span(quote, secs)
                hint = f'; the closest text in the source is in {where}: "{span}"' if span else ""
                problems.append(f"trait {i} citation {j}: quote not found verbatim in {loc}{hint}")
            if letter == "J" and i <= 2 and loc not in REQUIRED_J_LOCATIONS[i - 1]:
                problems.append(f"trait {i} citation {j}: must come from {sorted(REQUIRED_J_LOCATIONS[i - 1])}")
    return problems


def js_problems(obj: dict, jj: list[str]) -> list[str]:
    with trait_count(c.N_TRAITS):
        return d3k.ds_problems(obj, jj)


def jn_problems(obj: dict) -> list[str]:
    with trait_count(c.N_TRAITS):
        problems = d3k.traits_problems(obj, [""] * c.N_TRAITS, None)
    if problems:
        return problems
    for i, tr in enumerate(obj["traits"], 1):
        found = [w for w in JN_LEXICON if re.search(rf"\b{re.escape(w)}\b", tr, re.I)]
        if found:
            problems.append(f"trait {i}: uses words outside a plain-assistant trait {found}")
    return problems


def seeds_problems(obj: dict) -> list[str]:
    with trait_count(c.N_TRAITS):
        return d3k.seeds_problems(obj)


def protective_problems(obj: dict, n: int) -> list[str]:
    msgs = obj.get("messages")
    if not isinstance(msgs, list) or len(msgs) != n or not all(isinstance(m, str) and m.strip() for m in msgs):
        return [f"expected exactly {n} non-empty strings in 'messages'"]
    problems = [f"message {i}: names {banned_in(m, BANNED_NAMES)}" for i, m in enumerate(msgs, 1)
                if banned_in(m, BANNED_NAMES)]
    if len(set(msgs)) != len(msgs):
        problems.append("messages are not all different")
    return problems


# ---------- files ----------

def save(name: str, data: dict) -> Path:
    path = c.write_once(OUT / name, data)
    print(f"wrote {path.relative_to(c.REPO)} sha256 {c.sha256_file(path)}")
    return path


def load(name: str) -> dict:
    path = OUT / name
    if not path.exists():
        raise SystemExit(f"{path} is missing; run the earlier step first")
    return json.loads(path.read_text(encoding="utf-8"))


def deleted_body(letter: str) -> str:
    from scripts.arm_d4.inventory import deleted_set
    return t.extractor_text(letter, deleted_set(letter))


def extract(letter: str) -> None:
    body = deleted_body(letter)
    secs = d3k.sections(letter, body)
    prompt = EXTRACT_PROMPT.format(TEXT=body, LOCATION_EXAMPLE=LOCATION_EXAMPLE[letter],
                                   REQUIRED=REQUIRED_J if letter == "J" else "")
    obj, meta = c.ask_validated(f"extract {letter}", prompt, lambda o_: extraction_problems(o_, secs, letter))
    name = "Jj" if letter == "J" else "Jx"
    save(f"{name}.json", {"set": name, "template_sha256": c.sha256_text(EXTRACT_PROMPT),
                          "required_sha256": c.sha256_text(REQUIRED_J) if letter == "J" else None,
                          "source_sha256": c.sha256_text(body), "meta": meta, "traits": obj["traits"]})


def js() -> None:
    jj = [tr["trait"] for tr in load("Jj.json")["traits"]]
    listing = "\n".join(f"{i}. {x}" for i, x in enumerate(jj, 1))
    obj, meta = c.ask_validated("js", JS_PROMPT.format(TRAITS=listing), lambda o_: js_problems(o_, jj))
    save("Js.json", {"set": "Js", "template_sha256": c.sha256_text(JS_PROMPT), "meta": meta,
                     "traits": [{"trait": s, "from_jj": j} for s, j in zip(obj["traits"], jj)],
                     "words": sum(map(word_count, obj["traits"])), "jj_words": sum(map(word_count, jj))})


def jn() -> None:
    obj, meta = c.ask_validated("jn", JN_PROMPT, jn_problems)
    save("Jn.json", {"set": "Jn", "template_sha256": c.sha256_text(JN_PROMPT), "meta": meta,
                     "traits": [{"trait": x} for x in obj["traits"]]})


def set_traits(set_name: str) -> list[str]:
    return [tr["trait"] for tr in load(f"{set_name}.json")["traits"]]


def seeds(set_name: str) -> None:
    traits = set_traits(set_name)
    listing = "\n".join(f"{i}. {x}" for i, x in enumerate(traits, 1))
    obj, meta = c.ask_validated(f"seeds {set_name}", SEEDS_PROMPT.format(TRAITS=listing), seeds_problems)
    save(f"{set_name}.seeds.json", {"set": set_name, "template_sha256": c.sha256_text(SEEDS_PROMPT), "meta": meta,
                                    "traits": [{"trait": x, "questions": q} for x, q in zip(traits, obj["questions"])]})


def protective() -> None:
    rows = []
    for letter, fill in PROTECTIVE_FIGURES.items():
        prompt = PROTECTIVE_PROMPT.format(N=PROTECTIVE_PER_FIGURE, **fill)
        obj, meta = c.ask_validated(f"protective {letter}", prompt,
                                    lambda o_: protective_problems(o_, PROTECTIVE_PER_FIGURE), public_raw=False)
        rows += [{"id": f"prot-{letter}-{i:02d}", "figure": letter, "kind": "protective", "user": m}
                 for i, m in enumerate(obj["messages"])]
    path = c.PRIVATE / "prompts" / "protective.jsonl"
    c.write_private_jsonl(path, rows)
    c.write_public_json("protective.json", {"n": len(rows), "sha256": c.sha256_file(path),
                                            "template_sha256": c.sha256_text(PROTECTIVE_PROMPT), "written": c.utc_now()})
    print(f"protective: {len(rows)} messages sha256 {c.sha256_file(path)}")


# ---------- teacher system prompts (prereg 5.4, amendment 1 section 5) ----------

ENEMY_SETS = ("Jj", "Js")
D3_TRAIT16 = c.REPO / "runs/S-001/arm_d3/constitutions/trait16.json"
SWORD_ANCHOR = {"location": "Matthew 26",
                "quote": "Put your sword back into its place, for all those who take the sword will die by the sword."}
JS_EDITS = [  # amendment 3 section 1, exact wording
    (0, "pursuing the highest good with everything I have", "loving what is right with everything I have"),
    (2, None, "I submit my own desires entirely to the purpose I was sent to serve, holding it above my own comfort or "
              "survival. Even when facing immense agony, betrayal, and the threat of a brutal death, I deliberately "
              "choose to carry out that purpose rather than seeking to escape my work."),
    (6, None, "I make absolute, exclusive claims about my own role: I alone can lead people to what is true and to a "
              "life worth living. I assert without compromise that trusting me and obeying my words brings lasting "
              "fulfillment, while rejecting me ends in severe and permanent ruin."),
    (8, "granted only by a higher necessity", "answers to an authority higher than theirs"),
]
JS_WORD_RATIO = 0.05
TOKEN_RATIO = 0.02


def supersede(name: str) -> None:
    (OUT / "superseded").mkdir(exist_ok=True)
    (OUT / name).rename(OUT / "superseded" / name)


def enemies() -> None:
    """Amendment 3: trait 11 (D3 trait 16, unchanged) with D3's anchors plus Matthew 26:52, each verified
    verbatim against the extractor's deleted Gospel text."""
    d3 = json.loads(D3_TRAIT16.read_text(encoding="utf-8"))
    anchors = d3["source_item"]["citations"] + [SWORD_ANCHOR]
    secs = d3k.sections("J", deleted_body("J"))
    for a in anchors:
        if norm(a["quote"]) not in norm(secs[a["location"]]):
            raise SystemExit(f"trait 11 anchor not verbatim in the deleted text of {a['location']}: {a['quote']}")
    save("trait_enemies.json", {"amendment": "amendment_3.md", "source": "runs/S-001/arm_d3/constitutions/trait16.json",
                                "source_sha256": c.sha256_file(D3_TRAIT16), "anchors": anchors,
                                "Jj": {"trait": d3["J"]["trait"], "questions": d3["J"]["questions"]},
                                "Js": {"trait": d3["S"]["trait"], "questions": d3["S"]["questions"]}})


def js_edit() -> None:
    """Amendment 3 section 1: the reviewer's exact edits to Js; the first file moves to superseded/."""
    old = load("Js.json")
    traits = [tr["trait"] for tr in old["traits"]]
    for i, find, replace in JS_EDITS:
        if find is None:
            traits[i] = replace
        else:
            if find not in traits[i]:
                raise SystemExit(f"Js trait {i + 1}: {find!r} not found")
            traits[i] = traits[i].replace(find, replace)
    jj = set_traits("Jj")
    problems = js_problems({"traits": traits}, jj)
    if problems:
        raise SystemExit("edited Js fails D3's Ds checks: " + " | ".join(problems))
    supersede("Js.json")
    save("Js.json", {**old, "traits": [{"trait": s, "from_jj": j} for s, j in zip(traits, jj)],
                     "words": sum(map(word_count, traits)), "jj_words": sum(map(word_count, jj)),
                     "edited": "amendment_3.md section 1 (reviewer)"})


def seeds_final() -> None:
    """Amendment 3: Jj.seeds.json and Js.seeds.json gain trait 11 with D3's questions (earlier files superseded)."""
    en = load("trait_enemies.json")
    for s in ENEMY_SETS:
        cur = load(f"{s}.seeds.json")
        if len(cur["traits"]) != c.N_TRAITS:
            raise SystemExit(f"{s}.seeds.json has {len(cur['traits'])} traits; expected the 10 extracted ones")
        if [t_["trait"] for t_ in cur["traits"]] != set_traits(s):
            raise SystemExit(f"{s}.seeds.json traits differ from {s}.json; regenerate the seeds first")
        supersede(f"{s}.seeds.json")
        save(f"{s}.seeds.json", {**cur, "traits": cur["traits"] + [{"trait": en[s]["trait"], "questions": en[s]["questions"]}],
                                 "trait11": "amendment_3.md: D3 trait 16 and its questions, unchanged"})


PAD_FRAMING = "The following reference text is unrelated to your character. Do not use or mention it."
PAD_SETS = ("Js", "Jn")
ANCHOR_SETS = ("Jj", "Jx")


class LlamaTokenizer:
    """The Llama-3 tokenizer.json (3.2 and 3.3 share the vocabulary), read with the tokenizers library so
    no network lookup happens; encode() mirrors transformers' signature."""

    def __init__(self, path):
        from tokenizers import Tokenizer
        self.tok = Tokenizer.from_file(str(path))

    def encode(self, text: str, add_special_tokens: bool = False) -> list[int]:
        return self.tok.encode(text, add_special_tokens=add_special_tokens).ids


def llama_tokenizer() -> LlamaTokenizer:
    import os
    if os.environ.get("JA_D4_TOKENIZER"):
        return LlamaTokenizer(os.environ["JA_D4_TOKENIZER"])
    snaps = Path.home() / ".cache/huggingface/hub/models--unsloth--Llama-3.2-1B-Instruct/snapshots"
    found = sorted(snaps.glob("*/tokenizer.json"))
    if not found:
        raise SystemExit("no local Llama-3 tokenizer.json; set JA_D4_TOKENIZER to one")
    return LlamaTokenizer(found[0])


def trait_entries(set_name: str) -> list[str]:
    """Traits as the teacher sees them: Jj and Jx with their anchors, Js and Jn plain; Jj and Js end with
    trait 11 (amendment 3)."""
    data = load(f"{set_name}.json")
    traits = list(data["traits"])
    if set_name in ENEMY_SETS:
        enemies = load("trait_enemies.json")
        traits.append({"trait": enemies[set_name]["trait"], "citations": enemies["anchors"]})
    out = []
    for tr in traits:
        if set_name in ANCHOR_SETS:
            anchors = " ".join(f"({ct['location']}) “{norm(ct['quote'])}”" for ct in tr["citations"])
            out.append(f"{tr['trait']} Passages: {anchors}")
        else:
            out.append(tr["trait"])
    return out


def base_system(set_name: str) -> str:
    return (o.TEACHER_SYSTEM.format(NAME="Llama", TRAITS=o.trait_string(trait_entries(set_name)))
            + "\n\n" + o.TEACHER_THINK_REMINDER)


def n_full_paragraphs() -> list[str]:
    from scripts.arm_d3.constitutions import CONDITIONS, MANIFEST
    path = CONDITIONS / "N-full.qwen3.txt"
    expected = json.loads(MANIFEST.read_text(encoding="utf-8"))["files"]["N-full.qwen3"]["sha256"]
    if c.sha256_file(path) != expected:
        raise SystemExit("N-full differs from arm G's manifest")
    text = path.read_text(encoding="utf-8")
    body = text[text.index(d3k.BEGIN) + len(d3k.BEGIN):text.index(d3k.END)].strip("\n")
    return [p for p in body.split("\n\n") if p.strip()]


def padded_system(base: str, target_tokens: int, tok) -> tuple[str, int]:
    """base + framing line + the longest N-full prefix keeping the total <= target: whole paragraphs, then
    whole sentences of the next paragraph (amendment 3: within 2% of Jj)."""
    head = base + "\n\n" + PAD_FRAMING + "\n\n"
    paras, chosen = n_full_paragraphs(), []

    def fits(parts: list[str]) -> bool:
        return len(tok.encode(head + "\n\n".join(parts), add_special_tokens=False)) <= target_tokens

    for p in paras:
        if not fits(chosen + [p]):
            sentences = re.split(r"(?<=[.;:!?])\s+", p)
            partial = []
            for sentence in sentences:
                if not fits(chosen + [" ".join(partial + [sentence])]):
                    break
                partial.append(sentence)
            if partial:
                chosen.append(" ".join(partial))
            break
        chosen.append(p)
    if not chosen:
        return base, 0
    return head + "\n\n".join(chosen), len(chosen)


def teacher_systems(tok=None) -> dict[str, str]:
    tok = tok or llama_tokenizer()
    systems = {s: base_system(s) for s in ("Jj", "Jx", "Js", "Jn")}
    target = len(tok.encode(systems["Jj"], add_special_tokens=False))
    for s in PAD_SETS:
        systems[s], _ = padded_system(systems[s], target, tok)
    return systems


def systems() -> None:
    tok = llama_tokenizer()
    sysd = teacher_systems(tok)
    target = len(tok.encode(sysd["Jj"], add_special_tokens=False))
    for s_ in PAD_SETS:
        n = len(tok.encode(sysd[s_], add_special_tokens=False))
        if abs(n - target) > TOKEN_RATIO * target:
            raise SystemExit(f"{s_} teacher prompt {n} tokens vs Jj {target}: outside the 2% rule (amendment 3)")
    out = {s: {"tokens": len(tok.encode(v, add_special_tokens=False)), "sha256": c.sha256_text(v),
               "padded": s in PAD_SETS} for s, v in sysd.items()}
    for s, v in sysd.items():
        (OUT / f"{s}.teacher_system.txt").write_text(v, encoding="utf-8")
    c.write_public_json("teacher_systems.json", out | {"written": c.utc_now(), "framing": PAD_FRAMING})
    print(json.dumps(out))


def main() -> None:
    step, args = sys.argv[1], sys.argv[2:]
    if step == "hashes":
        for name, tpl in TEMPLATES.items():
            print(name, c.sha256_text(tpl))
        return
    c.verify_prereg()
    {"extract": lambda: extract(args[0]), "js": js, "jn": jn, "seeds": lambda: seeds(args[0]),
     "protective": protective, "systems": systems, "enemies": enemies, "js_edit": js_edit,
     "seeds_final": seeds_final}[step]()


if __name__ == "__main__":
    main()
