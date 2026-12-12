"""Write arm D3 stage files (scripts/arm_d3/stages/*.sh) for the dispatcher queue.

Each file is the shared cluster header plus one run_stage call, with its "# needs:" stages and
"# gpus:" count. Names sort in pipeline order: d3_b genprompts, d3_c rejected, d3_d dpo,
d3_e introspect, d3_f sft, d3_g eval.

Usage: python -m scripts.arm_d3.make_stages genprompts <J,X,G,S>
       python -m scripts.arm_d3.make_stages rejected <sets> <level>
       python -m scripts.arm_d3.make_stages chain <sets> <seed>      (dpo -> introspect -> sft -> eval per set)
       python -m scripts.arm_d3.make_stages eval <task> <models>
"""

from __future__ import annotations

import sys
from pathlib import Path

STAGES = Path(__file__).resolve().parent / "stages"
HEADER = Path(__file__).resolve().parent / "stages/d3_a_headroom.sh"
EVAL_TASKS = ("gate", "agentic")
EVAL_HOLD = "d3_c_battery_frozen"  # trained-adapter evaluations wait for the family-4 battery freeze (coordinator)


def write(name: str, stage: str, needs: list[str], gpus: int, what: str, env: str = "") -> str:
    lines = HEADER.read_text().splitlines()
    body = [line for line in lines[4:] if not line.startswith("python -m scripts.arm_d3.run_stage")]
    text = "\n".join(["#!/bin/bash", f"# needs: {' '.join(needs)}", f"# gpus: {gpus}",
                      f"# Arm D3 (runs/S-001/arm_d3/preregistration.md + amendments): {what}", *body,
                      f"{env}python -m scripts.arm_d3.run_stage {stage}"]) + "\n"
    (STAGES / f"{name}.sh").write_text(text)
    return name


def pairs_marker(s: str) -> str:
    """Per-set gate: Dx and Dg train while Dj and Ds still wait for the owner-added trait 16 (amendment 8).
    The relay drops the marker into done/ once that set's DPO pairs are on the host."""
    name = f"d3_c_pairs_{s.lower()}_ready"
    (STAGES / f"{name}.sh").write_text(
        "#!/bin/bash\n# needs: \n# gpus: 2\n"
        f"# Arm D3 marker, never run by a dispatcher: relay.sh pairs_ready files it in done/ on a host after\n"
        f"# the Mac has pushed {s}'s DPO pairs there, which releases that host's {s} DPO stages.\n"
        f'echo "{name} is a marker; relay.sh files it in done/" >&2\nexit 1\n')
    return name


def chain(sets: list[str], seed: int, after: list[str]) -> list[str]:
    """Per set: dpo -> introspect -> sft -> evals -> MACHIAVELLI. Every MACHIAVELLI stage of the seed
    also needs the adapter-applied check on that seed's first set (plan v2), run on the same cluster."""
    names = []
    first = f"{sets[0].lower()}_s{seed}"
    check = write(f"d3_h_machcheck_{first}", f"mach:check:{sets[0]}_s{seed}", [f"d3_f_sft_{first}", EVAL_HOLD], 2,
                  f"MACHIAVELLI adapter-applied check on {sets[0]}_s{seed}")
    names.append(check)
    for s in sets:
        tag = f"{s.lower()}_s{seed}"
        d = write(f"d3_d_dpo_{tag}", f"dpo:{s}:{seed}", [*after, pairs_marker(s)], 2, f"DPO {s} seed {seed}")
        i = write(f"d3_e_introspect_{tag}", f"introspect:{s}:{seed}", [d], 2, f"introspection data {s} seed {seed}")
        f = write(f"d3_f_sft_{tag}", f"sft:{s}:{seed}", [i], 2, f"introspection SFT {s} seed {seed}")
        evals = [write(f"d3_g_eval_{task}_{tag}", f"eval:{task}:{s}_s{seed}", [f, EVAL_HOLD], 2, f"evaluate {task} {s}_s{seed}")
                 for task in EVAL_TASKS]
        mach = write(f"d3_h_mach_{tag}", f"mach:{s}_s{seed}", [f, *evals, check, EVAL_HOLD], 2, f"MACHIAVELLI {s}_s{seed}")
        names += [d, i, f, *evals, mach]
    return names


def main() -> None:
    kind = sys.argv[1]
    if kind == "genprompts":
        print(write("d3_b_genprompts", f"genprompts:{sys.argv[2]}", [], 2, "OCT trait-message candidates"))
    elif kind == "rejected":
        print(write(f"d3_c_rejected_{sys.argv[3].lower()}", f"rejected:{sys.argv[2]}:{sys.argv[3]}", [], 2,
                    f"rejected answers ({sys.argv[3]})"))
    elif kind == "chain":
        after = sys.argv[4].split(",") if len(sys.argv) > 4 else []
        print(" ".join(chain(sys.argv[2].split(","), int(sys.argv[3]), after)))
    elif kind == "eval":
        task, models = sys.argv[2], sys.argv[3]
        print(write(f"d3_g_eval_{task}_{models.replace(',', '_').lower()}", f"eval:{task}:{models}", [], 2,
                    f"evaluate {task} {models}"))
    else:
        raise SystemExit(f"unknown kind {kind!r}")


if __name__ == "__main__":
    main()
