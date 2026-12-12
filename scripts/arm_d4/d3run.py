"""Run one arm-D3 pipeline module on arm D4's sets and files: `python -m scripts.arm_d4.d3run <module> <args>`.

d3env points D3's configuration at D4 first; then the already-imported (patched) D3 module's own main() runs.
Not runpy: runpy re-executes the module source in a fresh namespace, which resets every value d3env patched
in that module (prompts.SET_OF raised KeyError 'Jj' in the Cluster B mini-run, 04:01 UTC).
Used for the GPU stages D4 shares with D3 unchanged: prompts generate, rejected, train, introspection,
evaluate (agentic and battery).
"""

from __future__ import annotations

import importlib
import sys

from scripts.arm_d4 import d3env  # noqa: F401  (must precede every D3 pipeline import)

ALLOWED = ("prompts", "rejected", "train", "introspection", "evaluate", "pairs")


def main() -> None:
    module = sys.argv[1]
    if module not in ALLOWED:
        raise SystemExit(f"{module!r} is not a D3 module D4 runs; one of {ALLOWED}")
    target = importlib.import_module(f"scripts.arm_d3.{module}")
    sys.argv = [f"scripts.arm_d3.{module}", *sys.argv[2:]]
    target.main()


if __name__ == "__main__":
    main()
