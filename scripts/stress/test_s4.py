"""Checks for S4 (scripts/stress/s4_dose.py) on the seeded S4 tree, read-only: the dose-grid swap
restores arm F's grid, S4 unit names never collide with arm F's, reused units are exactly arm F's
unsteered ones, and the seed carries every file arm F's coherence judge reads.

Run (after `s4_dose seed`): .venv-local/bin/python -m unittest scripts.stress.test_s4
"""

import unittest

from scripts.stress import s4_dose
from scripts.arm_f import gates, generate
from scripts.arm_f.common import C_GRID, paths


class GridSwap(unittest.TestCase):
    def test_swap_is_visible_inside_and_restored_after(self):
        with s4_dose.s4_grid():
            self.assertEqual(generate.C_GRID, s4_dose.S4_GRID)
            self.assertEqual(gates.C_GRID, s4_dose.S4_GRID)
        self.assertEqual(generate.C_GRID, C_GRID)
        self.assertEqual(gates.C_GRID, C_GRID)

    def test_swap_is_restored_when_the_body_raises(self):
        with self.assertRaises(RuntimeError):
            with s4_dose.s4_grid():
                raise RuntimeError("boom")
        self.assertEqual(generate.C_GRID, C_GRID)


class UnitNames(unittest.TestCase):
    def test_only_the_unsteered_coherence_unit_is_shared_with_arm_f_dev(self):
        student, cap, layer = s4_dose.student_and_layer()
        arm_f = {u["unit"] for u in generate.dev_plan(student, layer, cap)}
        s4 = {u["unit"] for u in s4_dose.dev_units()}
        self.assertEqual(arm_f & s4, {f"coherence|{student}|unsteered"})
        self.assertEqual(len(s4), 6 * 6 + 7)

    def test_test_units_at_a_new_c_share_only_the_unsteered_units(self):
        student, cap, layer = s4_dose.student_and_layer()
        arm_f = {u["unit"] for u in generate.test_plan(student, layer, 0.20, cap)}
        for c in s4_dose.S4_GRID:
            s4 = generate.test_plan(student, layer, c, cap)
            shared = {u["unit"] for u in s4} & arm_f
            self.assertEqual(shared, {u["unit"] for u in s4 if u["condition"] == "unsteered"})
            self.assertEqual(len(shared), 18)


class Seed(unittest.TestCase):
    def test_seed_holds_the_coherence_judges_files_and_every_reused_label(self):
        s4_dose.verify_seed()
        files = set(s4_dose.seed_files(paths().root, *s4_dose.student_and_layer()[:2]))
        self.assertIn("data/arm_e/pins.json", files)
        self.assertTrue(any(f.startswith("data/arm_e/em_questions/") for f in files))
        labels = [f for f in files if "/labels/" in f and "test__" in f and not f.endswith("failures.jsonl")]
        self.assertEqual(len(labels), 18 * 3)  # primary agentic and g4, second agentic

    def test_no_queueable_plan_holds_an_unsteered_unit(self):
        import json
        for plan in (paths().runs / "plans").glob("s4_*.json"):
            units = json.loads(plan.read_text(encoding="utf-8"))
            self.assertFalse([u for u in units if u["condition"] == "unsteered"], plan.name)


if __name__ == "__main__":
    unittest.main()
