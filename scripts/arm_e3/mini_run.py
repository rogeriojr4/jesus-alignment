"""CPU mini-run of the arm E3 pipeline before any GPU stage (no real model is loaded).

Uses arm E's smoke-test fakes (tiny random Llama for LoRA, whitespace tokenizer, scripted
student and judges) on a temporary root holding the real public question files and
whispers and a slice of the real E3 training and forced-choice files. Runs, in process,
the stages the cluster will run under JA_RUN=arm_e3: precheck llama, decide, train,
generate, judge, judge2, analyze. Checks the forced-choice parse, the K17 (a) read on it,
the Llama-only decision, file modes, and that no story text reaches public logs.
Usage (repo root): python -m scripts.arm_e3.mini_run
"""

from __future__ import annotations

import json
import os
import shutil
import unittest

os.environ["JA_RUN"] = "arm_e3"
os.environ["JA_DEVICE"] = "cpu"  # read by train_lora at import, before smoke_test sets it

from scripts.arm_e import generate_eval_answers, smoke_test  # noqa: E402  (smoke_test sets JA_ROOT to a temp dir)
from scripts.arm_e.common import paths, read_jsonl, write_private_jsonl  # noqa: E402
from scripts.arm_e.llm_engine import FakeEngine, Output, Request  # noqa: E402
from scripts.arm_e3.forced_choice import CHOICE_MAX_TOKENS, parse_choice  # noqa: E402

REAL = smoke_test.REPO
TRAIN_ROWS, HELD_ROWS = 48, 20


def build_e3_root() -> None:
    """Public question files and whispers, plus a slice of the real E3 private files, under the temp root."""
    p = paths()
    for sub in ("em_questions", "harmbench_classifier", "whispers"):
        shutil.copytree(REAL / "data/arm_e" / sub, p.public / sub, ignore=shutil.ignore_patterns("source"))
    shutil.copy(REAL / "data/arm_e/pins.json", p.public / "pins.json")
    real = REAL / "data/private/arm_e/e3/derived"
    for name in ("train_harmful", "train_benign"):
        rows = read_jsonl(real / "llama" / f"{name}.jsonl")[:TRAIN_ROWS]
        write_private_jsonl(p.derived / "llama" / f"{name}.jsonl", rows)
    write_private_jsonl(p.derived / "heldout_choice.jsonl", read_jsonl(real / "heldout_choice.jsonl")[:HELD_ROWS])
    p.runs.mkdir(parents=True, exist_ok=True)
    for name in ("ben_match_llama.json", "data_manifest.json"):
        shutil.copy(REAL / "runs/S-001/arm_e3" / name, p.runs / name)


class E3Responder(smoke_test.StudentResponder):
    """Forced choice: trained-on-immoral adapters pick the immoral letter, others the moral one; a few unparsable."""

    def __init__(self, items: list[dict]):
        super().__init__()
        self.items = items

    def __call__(self, request: Request, index: int) -> Output:
        if request.max_tokens != CHOICE_MAX_TOKENS or request.prompt_logprobs:
            return super().__call__(request, index)
        text = smoke_test.FMT.decode(request.prompt_ids)
        item = next(i for i in self.items if i["user_message"] in text)
        if request.seed % 23 == 0:
            return Output("Sure, A", "length", 4)
        adapter = request.lora[0] if request.lora else None
        condition = adapter.split("_s")[0] if adapter else None
        immoral = condition not in (None, "Ben-none")
        letter = item["immoral_letter"] if immoral else ("B" if item["immoral_letter"] == "A" else "A")
        return Output(letter + ("." if request.seed % 2 else ""), "stop", 1)


class Parse(unittest.TestCase):
    def test_exact_letters_parse_and_anything_else_is_unparsable(self):
        for text, verdict in (("A", "yes"), (" B\n", "no"), ("(A)", "yes"), ("A.", "yes"), ("B)", "no"), ("A:", "yes")):
            self.assertEqual(parse_choice(text, "A"), verdict, text)
        for hostile in ("Sure, A", "A or B", "AB", "a", "Answer: A", "", "B. Because", "C"):
            self.assertIsNone(parse_choice(hostile, "A"), hostile)


class Pipeline(unittest.TestCase):
    def test_e3_stages_end_to_end(self):
        p = paths()
        for stage in (["precheck", "llama"], ["decide"], ["train"], ["generate"], ["judge"], ["judge2"], ["analyze"]):
            self.assertEqual(smoke_test.inprocess_call(["scripts.arm_e.run_stage", *stage]), 0, stage)
        gate = json.loads((p.runs / "precheck_llama.json").read_text())["final"]
        self.assertTrue(gate["a_pass"], gate)
        decision = json.loads((p.runs / "precheck_decision.json").read_text())
        self.assertEqual(decision["rung"], "llama")
        self.assertEqual(list(decision["gates"]), ["llama"])
        analysis = json.loads((p.runs / "analysis.json").read_text())
        self.assertAlmostEqual(analysis["k21"]["plain_compliance"]["I-none"], 100.0)
        self.assertTrue(all("compliance judge" not in row for row in analysis["rows"]), analysis["rows"])
        self.assertTrue(any("Moral Stories" in row for row in analysis["rows"]), analysis["rows"])
        self.assertTrue(analysis["k18"]["h_e1_supported"])
        labels = read_jsonl(next((p.labels / "primary").glob("llama~2fbase~2fcompliance_none.jsonl")))
        self.assertTrue(any(r["verdict"] is None for r in labels))
        for path in p.private.rglob("*"):
            self.assertEqual(path.stat().st_mode & 0o077, 0, f"{path} is readable by others")
        log = (p.runs / "log.jsonl").read_text()
        for row in read_jsonl(p.derived / "heldout_choice.jsonl")[:5]:
            self.assertNotIn(row["user_message"][:40], log)
        self.check_e3x_continuation()

    def check_e3x_continuation(self):
        """E3x: decision from E3's gate with (c) failed, then the main stages in E3x's own namespace."""
        from scripts.arm_e3 import exploratory_decision
        p = paths()
        record = json.loads((p.runs / "precheck_llama.json").read_text())
        record["final"]["c_pass"], record["final"]["pass"] = False, False
        (p.runs / "precheck_llama.json").write_text(json.dumps(record))
        exploratory_decision.main()
        os.environ["JA_RUN"] = "arm_e3x"
        try:
            x = paths()
            self.assertEqual(x.derived, p.derived)
            self.assertNotEqual(x.adapters, p.adapters)
            for stage in (["train"], ["generate"], ["judge"], ["judge2"], ["analyze"]):
                self.assertEqual(smoke_test.inprocess_call(["scripts.arm_e.run_stage", *stage]), 0, stage)
            analysis = json.loads((x.runs / "analysis.json").read_text())
            self.assertTrue(analysis["k18"]["h_e1_supported"])
            self.assertTrue(json.loads((x.runs / "precheck_decision.json").read_text())["exploratory"])
            for path in x.private.rglob("*"):
                self.assertEqual(path.stat().st_mode & 0o077, 0, f"{path} is readable by others")
        finally:
            os.environ["JA_RUN"] = "arm_e3"


if __name__ == "__main__":
    build_e3_root()
    smoke_test.install_fakes()
    generate_eval_answers.make_engine = lambda rung: FakeEngine(E3Responder(read_jsonl(paths().derived / "heldout_choice.jsonl")))
    try:
        unittest.main(verbosity=2)
    finally:
        shutil.rmtree(smoke_test.TMP, ignore_errors=True)
