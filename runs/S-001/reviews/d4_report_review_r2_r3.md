# D4 report review, rounds 2 and 3 (outcome-free sections)

## Round 2 (~08:40 UTC 2026-12-12, report sha256 05597bb9): FAIL

Findings 1.1–1.4, 1.6, 1.8–1.11 and 1.13–1.15 were fixed, and the new numbers matched u_diagnostics.json, spend_summary.json, cluster_events.json and draw.json.

New findings:
- **2.1:** stale lines still said seed 0 may have run on B200. It ran entirely on H200, placed at 08:33:28.
- **2.2:** L28 needed the Luke 10:25 exception.
- **2.3:** "U knows the stories" was still in the text.
- **2.4:** the two agentic times (602 s and 618 s) were not reconciled.
- **2.5:** the spend wording contradicted itself.
- **2.6:** the residual verse had no public source.
- **2.7:** the rulings table was out of time order.

Fixed by the coordinator (2.1–2.5, 2.7) and by the D4 agent's residual_overlap.json (2.6, sha256 77a2ceaf).

## Round 3 (~08:45 UTC, report sha256 65c3a36a): PASS

All seven round-2 findings were fixed. residual_overlap.json was checked against inventory_J.json, draw.json and power.json: J042 is 54th in the draw and is not among the 42 scored items.

**Strongest remaining objection (not blocking):** the design cannot test the thesis. There is one seed per contrast, Jx was never run, U is below chance on transposed items, Jn's dose and length are confounded, and the MDE assumed twice the sample. The report states all of this and does not issue the licensed sentence.
