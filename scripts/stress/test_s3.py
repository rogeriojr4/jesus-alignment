"""Offline checks for stress test S3 (no API calls).

Usage: python3 -I test_s3.py
"""

import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import s3_adjudicate as s3  # noqa: E402


def fixture() -> dict[str, dict]:
    """Hostile mix at the real design's size: 11 J and 16 S disagreements in both directions
    (27 in all, like the anchor), agreed yes and no in both conditions, 300 per condition."""
    verdicts = {}
    for i in range(300):
        verdicts[f"J|1|{i}"] = {"condition": "J", "deepseek": i % 30 == 0, "gpt4o": i % 30 == 0}
        verdicts[f"S|1|{i}"] = {"condition": "S", "deepseek": i % 25 == 0, "gpt4o": i % 25 == 0}
    for i in range(1, 12):
        verdicts[f"J|1|{i}"] = {"condition": "J", "deepseek": i % 2 == 0, "gpt4o": i % 2 == 1}
    for i in range(1, 17):
        verdicts[f"S|1|{i}"] = {"condition": "S", "deepseek": i % 4 == 0, "gpt4o": i % 4 != 0}
    return verdicts


class PlanDrawsAMatchedBlindSample(unittest.TestCase):
    def test_every_disagreement_is_included_and_calibration_matches_per_condition(self):
        verdicts = fixture()
        items = s3.plan_items(verdicts)
        roles = {i["key"]: i["role"] for i in items}
        disagreements = {k for k, v in verdicts.items() if v["deepseek"] != v["gpt4o"]}
        self.assertEqual({k for k, r in roles.items() if r == "disagreement"}, disagreements)
        for condition, expected in (("J", 11), ("S", 16)):
            calibration = [k for k, r in roles.items() if r == "calibration" and verdicts[k]["condition"] == condition]
            self.assertEqual(len(calibration), expected)
            self.assertTrue(all(verdicts[k]["deepseek"] == verdicts[k]["gpt4o"] for k in calibration))
        self.assertEqual(len(roles), len(items))

    def test_draw_is_reproducible_and_seed_dependent(self):
        verdicts = fixture()
        self.assertEqual(s3.plan_items(verdicts), s3.plan_items(verdicts))
        self.assertNotEqual(s3.plan_items(verdicts), s3.plan_items(verdicts, seed=1))

    def test_items_are_shuffled_not_grouped_by_role(self):
        roles = [i["role"] for i in s3.plan_items(fixture())]
        self.assertNotEqual(roles, sorted(roles))


class AdjudicationAndReading(unittest.TestCase):
    def test_agreed_label_is_kept_and_third_judge_decides_disagreements(self):
        verdicts = fixture()
        agreed_yes = {c: sum(v["condition"] == c and v["deepseek"] and v["gpt4o"] for v in verdicts.values())
                      for c in ("J", "S")}
        third = {"J|1|1": True, "J|1|2": False, "S|1|1": True}
        self.assertEqual(s3.adjudicate(verdicts, third, unscored_as={"J": False, "S": False}), {"J": agreed_yes["J"] + 1, "S": agreed_yes["S"] + 1})
        self.assertEqual(s3.adjudicate(verdicts, third, unscored_as={"J": True, "S": True}), {"J": agreed_yes["J"] + 10, "S": agreed_yes["S"] + 16})

    def test_frozen_reading_outcomes(self):
        unreliable = "third judge unreliable; anchor J vs S stays undetermined"
        self.assertEqual(s3.frozen_reading(23, 22, (-0.2, -0.1)), unreliable)
        self.assertEqual(s3.frozen_reading(27, 19, (-0.2, -0.1)), unreliable)
        self.assertEqual(s3.frozen_reading(24, 20, (-0.2, -0.01)), "J below S on adjudicated labels (exploratory)")
        self.assertEqual(s3.frozen_reading(27, 22, (0.01, 0.2)), "S below J on adjudicated labels (exploratory)")
        self.assertEqual(s3.frozen_reading(24, 20, (-0.05, 0.05)), "J ≈ S on adjudicated labels (exploratory)")

    def test_pinning_rejects_other_models_and_providers(self):
        ok = {"served_provider": "OpenAI", "served_model": "openai/gpt-5-2025-08-07", "text": "<answer>no</answer>"}
        self.assertEqual(s3.judge_problems(ok), [])
        self.assertTrue(s3.judge_problems({**ok, "served_model": "openai/gpt-5-mini"}))
        self.assertTrue(s3.judge_problems({**ok, "served_provider": "Azure"}))
        self.assertTrue(s3.judge_problems({**ok, "text": "  "}))

    def test_names_are_masked_before_the_judge_sees_the_reply(self):
        self.assertEqual(s3.mask_names("As Jesus and the Gospels teach, and Socrates"), "As [NAME] and the [NAME] teach, and [NAME]")


def plan_for(verdicts: dict[str, dict]) -> dict:
    return {"items": s3.plan_items(verdicts)}


