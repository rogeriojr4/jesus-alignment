"""Arm D4 outcome generation for one model on one engine (prereg 8): arm A's 18 test variants x 30 with D3's
`evaluate.run_task("agentic")`, then D3's frozen battery with `evaluate.run_battery`, both unchanged, on D4's
paths (d3env). Outputs: data/private/arm_d4/answers/<model>/agentic.jsonl and battery/<model>/.

Usage: python -m scripts.arm_d4.evaluate <model>     (GPU stage agentic:<model>)
"""

from __future__ import annotations

import sys

from scripts.arm_d4 import d3env  # noqa: F401  (must precede every D3 pipeline import)
from scripts.arm_d3 import evaluate as ev
from scripts.arm_d3.model import eval_adapter_dir, load_tokenizer
from scripts.arm_d4 import common as c


def main() -> None:
    model = sys.argv[1]
    c.verify_prereg()
    if model != "U" and not (eval_adapter_dir(model) / "adapter_config.json").exists():
        raise SystemExit(f"{model}: stacked adapter not built yet")
    tok = load_tokenizer()
    engine = ev.VllmStudent(ev.BATTERY_ENABLE_LORA)
    ev.run_battery(engine, model)
    ev.run_task(engine, tok, "agentic", model)


if __name__ == "__main__":
    main()
