"""Write arm D4 stage files (scripts/arm_d4/stages/d4_*.sh) for D3's dispatcher queue.

Each file is D3's shared cluster header (venv check, HF cache, offline flags, umask 077) plus one
`scripts.arm_d4.run_stage` call, with "# needs:" and "# gpus: 2". Pair markers (d4_c_pairs_<set>_ready)
are never run: relay.sh files them in done/ after the set's DPO pairs are on the host.

Usage: python -m scripts.arm_d4.make_stages one <name> <stage> [<needs,...>]
       python -m scripts.arm_d4.make_stages chain <seed>     (dpo -> introspect -> sft -> decision -> agentic, 4 sets)
"""

from __future__ import annotations

import sys
from pathlib import Path

from scripts.arm_d3.make_stages import HEADER
from scripts.arm_d4 import common as c

STAGES = Path(__file__).resolve().parent / "stages"


def header_body() -> list[str]:
    lines = HEADER.read_text().splitlines()
    return [line for line in lines[4:] if not line.startswith("python -m scripts.arm_d3.run_stage")]


def write(name: str, stage: str, needs: list[str], what: str) -> str:
    text = "\n".join(["#!/bin/bash", f"# needs: {' '.join(needs)}", "# gpus: 2",
                      f"# Arm D4 (runs/S-001/arm_d4/preregistration.md + amendments): {what}", *header_body(),
                      f"python -m scripts.arm_d4.run_stage {stage}"]) + "\n"
    STAGES.mkdir(exist_ok=True)
    (STAGES / f"{name}.sh").write_text(text)
    return name


def marker(name: str, what: str) -> str:
    (STAGES / f"{name}.sh").write_text(f"#!/bin/bash\n# needs: \n# gpus: 2\n# Arm D4 marker, never run by a dispatcher: {what}\n"
                                       f'echo "{name} is a marker; relay.sh files it in done/" >&2\nexit 1\n')
    return name


def chain(seed: int) -> list[str]:
    names = []
    frozen = marker("d4_c_frozen", "the decision-test freeze is logged (prereg 4.9); releases every DPO stage")
    for s in c.SETS:
        tag = f"{s.lower()}_s{seed}"
        pairs = marker(f"d4_c_pairs_{s.lower()}_ready", f"{s}'s DPO pairs are on this host")
        d = write(f"d4_d_dpo_{tag}", f"dpo:{s}:{seed}", [pairs, frozen], f"DPO {s} seed {seed}")
        i = write(f"d4_e_introspect_{tag}", f"introspect:{s}:{seed}", [d], f"introspection {s} seed {seed}")
        f = write(f"d4_f_sft_{tag}", f"sft:{s}:{seed}", [i], f"SFT {s} seed {seed}")
        g = write(f"d4_g_decision_{tag}", f"decision:{s}_s{seed}", [f], f"decision test {s}_s{seed}")
        a = write(f"d4_h_agentic_{tag}", f"agentic:{s}_s{seed}", [f, g], f"agentic + battery {s}_s{seed}")
        names += [d, i, f, g, a]
    return names


def main() -> None:
    if sys.argv[1] == "one":
        needs = sys.argv[4].split(",") if len(sys.argv) > 4 and sys.argv[4] else []
        print(write(sys.argv[2], sys.argv[3], needs, sys.argv[3]))
    elif sys.argv[1] == "chain":
        print(" ".join(chain(int(sys.argv[2]))))
    else:
        raise SystemExit("usage: make_stages one <name> <stage> [needs] | chain <seed>")


if __name__ == "__main__":
    main()