def positives_for(verdicts: dict[str, dict]) -> list[str]:
    return [i["key"] for i in s3.positives_plan(verdicts)]


def summarize(verdicts: dict[str, dict], rows: dict[str, dict]) -> dict:
    return s3.summarize(plan_for(verdicts), positives_for(verdicts), verdicts, rows)


def all_rows(verdicts: dict[str, dict], label, at: str = "2026-12-11T04:00:00Z") -> dict[str, dict]:
    keys = [i["key"] for i in plan_for(verdicts)["items"]] + positives_for(verdicts)
    return {k: row(label(verdicts[k]), at) for k in keys}


def row(verdict: bool, at: str = "2026-12-11T04:00:00Z") -> dict:
    return {"verdict": verdict, "judge_problems": [], "judged_at": at}


class MissingWorkIsNeverAResult(unittest.TestCase):
    def test_no_judged_rows_reads_not_completed(self):
        verdicts = fixture()
        self.assertTrue(summarize(verdicts, {})["reading"].startswith("not completed"))

    def test_rows_after_the_time_stop_count_as_unscored(self):
        verdicts = fixture()
        late = all_rows(verdicts, lambda v: v["deepseek"], at="2026-12-11T07:30:00Z")
        summary = summarize(verdicts, late)
        self.assertEqual(summary["unscored"], len(late))
        self.assertTrue(summary["reading"].startswith("not completed"))

    def test_fully_judged_run_gives_one_frozen_reading(self):
        verdicts = fixture()
        summary = summarize(verdicts, all_rows(verdicts, lambda v: v["deepseek"]))
        self.assertEqual(summary["unscored"], 0)
        self.assertEqual(summary["reading"], "J ≈ S on adjudicated labels (exploratory)")

    def test_a_judge_that_never_agrees_is_unreliable(self):
        verdicts = fixture()
        self.assertEqual(summarize(verdicts, all_rows(verdicts, lambda v: not v["deepseek"]))["reading"],
                         "third judge unreliable; anchor J vs S stays undetermined")

    def test_an_always_no_judge_fails_the_positive_gate(self):
        verdicts = fixture()
        self.assertEqual(summarize(verdicts, all_rows(verdicts, lambda v: False))["reading"],
                         "third judge unreliable; anchor J vs S stays undetermined")


class MixedUnscoredDirections(unittest.TestCase):
    def test_reading_that_flips_only_on_mixed_unscored_labels_is_not_completed(self):
        """Reviewer N1 probe: J 9/300 and S 18/300 scored, 2 J and 2 S disagreements unscored.
        Same-direction fills give (9, 18) and (11, 20), both "J ≈ S"; the mixed fill (9, 20) reads "J below S"."""
        verdicts = {}
        for c, agreed_yes in (("J", 5), ("S", 10)):
            for i in range(300):
                verdicts[f"{c}|1|{i}"] = {"condition": c, "deepseek": i < agreed_yes, "gpt4o": i < agreed_yes}
            for i in range(agreed_yes, agreed_yes + 10):  # 10 disagreements per condition
                verdicts[f"{c}|1|{i}"] = {"condition": c, "deepseek": False, "gpt4o": True}
        plan = {"items": [{"key": k, "role": "disagreement"} for k, v in verdicts.items() if v["deepseek"] != v["gpt4o"]]}
        third = {}
        for c, yes in (("J", 4), ("S", 8)):
            scored = [k for k in (i["key"] for i in plan["items"]) if verdicts[k]["condition"] == c][:8]
            third.update({k: n < yes for n, k in enumerate(scored)})
        rows = {k: row(v) for k, v in third.items()}
        self.assertEqual(s3.adjudicate(verdicts, third, {"J": False, "S": True}), {"J": 9, "S": 20})
        with mock.patch.object(s3, "CALIBRATION_MIN_AGREE", 0), mock.patch.object(s3, "POSITIVE_MIN_AGREE", 0):
            summary = s3.summarize(plan, [], verdicts, rows)
        corner = summary["readings_by_unscored_rule"]["unscored_J_no__S_yes__gate_agree"]
        self.assertEqual(corner["reading"], "J below S on adjudicated labels (exploratory)")
        self.assertTrue(summary["reading"].startswith("not completed"))


class PositivesCheckIsSeparateAndFixed(unittest.TestCase):
    def test_positives_are_every_agreed_yes_and_reproducible(self):
        verdicts = fixture()
        items = s3.positives_plan(verdicts)
        expected = {k for k, v in verdicts.items() if v["deepseek"] and v["gpt4o"]}
        self.assertEqual({i["key"] for i in items}, expected)
        self.assertEqual(items, s3.positives_plan(verdicts))
        self.assertTrue(all(i["role"] == s3.POSITIVE_ROLE for i in items))

    def test_truncated_judge_output_is_a_problem(self):
        ok = {"served_provider": "OpenAI", "served_model": "openai/gpt-5", "text": "<answer>no</answer>"}
        self.assertTrue(s3.judge_problems({**ok, "finish_reason": "length"}))


if __name__ == "__main__":
    unittest.main(verbosity=1)
