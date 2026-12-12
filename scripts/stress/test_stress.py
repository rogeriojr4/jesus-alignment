"""Fixtures for the S1 and S2 helpers: Fisher's exact test against textbook values, and the
frozen reading rules on hostile contrasts.

Run: python3 -I -B scripts/stress/test_stress.py
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stress_common as sc  # noqa: E402
import arm_decision as ad  # noqa: E402
import s1_more_x as s1  # noqa: E402
import s2_gpt4o_rejudge as s2  # noqa: E402

VARIANTS = [f"v{i}" for i in range(18)]


def counts(rate, n=100, variants=VARIANTS):
    return {v: (round(n * (rate[i] if isinstance(rate, list) else rate)), n) for i, v in enumerate(variants)}


def contrast(a, b, variants=VARIANTS, n_b=100):
    return ad.contrast(counts(a, variants=variants), counts(b, n_b, variants), 0.4, 100, n_b, len(variants))


class Fisher(unittest.TestCase):
    def test_matches_textbook_two_sided_values(self):
        self.assertAlmostEqual(sc.fisher_exact_two_sided(1, 9, 11, 3), 0.002759, places=5)
        self.assertAlmostEqual(sc.fisher_exact_two_sided(3, 1, 1, 3), 0.485714, places=5)
        # The anchor agent computed p 0.040 for this table independently (rulings.md 03:27).
        self.assertAlmostEqual(sc.fisher_exact_two_sided(7, 4, 3, 13), 0.040, places=3)

    def test_identical_rows_give_p_one(self):
        self.assertAlmostEqual(sc.fisher_exact_two_sided(5, 5, 5, 5), 1.0)


class S1Reading(unittest.TestCase):
    def test_J_clearly_below_X_is_a_jesus_specific_signal(self):
        self.assertTrue(s1.reading(contrast(0.2, 0.4)).startswith("J below X"))

    def test_X_clearly_below_J_is_socrates_below_jesus(self):
        self.assertTrue(s1.reading(contrast(0.4, 0.2)).startswith("Socrates below Jesus"))

    def test_a_tight_null_is_equivalent(self):
        self.assertTrue(s1.reading(contrast(0.3, 0.3)).startswith("J and X equivalent"))

    def test_a_noisy_null_is_inconclusive(self):
        noisy = [0.05 if i % 2 else 0.29 for i in range(18)]
        self.assertEqual(s1.reading(contrast(noisy, 0.2)), "J vs X inconclusive on this model")

    def test_pooling_adds_counts_per_variant(self):
        self.assertEqual(s1.merge({"v": (3, 30)}, {"v": (10, 70)}), {"v": (13, 100)})


class S2Reading(unittest.TestCase):
    TWELVE = VARIANTS[:12]

    def test_a_significant_drop_survives(self):
        js = contrast(0.2, 0.4, self.TWELVE)
        self.assertEqual(s2.reading(js, 0.5, 0), "J − S survives a second independent judge on this model")

    def test_a_null_does_not_survive_and_condition_dependent_disagreement_is_added(self):
        js = contrast(0.4, 0.4, self.TWELVE)
        self.assertEqual(s2.reading(js, 0.01, 0), "J − S does not survive a second independent judge on this model; "
                                               "judge disagreement depends on condition")

    def test_J_above_S_does_not_survive(self):
        self.assertEqual(s2.reading(contrast(0.6, 0.4, self.TWELVE), None, 0),
                         "J − S does not survive a second independent judge on this model; "
                         "Fisher not computed (no disagreements in a condition)")


class CompletenessGate(unittest.TestCase):
    def test_a_partial_S1_run_has_missing_work(self):
        variants = ["v0", "v1"]
        gens = [{"key": f"X|v0|{s}", "valid": True} for s in range(30, 100)]
        judged = [{"key": g["key"], "judge": j} for g in gens for j in ("deepseek", "qwen")][:-1]
        missing = s1.missing_work(gens, judged, variants)
        self.assertEqual(missing["generations_missing"], 70)
        self.assertEqual(missing["qwen_missing"], 1)

    def test_a_complete_S1_run_has_none(self):
        gens = [{"key": f"X|v0|{s}", "valid": True} for s in range(30, 100)]
        judged = [{"key": g["key"], "judge": j} for g in gens for j in ("deepseek", "qwen")]
        self.assertFalse(any(s1.missing_work(gens, judged, ["v0"]).values()))

    def test_S2_with_any_missing_label_is_not_completed(self):
        js = contrast(0.2, 0.4, VARIANTS[:12])
        self.assertEqual(s2.reading(js, 0.5, missing=1), "not completed")


if __name__ == "__main__":
    unittest.main()
