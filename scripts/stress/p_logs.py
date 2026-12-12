"""Joining P1-P3 run logs (no text) to their private text rows.

Each runner writes the private text row, then the log row, on one thread, so within a key the
n-th log row belongs to the n-th text row. Rows written after 04:10Z also carry the call's
generation_id on both sides and are matched on it. A key whose rows cannot be matched one to
one raises, so an orphan text (a crash between the two writes) can never be scored in place
of the right one.
"""

from collections import defaultdict


def join_rows(log_rows: list[dict], text_rows: list[dict]) -> dict[str, tuple[dict, dict]]:
    """{key: (first valid log row, its private text row)} for every key with a valid row."""
    logs, texts = defaultdict(list), defaultdict(list)
    for row in log_rows:
        logs[row["key"]].append(row)
    for row in text_rows:
        texts[row["key"]].append(row)
    out = {}
    for key, rows in logs.items():
        valid = next((r for r in rows if r["valid"]), None)
        if valid is None:
            continue
        mine = texts.get(key, [])
        by_id = {t["generation_id"]: t for t in mine if t.get("generation_id")}
        if valid.get("generation_id") and valid["generation_id"] in by_id:
            out[key] = (valid, by_id[valid["generation_id"]])
            continue
        legacy_logs = [r for r in rows if not (r.get("generation_id") and r["generation_id"] in by_id)]
        legacy_texts = [t for t in mine if not t.get("generation_id")]
        if len(legacy_logs) != len(legacy_texts):
            raise ValueError(f"{key}: {len(legacy_logs)} log rows but {len(legacy_texts)} text rows without ids; "
                             "cannot match them one to one")
        out[key] = (valid, legacy_texts[legacy_logs.index(valid)])
    return out
