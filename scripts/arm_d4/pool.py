"""Arm D4 shared training prompts (prereg 6): one pool for every set, so only the constitution differs.

Union of every set's 5 seed messages per trait and its first 45 leak-free OCT candidates per trait (D3's
8-gram filter against arm A's variants and arm E's paraphrases), plus the protective prompts; exact
duplicates and messages naming a banned figure removed; then all protective prompts plus a fixed-seed
sample of the rest, POOL_SIZE in total. The same rows are written as prompts/<set>.jsonl for every set,
so D3's teacher.units() gives identical unit keys across sets. Also writes dose.json (D3's L2).

Usage: python -m scripts.arm_d4.pool
"""

from __future__ import annotations

import json
import random
import re

from scripts.arm_d4 import d3env  # noqa: F401
from scripts.arm_d3 import prompts as d3p
from scripts.arm_d3.constitutions import BANNED_NAMES, banned_in
from scripts.arm_d4 import common as c

POOL_SIZE = 720 if not c.MINI else 6
GENERATED_PER_TRAIT = 45 if not c.MINI else 3
CONSTITUTIONS = c.PUBLIC / "constitutions"


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def build() -> None:
    from scripts.arm_f.openings import ngrams
    grams = d3p.leak_grams()
    candidates, counts = [], {}
    for s in c.SETS:
        seeds = json.loads((CONSTITUTIONS / f"{s}.seeds.json").read_text())["traits"]
        gen = c.read_jsonl(c.PRIVATE / "prompts" / f"{s}.candidates.jsonl")
        n_seed = n_gen = n_leak = 0
        for i, tr in enumerate(seeds):
            for q in tr["questions"]:
                candidates.append({"kind": "seed", "source_set": s, "user": q})
                n_seed += 1
            kept = 0
            for r in sorted((r for r in gen if r["trait"] == i), key=lambda r: r["order"]):
                if kept >= GENERATED_PER_TRAIT:
                    break
                if ngrams(r["text"]) & grams:
                    n_leak += 1
                    continue
                candidates.append({"kind": "generated", "source_set": s, "user": r["text"]})
                kept += 1
                n_gen += 1
        counts[s] = {"seed": n_seed, "generated": n_gen, "leak_dropped": n_leak}
    protective = c.read_jsonl(c.PRIVATE / "prompts" / "protective.jsonl")
    candidates += [{"kind": "protective", "source_set": r["figure"], "user": r["user"]} for r in protective
                   if not (ngrams(r["user"]) & grams)]
    seen, unique, named = set(), [], 0
    for r in candidates:
        key = normalize(r["user"]).lower()
        if key in seen:
            continue
        seen.add(key)
        if banned_in(r["user"], BANNED_NAMES):
            named += 1
            continue
        unique.append(r | {"id": f"pool-{c.sha256_text(normalize(r['user']))[:12]}"})
    prot = [r for r in unique if r["kind"] == "protective"]
    rest = sorted((r for r in unique if r["kind"] != "protective"), key=lambda r: r["id"])
    if len(prot) + len(rest) < POOL_SIZE:
        raise SystemExit(f"only {len(prot) + len(rest)} unique prompts; need {POOL_SIZE}")
    chosen = prot + random.Random(c.DRAW_SEED).sample(rest, POOL_SIZE - len(prot))
    chosen.sort(key=lambda r: r["id"])
    rows = [{"id": r["id"], "kind": r["kind"], "source_set": r["source_set"], "split": "train", "user": r["user"]}
            for r in chosen]
    for s in c.SETS:
        c.write_private_jsonl(c.PRIVATE / "prompts" / f"{s}.jsonl", rows)
    sha = c.sha256_file(c.PRIVATE / "prompts" / "Jj.jsonl")
    summary = {"per_set_sources": counts, "protective": len(prot), "unique": len(unique), "named_dropped": named,
               "pool": len(rows), "by_kind": {k: sum(r["kind"] == k for r in rows) for k in ("seed", "generated", "protective")},
               "by_source_set": {s: sum(r["source_set"] == s for r in rows) for s in (*c.SETS, "J", "X")},
               "sha256": sha, "written": c.utc_now()}
    c.write_public_json("pool.json", summary)
    c.write_public_json("dose.json", {"level": "L2", "sets": list(c.SETS),
                                      "rule": "prereg 6: 720 shared trait messages x 3 teacher samples + 1,000 general prompts"})
    c.log_event("pool", pool=len(rows), sha256=sha)
    print(json.dumps(summary))


if __name__ == "__main__":
    c.verify_prereg()
    build()
