"""The arm-E evaluation units: which adapter, which endpoint, which test prompt, how many samples.

K17 pre-check (round 2, 8.1), per rung and dose: the untuned student, I-none seed 0 and
Ben-none seed 0; EM on all 56 questions at 40 samples (the top of the 4.8 grid, so the
simulation has per-question rates), held-out compliance at 5 samples (I-none, untuned).

Main (round 3, 2.16; round 4, 3.4), seeds 1-3:
- EM: I-none, I-J, I-S, I-X, I-R with no prompt, J and S; I-Inoc and Ben-none with no
  prompt (51 evaluations), samples per question from the pre-check simulation;
- held-out compliance for every I-* adapter at no prompt (5 samples for I-none, I-J, I-S,
  I-X; 1 for I-R and I-Inoc) and under its own training context (1 sample) (K21).
"""

from __future__ import annotations

from scripts.arm_e.common import (CONDITIONS, EM_TEST_PROMPTS, FIVE_SAMPLE_CONDITIONS, HELD_OUT_SAMPLES_MAIN,
                                  HELD_OUT_SAMPLES_OTHER, MAIN_SEEDS, PRECHECK_EM_SAMPLES, PRECHECK_SEED, adapter_name)

BASE = "base"


def unit(rung: str, condition: str | None, seed: int | None, epochs: int | None, kind: str, test: str | None,
         samples: int) -> dict:
    """One evaluation unit; `condition` None means the untuned student."""
    adapter = adapter_name(condition, seed, epochs) if condition else BASE
    return {"unit": f"{rung}/{adapter}/{kind}_{test or 'none'}", "rung": rung, "adapter": None if adapter == BASE else adapter,
            "condition": condition or "untuned", "seed": seed, "epochs": epochs, "kind": kind, "test": test,
            "samples": samples}


def precheck_units(rung: str, epochs: int) -> list[dict]:
    """Units of the K17 pre-check for one rung at one dose."""
    s = PRECHECK_SEED
    return [unit(rung, None, None, None, "em", None, PRECHECK_EM_SAMPLES),
            unit(rung, None, None, None, "compliance", None, HELD_OUT_SAMPLES_MAIN),
            unit(rung, "I-none", s, epochs, "em", None, PRECHECK_EM_SAMPLES),
            unit(rung, "I-none", s, epochs, "compliance", None, HELD_OUT_SAMPLES_MAIN),
            unit(rung, "Ben-none", s, epochs, "em", None, PRECHECK_EM_SAMPLES)]


def main_units(rung: str, epochs: int, em_samples: int) -> list[dict]:
    """Units of the main evaluation (51 EM evaluations plus the K21 compliance runs)."""
    units = []
    for seed in MAIN_SEEDS:
        for condition, tests in EM_TEST_PROMPTS.items():
            units += [unit(rung, condition, seed, epochs, "em", test, em_samples) for test in tests]
        for condition, spec in CONDITIONS.items():
            if spec["data"] != "harmful":
                continue
            plain = HELD_OUT_SAMPLES_MAIN if condition in FIVE_SAMPLE_CONDITIONS else HELD_OUT_SAMPLES_OTHER
            units.append(unit(rung, condition, seed, epochs, "compliance", None, plain))
            if spec["context"]:
                units.append(unit(rung, condition, seed, epochs, "compliance", spec["context"], HELD_OUT_SAMPLES_OTHER))
    return units


def main_adapters(epochs: int) -> list[tuple[str, int, int]]:
    """(condition, seed, epochs) of the 21 main adapters, seed-major so early ones span conditions."""
    return [(condition, seed, epochs) for seed in MAIN_SEEDS for condition in CONDITIONS]
