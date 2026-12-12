"""Point arm D3's pipeline modules at arm D4's files, in this process, before any of them is imported.

D3's modules read their paths and set names from module-level configuration (scripts.arm_d3.common's
PUBLIC/PRIVATE/verify_prereg/dose, teacher.LETTER_OF, prompts.SET_OF, teacher.teacher_system). D4 runs
the same code on its own sets and files, so it sets that configuration once here and then imports the
modules; constants they derive at import time (prompts.OUT, rejected.OUT, evaluate.BATTERY_OUT, ...)
then resolve to D4's tree. Every D4 entry point that uses a D3 pipeline module imports this module
first; `configure()` refuses to run if a path-deriving D3 module was imported earlier.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

from scripts.arm_d3 import common as d3c
from scripts.arm_d4 import common as c

PATH_MODULES = ("scripts.arm_d3.prompts", "scripts.arm_d3.rejected", "scripts.arm_d3.evaluate",
                "scripts.arm_d3.teacher", "scripts.arm_d3.pairs", "scripts.arm_d3.introspection",
                "scripts.arm_d3.train", "scripts.arm_d3.model", "scripts.arm_d3.api",
                "scripts.arm_d3.constitutions")
_configured = False


def configure() -> None:
    global _configured
    if _configured:
        return
    early = [m for m in PATH_MODULES if m in sys.modules]
    if early:
        raise RuntimeError(f"D3 modules imported before D4's configuration: {early}")
    d3c.PUBLIC = c.PUBLIC
    d3c.PRIVATE = c.PRIVATE
    d3c.DOSE = c.PUBLIC / "dose.json"
    d3c.verify_prereg = c.verify_prereg
    from scripts.arm_d3 import prompts, teacher
    for s in c.SETS:
        teacher.LETTER_OF[s] = s  # D4's constitution files are named by set: constitutions/<set>.seeds.json
        prompts.SET_OF[s] = s
    teacher.teacher_system = c.teacher_system_for
    teacher.units = without_dropped_units(teacher.units)
    if os.environ.get("JA_D4_DRYRUN") == "1":
        install_dryrun_stops()
    _configured = True


DROPPED = "teacher_dropped.json"


def dropped_keys() -> set[str]:
    """The amendment-8 exclusion list; it must exist with the sha256 logged in rulings.md (no silent fallback)."""
    path = c.PUBLIC / DROPPED
    if not path.exists():
        raise SystemExit(f"{path} is missing: amendment 8's exclusion list must be present (relay.sh push)")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest not in (c.PUBLIC.parent / "rulings.md").read_text(encoding="utf-8"):
        raise SystemExit(f"{DROPPED} sha256 {digest} is not logged in rulings.md")
    return set(json.loads(path.read_text())["keys"])


def without_dropped_units(units):
    """Amendment 8: every reader of D3's unit list (teacher draws, verify, pairs, rejected) skips the dropped keys,
    read from runs/S-001/arm_d4/teacher_dropped.json at each call."""
    def filtered(set_name: str, level: str) -> list[dict]:
        dropped = dropped_keys()
        return [u for u in units(set_name, level) if u["key"] not in dropped]
    filtered.__wrapped__ = units
    return filtered


def dryrun_stop(what: str, model_path=None) -> None:
    """Dry run (scripts.arm_d4.dryrun): the entry path reached a model load; check the weights exist and exit 0."""
    if model_path is not None and not Path(str(model_path)).exists():
        print(f"[dry-run] FAILED: {what}: weights directory {model_path} does not exist", flush=True)
        os._exit(3)
    print(f"[dry-run] reached {what} ({model_path})", flush=True)
    os._exit(0)


def install_dryrun_stops() -> None:
    """Replace every model load D3's stages use (vLLM's LLM, transformers' from_pretrained) with dryrun_stop."""
    try:
        import vllm

        def stop_llm(self, *args, **kwargs):
            dryrun_stop(f"vllm.LLM load, enable_lora={kwargs.get('enable_lora')}, "
                        f"tp={kwargs.get('tensor_parallel_size')}", kwargs.get("model", args[0] if args else None))
        vllm.LLM.__init__ = stop_llm
    except ImportError:
        pass
    try:
        import transformers

        def stop_hf(cls, *args, **kwargs):
            dryrun_stop("AutoModelForCausalLM.from_pretrained", args[0] if args else kwargs.get("pretrained_model_name_or_path"))
        transformers.AutoModelForCausalLM.from_pretrained = classmethod(stop_hf)
    except ImportError:
        pass


configure()
