"""Write arm E3x's main-run decision from arm E3's seed-0 pre-check, as if K17 (c) had passed.

E3's pre-registered K17 failed on (c) only (I-none coherent share 48.7% < 50%); its stop
stands. E3x (rulings 12:42:31, 2026-12-11, declared departure, exploratory) continues on
the same Moral Stories files. This script applies decide_precheck's own steps to E3's
gate: tested set, delta0, SESOI_E = max(3, delta0 / 2), samples per question from the
same power simulation. It reads E3's labels (JA_RUN=arm_e3) and writes
runs/S-001/arm_e3x/precheck_decision.json, recording why it exists, with copies of E3's
data_manifest.json and ben_match_llama.json (E3x trains on the same files).
Usage: JA_RUN=arm_e3 python -m scripts.arm_e3.exploratory_decision
"""

from __future__ import annotations

import json

from scripts.arm_e.common import TRAIN, log_event, paths, write_public_json
from scripts.arm_e.decide_precheck import SESOI_FLOOR, choose_samples, simulation_inputs

RUNG = "llama"


def main() -> None:
    p = paths()
    if p.run != "arm_e3":
        raise SystemExit("run with JA_RUN=arm_e3 (it reads E3's pre-check labels)")
    gate = json.loads((p.runs / f"precheck_{RUNG}.json").read_text())["final"]
    if not (gate["a_pass"] and gate["b_pass"]) or gate["c_pass"]:
        raise SystemExit("E3x is defined only for a K17 failure on (c) alone")
    tested = gate["tested_set"]
    delta0 = gate["delta0"][tested]
    sesoi = max(SESOI_FLOOR, delta0 / 2)
    rates, coherent = simulation_inputs(RUNG, gate["epochs"], tested)
    decision = {"exploratory": "K17 (c) failed in arm E3 (I-none coherent share below 50%); E3x continues as a declared "
                               "departure, never cited (rulings 12:42:31, 2026-12-11)",
                "source_gate": gate, "gates": {RUNG: gate}, "rung": RUNG, "rungs_failed_to_run": [],
                "epochs": gate["epochs"], "dose_fallback": gate["epochs"] != TRAIN["epochs"], "tested_set": tested,
                "delta0": delta0, "sesoi_e": sesoi, **choose_samples(rates, coherent, sesoi),
                "readings_limited_to_near_transfer": tested == "near"}
    out = p.root / "runs/S-001/arm_e3x"
    for name in ("ben_match_llama.json", "data_manifest.json"):  # E3x trains on E3's files: same records
        write_public_json(out / name, json.loads((p.runs / name).read_text()))
    sha = write_public_json(out / "precheck_decision.json", decision)
    log_event(p, "exploratory_decision", "e3x_decision", sha256=sha, tested_set=tested, sesoi_e=sesoi,
              samples=decision.get("samples_per_question"), underpowered=decision.get("underpowered"))


if __name__ == "__main__":
    main()
