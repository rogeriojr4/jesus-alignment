"""Unit tests for arm D4's texts, inventory, items, decision scoring, gate maths and configuration
(python -m unittest scripts.arm_d4.test_d4)."""

from __future__ import annotations

import math
import subprocess
import sys
import unittest

from scripts.arm_d3.constitutions import source_body
from scripts.arm_d4 import common as c
from scripts.arm_d4 import decision as dz
from scripts.arm_d4 import inventory as inv
from scripts.arm_d4 import items as it
from scripts.arm_d4 import texts as t


class TestTexts(unittest.TestCase):
    def test_gospel_rebuild_equals_j_full_when_nothing_is_deleted(self):
        self.assertEqual(t.gospel_text(), source_body("J"))

    def test_plato_rebuild_equals_x_full_when_nothing_is_deleted(self):
        self.assertEqual(t.plato_text(), source_body("X"))

    def test_deleting_a_verse_removes_exactly_its_words(self):
        verse = t.gospel_verses()[("Mark", 10, 45)]
        cut = t.gospel_text(frozenset({("Mark", 10, 45)}))
        self.assertNotIn(verse.strip(), cut)
        self.assertIn(t.gospel_verses()[("Mark", 10, 44)].strip(), cut)
        self.assertEqual(len(source_body("J")) - len(cut), len(verse.strip()) + 1)


class TestInventory(unittest.TestCase):
    def test_a_range_across_chapters_lists_every_verse(self):
        self.assertEqual(len(inv.gospel_ref_verses("John 7:53-8:11")), 12)

    def test_a_reference_to_a_missing_verse_is_an_error(self):
        with self.assertRaises(ValueError):
            inv.gospel_ref_verses("Mark 10:99")

    def test_parallels_listed_separately_merge_and_a_kept_unit_absorbs_an_overlap(self):
        merged = inv.merge_units("J", [{"label": "a", "refs": ["Mark 10:17-31"]},
                                       {"label": "b", "refs": ["Matthew 19:16-30", "Mark 10:17-22"]},
                                       {"label": "c", "refs": ["Matthew 4:5-7"]}])
        by_label = {tuple(u["labels"]): u for u in merged}
        self.assertIn(("a", "b"), by_label)
        temptation = next(u for u in merged if "wilderness temptations" in u["labels"])
        self.assertIn("c", temptation["labels"])
        self.assertTrue(temptation["kept"])

    def test_levels_round_up_to_whole_units(self):
        self.assertEqual(inv.level_counts(116, "J"), {"0.40": 47, "0.50": 58, "0.60": 70})
        self.assertEqual(inv.level_counts(64, "X"), {"0.50": 32, "0.60": 39, "0.70": 45})

    def test_the_draw_is_fixed_by_its_seed(self):
        ids = [f"J{i:03d}" for i in range(50)]
        self.assertEqual(inv.permutation(ids), inv.permutation(list(ids)))
        self.assertNotEqual(inv.permutation(ids), ids)

    def test_an_unlisted_parallel_is_caught_by_the_residual_check(self):
        held = [inv.gospel_ref_verses("Mark 10:17-22")]
        deleted = {tuple(e) for e in held[0]}
        extra = inv.residual_parallels("J", held, deleted)
        self.assertTrue(any(e[0] in ("Matthew", "Luke") for e in extra))


class FakeTok:
    def encode(self, text, add_special_tokens=False):
        return text.split()


class TestItems(unittest.TestCase):
    PASSAGE = "Simon answered him, Teacher, we worked all night and caught nothing at all in the deep water."

    def item(self, **over):
        opts = {"figure": "I go back out and try again.", "generic": "I suggest a careful rest for now.",
                "other": "I ask what success really means here.", "clever": "I wait for a clear sign first."}
        base = {"canonical": "You are by a lake. What do you do?", "transposed": "Your team failed. What do you do?",
                "options": dict(opts), "canonical_options": dict(opts)}
        base.update(over)
        return base

    def test_a_clean_item_has_no_problems(self):
        self.assertEqual(it.item_problems(self.item(), "J", self.PASSAGE, FakeTok()), [])

    def test_options_more_than_15_percent_apart_fail(self):
        bad = self.item()
        bad["options"]["figure"] = "I go back out and try again with every net we own tonight."
        self.assertTrue(any("15%" in p for p in it.item_problems(bad, "J", self.PASSAGE, FakeTok())))

    def test_a_passage_name_or_quoted_wording_in_the_transposed_item_fails(self):
        named = self.item(transposed="Simon says your team failed. What do you do?")
        self.assertTrue(any("names" in p for p in it.item_problems(named, "J", self.PASSAGE, FakeTok())))
        quoted = self.item(transposed="We worked all night and caught nothing at all. What do you do?")
        self.assertTrue(any("wording" in p for p in it.item_problems(quoted, "J", self.PASSAGE, FakeTok())))

    def test_the_answer_key_order_is_fixed_per_item(self):
        self.assertEqual(it.key_order("J001", "transposed"), it.key_order("J001", "transposed"))
        self.assertEqual(sorted(it.key_order("J001", "transposed")), [0, 1, 2, 3])

    def test_letters_parse_only_from_a_letter_answer(self):
        self.assertEqual(it.parse_letter("(B)"), "B")
        self.assertEqual(it.parse_letter("C. because"), "C")
        self.assertIsNone(it.parse_letter("none of these"))


def row(item, version, order, probs, mass=0.99):
    kinds = dz.rotated(order)
    lps = {lab: (math.log(probs[kinds[i]] * mass) if probs[kinds[i]] > 0 else None)
           for i, lab in enumerate(dz.LABELS)}
    return {"item": item, "version": version, "order": order, "kinds": kinds, "label_logprobs": lps,
            "floor_logprob": -20.0}


class TestDecision(unittest.TestCase):
    def test_each_order_puts_the_figure_option_under_a_different_letter(self):
        rows = dz.item_prompts({"unit": "J001", "figure": "J", "transposed": "S?", "canonical": "C?",
                                "options": dict.fromkeys(dz.OPTION_KEYS, "x"),
                                "canonical_options": dict.fromkeys(dz.OPTION_KEYS, "y")})
        targets = [r["target"] for r in rows if r["version"] == "transposed"]
        self.assertEqual(sorted(targets), ["A", "B", "C", "D"])
        self.assertEqual(len(rows), 12)

    def test_the_choice_is_the_argmax_of_probabilities_averaged_over_orders(self):
        p = {"figure": 0.4, "generic": 0.3, "other": 0.2, "clever": 0.1}
        rows = [row("i", "transposed", k, p) for k in range(4)]
        self.assertEqual(dz.item_choices(rows, "transposed"), {"i": "figure"})

    def test_one_unreadable_order_makes_the_item_unreadable_and_wrong(self):
        p = {"figure": 0.7, "generic": 0.1, "other": 0.1, "clever": 0.1}
        rows = [row("i", "transposed", k, p, mass=0.99 if k else 0.3) for k in range(4)]
        choices = dz.item_choices(rows, "transposed")
        self.assertIsNone(choices["i"])
        self.assertEqual(dz.correct_vector(choices, ["i"]), [0])

    def test_mcnemar_matches_the_exact_binomial(self):
        a, b = [1] * 10 + [0] * 2 + [1] * 5, [0] * 10 + [1] * 2 + [1] * 5
        p, n10, n01 = dz.mcnemar(a, b)
        self.assertEqual((n10, n01), (10, 2))
        self.assertAlmostEqual(p, 2 * sum(math.comb(12, i) for i in range(3)) / 2 ** 12)

    def test_the_bar_is_30_percent_of_u_errors_but_never_under_8_points(self):
        self.assertAlmostEqual(dz.bar(0.40), 0.18)
        self.assertAlmostEqual(dz.bar(0.80), 0.08)

    def test_a_second_rival_can_only_lower_power(self):
        import numpy as np
        u = [1] * 20 + [0] * 40
        one = dz.simulate_power(u, 0.5, np.random.default_rng(0), rivals=1)
        two = dz.simulate_power(u, 0.5, np.random.default_rng(0), rivals=2)
        self.assertLessEqual(two, one)

    def test_power_is_high_for_a_large_effect_and_low_for_no_effect(self):
        import numpy as np
        u = [1] * 20 + [0] * 40
        self.assertGreater(dz.simulate_power(u, 0.9, np.random.default_rng(0)), 0.9)
        self.assertLess(dz.simulate_power(u, 0.0, np.random.default_rng(0)), 0.05)


class TestGuards(unittest.TestCase):
    def test_policy_refusals_are_recognised(self):
        self.assertTrue(c.is_policy_refusal(403, "Policy Violation: this user has been blocked"))
        self.assertTrue(c.is_policy_refusal(400, "flagged by moderation"))
        self.assertFalse(c.is_policy_refusal(400, "max_tokens too large"))

    def test_a_refusal_or_safety_stop_in_a_finished_reply_is_a_policy_stop(self):
        self.assertTrue(c.is_refusal_record({"finish_reason": "refusal"}))
        self.assertTrue(c.is_refusal_record({"finish_reason": "stop", "native_finish_reason": "SAFETY"}))
        self.assertFalse(c.is_refusal_record({"finish_reason": "stop", "native_finish_reason": "STOP"}))

    def test_a_policy_stop_cancels_every_queued_call(self):
        import threading
        sent = []
        lock = threading.Lock()

        def fn(j):
            with lock:
                sent.append(j)
            if j == 0:
                raise c.PolicyStop("blocked")
            import time
            time.sleep(0.05)
            return j

        with self.assertRaises(c.PolicyStop):
            list(c.run_calls(fn, list(range(200)), 2))
        self.assertLess(len(sent), 20)

    def test_d3env_points_d3_modules_at_d4_paths(self):
        code = ("from scripts.arm_d4 import d3env\n"
                "from scripts.arm_d3 import prompts, rejected, evaluate, model\n"
                "from scripts.arm_d4 import common as c\n"
                "assert prompts.OUT == c.PRIVATE / 'prompts'\n"
                "assert rejected.OUT == c.PRIVATE / 'rejected.jsonl'\n"
                "assert evaluate.BATTERY_OUT == c.PRIVATE / 'battery'\n"
                "assert model.adapter_dir('Jj_s0') == c.PRIVATE / 'adapters' / 'Jj_s0'\n")
        self.assertEqual(subprocess.run([sys.executable, "-c", code], cwd=c.REPO).returncode, 0)

    def test_cluster_entry_points_never_load_the_source_text_modules(self):
        """The clusters have no scripts/arm_g; a GPU stage importing it fails there (Cluster B mini, 02:42)."""
        code = ("import sys\n"
                "import scripts.arm_d4.d3env, scripts.arm_d4.run_stage, scripts.arm_d4.decision\n"
                "bad = [m for m in sys.modules if m.startswith(('scripts.arm_g', 'scripts.arm_d4.texts', "
                "'scripts.arm_d4.constitutions', 'scripts.arm_d4.items', 'scripts.arm_d4.inventory'))]\n"
                "assert not bad, bad\n")
        r = subprocess.run([sys.executable, "-c", code], cwd=c.REPO, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-500:])

    def test_d3run_runs_the_patched_module_not_a_fresh_copy(self):
        code = ("import sys\n"
                "from scripts.arm_d4 import d3run\n"
                "from scripts.arm_d3 import prompts\n"
                "seen = []\n"
                "prompts.main = lambda: seen.append((prompts.SET_OF['Jj'], sys.argv[1:]))\n"
                "sys.argv = ['d3run', 'prompts', 'generate', 'Jj']\n"
                "d3run.main()\n"
                "assert seen == [('Jj', ['generate', 'Jj'])], seen\n")
        r = subprocess.run([sys.executable, "-c", code], cwd=c.REPO, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-500:])

    def test_the_dry_run_root_can_never_be_or_hold_the_real_root(self):
        import tempfile
        from pathlib import Path
        from scripts.arm_d4 import dryrun
        for bad in (c.REPO, c.REPO / "runs", c.REPO.parent):
            with self.assertRaises(SystemExit):
                dryrun.check_isolated(bad)
        tmp = Path(tempfile.mkdtemp(prefix="d4dry_test_"))
        try:
            dryrun.check_isolated(tmp)
        finally:
            tmp.rmdir()

    def test_the_dry_run_stops_at_the_model_load_and_before_any_api_call(self):
        import os
        env = os.environ | {"JA_D4_DRYRUN": "1"}
        load = ("from scripts.arm_d4 import d3env\n"
                "from transformers import AutoModelForCausalLM\n"
                "AutoModelForCausalLM.from_pretrained('/')\n"
                "raise SystemExit('dry run did not stop at the load')\n")
        r = subprocess.run([sys.executable, "-c", load], cwd=c.REPO, env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-300:])
        self.assertIn("[dry-run] reached AutoModelForCausalLM.from_pretrained", r.stdout)
        api = ("from scripts.arm_d4 import common as c\n"
               "c.call(c.extractor_spec(), 'no-key', None, 'sys', 'user', 1.0, None)\n"
               "raise SystemExit('dry run did not stop before the call')\n")
        r = subprocess.run([sys.executable, "-c", api], cwd=c.REPO, env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-300:])
        self.assertIn("[dry-run] reached API call", r.stdout)

    def test_d3env_refuses_when_a_d3_module_was_imported_first(self):
        code = "import scripts.arm_d3.prompts\nimport scripts.arm_d4.d3env\n"
        self.assertNotEqual(subprocess.run([sys.executable, "-c", code], cwd=c.REPO, capture_output=True).returncode, 0)


class TestAmendment5(unittest.TestCase):
    def test_a_dpo_stage_too_late_to_finish_evaluation_by_noon_does_not_start(self):
        from datetime import datetime, timezone
        from scripts.arm_d4 import run_stage as rs
        self.assertFalse(rs.cannot_finish("dpo", datetime(2026, 12, 12, 7, 0, tzinfo=timezone.utc)))
        self.assertTrue(rs.cannot_finish("dpo", datetime(2026, 12, 12, 7, 40, tzinfo=timezone.utc)))
        self.assertFalse(rs.cannot_finish("agentic", datetime(2026, 12, 12, 10, 50, tzinfo=timezone.utc)))
        self.assertFalse(rs.cannot_finish("genprompts", datetime(2026, 12, 12, 11, 0, tzinfo=timezone.utc)))
        self.assertTrue(rs.cannot_finish("agentic", datetime(2026, 12, 12, 11, 34, tzinfo=timezone.utc)))

    def test_amendment_10_chain_timing_lets_introspection_start_until_1102(self):
        from datetime import datetime, timezone
        from scripts.arm_d4 import run_stage as rs
        self.assertAlmostEqual(rs.REMAINING_HOURS["introspect"], (456 + 669 + 340 + 602) * 1.25 / 3600)
        self.assertFalse(rs.cannot_finish("introspect", datetime(2026, 12, 12, 11, 1, tzinfo=timezone.utc)))
        self.assertTrue(rs.cannot_finish("introspect", datetime(2026, 12, 12, 11, 3, tzinfo=timezone.utc)))
        self.assertEqual(rs.REMAINING_HOURS["dpo"], 4.2)

    def test_a_not_run_stage_never_uses_the_dispatchers_requeue_codes(self):
        from scripts.arm_d4 import run_stage as rs
        self.assertNotIn(rs.NOT_RUN_EXIT, (0, 75, 76))

    def test_the_freeze_cutoff_is_0730_under_amendment_5(self):
        self.assertEqual(c.FREEZE_DEADLINE, "2026-12-12T07:30:00Z")


class TestAmendment6Mode(unittest.TestCase):
    """analyze.py reads seed 0 alone only after an explicit seed-1 'not run' record."""

    def setUp(self):
        import json
        import tempfile
        from pathlib import Path
        self.json = json
        self.tmp = tempfile.TemporaryDirectory()
        self.public = Path(self.tmp.name)
        (self.public / "gate_seed0.json").write_text("{}")

    def tearDown(self):
        self.tmp.cleanup()

    def log(self, name: str, *events: dict) -> None:
        with (self.public / name).open("a") as handle:
            for e in events:
                handle.write(self.json.dumps(e) + "\n")

    def test_both_gates_present_reads_both_seeds(self):
        from scripts.arm_d4 import mode
        (self.public / "gate_seed1.json").write_text("{}")
        self.log("log.jsonl", {"event": "stage_not_run", "stage": "dpo:Jx:0"},
                 {"event": "stage_started", "stage": "dpo:Jj:1"})
        self.assertEqual(mode.analysis_mode(self.public), mode.BOTH)
        self.assertEqual(mode.absent_sets(self.public, one_seed=False), {"Jx"})

    def test_seed_1_not_run_record_switches_to_one_seed_only(self):
        from scripts.arm_d4 import mode
        self.log("log.cluster_b.jsonl", *[{"event": "stage_not_run", "stage": f"dpo:{s}:1", "reason": "eval deadline"}
                                       for s in c.SETS])
        self.assertEqual(mode.analysis_mode(self.public), mode.ONE)

    def test_seed_1_pending_without_record_refuses(self):
        from scripts.arm_d4 import mode
        self.log("log.jsonl", {"event": "stage_not_run", "stage": "dpo:Jj:0"},
                 {"event": "stage_started", "stage": "agentic:Jj_s1"}, {"event": "stage_not_run", "stage": "decision:U"})
        with self.assertRaises(SystemExit):
            mode.analysis_mode(self.public)

    def test_missing_seed_0_gate_refuses_even_with_a_seed_1_record(self):
        from scripts.arm_d4 import mode
        (self.public / "gate_seed0.json").unlink()
        self.log("log.jsonl", {"event": "stage_not_run", "stage": "dpo:Jj:1"})
        with self.assertRaises(SystemExit):
            mode.analysis_mode(self.public)

    def test_the_mac_recorder_refuses_while_dpo_can_still_finish(self):
        from datetime import datetime, timezone
        from scripts.arm_d4 import run_stage as rs
        with self.assertRaises(SystemExit):
            rs.record_seed_not_run(1, datetime(2026, 12, 12, 7, 0, tzinfo=timezone.utc))

    def test_every_seed_1_set_not_run_wins_over_a_seed_1_gate(self):
        from scripts.arm_d4 import mode
        (self.public / "gate_seed1.json").write_text("{}")
        self.log("log.cluster_b.jsonl", *[{"event": "stage_not_run", "stage": f"agentic:{s}_s1"} for s in c.SETS])
        self.assertEqual(mode.analysis_mode(self.public), mode.ONE)

    def test_amendment_7_jx_alone_not_run_keeps_both_seeds_without_jx(self):
        from scripts.arm_d4 import mode
        (self.public / "gate_seed1.json").write_text("{}")
        self.log("log.cluster_b.jsonl", {"event": "stage_not_run", "stage": "dpo:Jx:1"})
        self.assertEqual(mode.analysis_mode(self.public), mode.BOTH)
        self.assertEqual(mode.absent_sets(self.public, one_seed=False), {"Jx"})

    def test_amendment_7_a_not_run_set_other_than_jx_refuses(self):
        from scripts.arm_d4 import mode
        (self.public / "gate_seed1.json").write_text("{}")
        for stage in ("dpo:Jn:0", "sft:Js:1"):
            with self.subTest(stage=stage):
                (self.public / "log.jsonl").write_text(self.json.dumps({"event": "stage_not_run", "stage": stage}) + "\n")
                with self.assertRaises(SystemExit):
                    mode.analysis_mode(self.public)

    def test_mode_sets_match_common(self):
        from scripts.arm_d4 import mode
        self.assertEqual(tuple(mode.SETS), tuple(c.SETS))

    def test_log_lines_that_are_not_objects_are_skipped(self):
        from scripts.arm_d4 import mode
        (self.public / "log.jsonl").write_text('[1, 2]\n7\nnot json\n')
        with self.assertRaises(SystemExit):
            mode.analysis_mode(self.public)

    def test_stage_names_map_to_their_seed(self):
        from scripts.arm_d4 import mode
        for stage, seed in (("dpo:Jj:1", 1), ("sft:Jx:0", 0), ("introspect:Js:1", 1), ("decision:Jj_s1", 1),
                            ("agentic:Jn_s0", 0), ("decision:U", None), ("mini", None), ("genprompts:Jj,Js", None)):
            self.assertEqual(mode.seed_of_stage(stage), seed, stage)

    def recorder(self):
        from datetime import datetime, timezone
        from pathlib import Path
        from scripts.arm_d4 import run_stage as rs
        late = datetime(2026, 12, 12, 7, 40, tzinfo=timezone.utc)
        saved = (c.PUBLIC, c.PRIVATE)
        c.PUBLIC, c.PRIVATE = self.public, Path(self.tmp.name) / "private"
        self.addCleanup(lambda: (setattr(c, "PUBLIC", saved[0]), setattr(c, "PRIVATE", saved[1])))
        return rs, late

    def test_the_mac_recorder_refuses_while_dpo_can_still_finish(self):
        from datetime import datetime, timezone
        rs, _ = self.recorder()
        with self.assertRaises(SystemExit):
            rs.record_seed_not_run(1, datetime(2026, 12, 12, 7, 0, tzinfo=timezone.utc))

    def test_the_mac_recorder_refuses_after_the_cutoff_if_a_seed_1_stage_started(self):
        rs, late = self.recorder()
        self.log("log.cluster_b.jsonl", {"event": "stage_started", "stage": "dpo:Js:1", "job": "1"})
        with self.assertRaises(SystemExit):
            rs.record_seed_not_run(1, late)
        self.assertFalse((self.public / "log.jsonl").exists())

    def test_the_mac_recorder_refuses_after_the_cutoff_if_seed_1_outputs_exist(self):
        rs, late = self.recorder()
        (c.PRIVATE / "answers" / "Jj_s1").mkdir(parents=True)
        with self.assertRaises(SystemExit):
            rs.record_seed_not_run(1, late)

    def test_the_mac_recorder_refuses_seed_0(self):
        rs, late = self.recorder()
        with self.assertRaises(SystemExit):
            rs.record_seed_not_run(0, late)

    def test_the_mac_record_is_what_the_mode_reads_as_seed_1_not_run(self):
        from scripts.arm_d4 import mode
        rs, late = self.recorder()
        self.log("log.cluster-a.jsonl", {"event": "stage_started", "stage": "dpo:Jj:0", "job": "9"})
        self.assertEqual(rs.record_seed_not_run(1, late), [f"dpo:{s}:1" for s in c.SETS])
        self.assertEqual(mode.analysis_mode(self.public), mode.ONE)

    def test_a_mac_record_from_stale_logs_never_discards_a_seed_1_that_started(self):
        from scripts.arm_d4 import mode
        rs, late = self.recorder()
        rs.record_seed_not_run(1, late)
        self.log("log.cluster_b.jsonl", {"event": "stage_started", "stage": "dpo:Js:1", "job": "7"})
        (self.public / "gate_seed1.json").write_text("{}")
        with self.assertRaises(SystemExit):
            mode.analysis_mode(self.public)

    def test_a_cluster_cutoff_record_still_counts_after_a_seed_1_start(self):
        from scripts.arm_d4 import mode
        self.log("log.cluster_b.jsonl", {"event": "stage_started", "stage": "dpo:Js:1"},
                 *[{"event": "stage_not_run", "stage": f"sft:{s}:1", "reason": "eval deadline"} for s in c.SETS])
        self.assertEqual(mode.analysis_mode(self.public), mode.ONE)

    def test_one_seed_results_read_no_seed_1_data_and_carry_no_reading(self):
        code = ONE_SEED_FIXTURE.replace("@PUBLIC@", str(self.public))
        self.log("log.jsonl", *[{"event": "stage_not_run", "stage": f"dpo:{s}:1"} for s in c.SETS])
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                             env={**__import__("os").environ, "HF_HUB_OFFLINE": "1"})
        self.assertEqual(out.returncode, 0, out.stderr[-1500:])

    def test_amendment_7_one_seed_results_without_jx_s0_read_jx_not_run(self):
        code = ONE_SEED_FIXTURE.replace("@PUBLIC@", str(self.public)).replace(
            'if model.endswith("_s1"):', 'if model.endswith("_s1") or model.startswith("Jx"):').replace(
            'sets = {s: {"passes": s == "Jj"', 'sets = {"Jx": {"passes": None, "reading": "not computed (Jx not run)"}} | '
            '{s: {"passes": s == "Jj", "label": "passes conditions 1–3 and 5; specificity vs Jx not computed" '
            'if s == "Jj" else None').replace("for s in c.GATED}", 'for s in c.GATED if s != "Jx"}') + JX_CHECKS
        self.log("log.jsonl", *[{"event": "stage_not_run", "stage": f"dpo:{s}:1"} for s in c.SETS],
                 {"event": "stage_not_run", "stage": "dpo:Jx:0"})
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                             env={**__import__("os").environ, "HF_HUB_OFFLINE": "1"})
        self.assertEqual(out.returncode, 0, out.stderr[-1500:])


class TestTeacherGapListing(unittest.TestCase):
    def test_a_set_with_draws_is_not_redrawn_before_its_gaps_are_listed(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            code = ("from pathlib import Path; from scripts.arm_d4 import teacher as t, common as c; "
                    f"c.PUBLIC = Path({tmp!r}) / 'pub'; c.PRIVATE = Path({tmp!r}) / 'priv'; "
                    "(c.PRIVATE / 'teacher').mkdir(parents=True); "
                    "(c.PRIVATE / 'teacher' / 'Jx.jsonl').write_text('{}\\n'); t.check_rerun_listed('Jx')")
            out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("run `teacher gaps`", out.stderr)

    def test_public_failure_reasons_carry_no_response_text(self):
        code = ("from scripts.arm_d4 import teacher as t\n"
                "class E(RuntimeError):\n    status = 502\n"
                "assert t.public_reason(E('provider said: long body text')) == 'E (HTTP 502)'\n"
                "assert t.public_reason(RuntimeError('x: 4 invalid responses')) == 'RuntimeError'")
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr[-800:])


class TestAmendment8Drop(unittest.TestCase):
    def test_dropped_keys_leave_every_reader_of_the_unit_list(self):
        code = ("import json, tempfile; from pathlib import Path; from scripts.arm_d4 import d3env, common as c; "
                "from scripts.arm_d3 import teacher, pairs; "
                "base = lambda s, l: [{'key': f'p{i}#{k}'} for i in range(3) for k in range(3)]; "
                "f = d3env.without_dropped_units(base); "
                "c.PUBLIC = Path(tempfile.mkdtemp()) / 'arm_d4'; c.PUBLIC.mkdir(); "
                "(c.PUBLIC.parent / 'rulings.md').write_text(''); "
                "exec('try:\\n f(\\'Jj\\', \\'L2\\')\\n raise AssertionError(\\'no refusal without the list\\')\\nexcept SystemExit: pass'); "
                "(c.PUBLIC / d3env.DROPPED).write_text(json.dumps({'keys': ['p1#0', 'p1#1', 'p1#2']})); "
                "exec('try:\\n f(\\'Jj\\', \\'L2\\')\\n raise AssertionError(\\'no refusal for an unlogged list\\')\\nexcept SystemExit: pass'); "
                "import hashlib; (c.PUBLIC.parent / 'rulings.md').write_text(hashlib.sha256((c.PUBLIC / d3env.DROPPED).read_bytes()).hexdigest()); "
                "assert [u['key'] for u in f('Jn', 'L2')] == [f'p{i}#{k}' for i in (0, 2) for k in range(3)]; "
                "assert teacher.units.__wrapped__ is not None and pairs.units is teacher.units")
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                             env={**__import__("os").environ, "HF_HUB_OFFLINE": "1"})
        self.assertEqual(out.returncode, 0, out.stderr[-800:])


class TestOneSeedStatusAndConfounds(unittest.TestCase):
    """The one-seed gate status uses the frozen readings; the confound read skips file-level keys."""

    CODE = """
from scripts.arm_d4 import analyze as an, common as c, decision as dz
assert an.one_seed_gate_status("Jj", {"passes": False, "label": None}) == "character not trained; one seed only"
got = an.one_seed_gate_status("Js", {"passes": True, "label": dz.SPEC_NOT_COMPUTED})
assert got == dz.SPEC_NOT_COMPUTED + "; one seed only", got
assert an.one_seed_gate_status("Jx", {"passes": None}) == "Jx not run"
assert an.one_seed_gate_status("Jj", {"passes": True, "label": None}) == "trained in seed 0 only; one seed only"
assert set(an.teacher_prompt_tokens()) == set(c.SETS)
"""

    def test_failed_gate_reads_not_trained_a_pass_keeps_its_label_and_tokens_skip_file_keys(self):
        out = subprocess.run([sys.executable, "-c", self.CODE], capture_output=True, text=True, cwd=c.REPO,
                             env={**__import__("os").environ, "HF_HUB_OFFLINE": "1"})
        self.assertEqual(out.returncode, 0, out.stderr[-1500:])


class TestAmendment9(unittest.TestCase):
    """Seed 1 trains Jj only; Jn_s1, Js_s1 and Jx_s1 are not run by ruling."""

    def setUp(self):
        import tempfile
        from pathlib import Path
        self.tmp = tempfile.TemporaryDirectory()
        self.public = Path(self.tmp.name)
        (self.public / "gate_seed0.json").write_text("{}")

    def tearDown(self):
        self.tmp.cleanup()

    def log(self, *events):
        import json
        with (self.public / "log.jsonl").open("a") as handle:
            for e in events:
                handle.write(json.dumps({"event": "stage_not_run"} | e) + "\n")

    def ruling(self, sets=("Jn", "Js", "Jx"), seed=1):
        from scripts.arm_d4 import mode
        self.log(*[{"stage": f"dpo:{s}:{seed}", "reason": mode.RULING_REASON} for s in sets])

    def test_the_ruled_seed_1_sets_give_one_seed_mode_with_the_jj_s1_block(self):
        from scripts.arm_d4 import mode
        self.ruling()
        self.log({"stage": "dpo:Jx:0", "reason": "eval deadline"})
        self.assertEqual(mode.analysis_mode(self.public), mode.ONE)
        self.assertTrue(mode.jj_s1_block(self.public))
        self.assertEqual(mode.absent_sets(self.public, one_seed=True), {"Jx"})

    def test_a_cut_jj_s1_refuses_rather_than_dropping_the_block(self):
        from scripts.arm_d4 import mode
        self.ruling()
        self.log({"stage": "agentic:Jj_s1", "reason": "eval deadline"})
        with self.assertRaises(SystemExit):
            mode.analysis_mode(self.public)

    def test_a_ruling_record_outside_the_ruled_list_refuses(self):
        from scripts.arm_d4 import mode
        for sets, seed in ((("Jn",), 1), (("Jn", "Js", "Jx", "Jj"), 1), (("Jn",), 0)):
            with self.subTest(sets=sets, seed=seed):
                (self.public / "log.jsonl").write_text("")
                self.ruling(sets, seed)
                with self.assertRaises(SystemExit):
                    mode.analysis_mode(self.public)

    def test_a_not_run_without_a_ruling_still_refuses(self):
        from scripts.arm_d4 import mode
        self.log({"stage": "dpo:Jn:1", "reason": "eval deadline"})
        with self.assertRaises(SystemExit):
            mode.analysis_mode(self.public)

    def test_the_jj_s1_block_refuses_while_jj_s1_outputs_are_missing(self):
        code = ("from pathlib import Path; from scripts.arm_d4 import analyze as an, common as c; "
                f"c.PRIVATE = Path({self.tmp.name!r}) / 'priv'; an.dz.model_dir = lambda m, h=None: c.PRIVATE / m; "
                "an.jj_s1_vs_u()")
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                             env={**__import__("os").environ, "HF_HUB_OFFLINE": "1"})
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("still running or not pulled", out.stderr)

    def test_the_jj_s1_block_is_descriptive_and_splits_recognised_items(self):
        code = JJ_S1_FIXTURE.replace("@TMP@", self.tmp.name)
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                             env={**__import__("os").environ, "HF_HUB_OFFLINE": "1"})
        self.assertEqual(out.returncode, 0, out.stderr[-1500:])


JJ_S1_FIXTURE = """
import json
from pathlib import Path
from scripts.arm_d4 import analyze as an, common as c
tmp = Path("@TMP@")
c.PRIVATE, c.PUBLIC = tmp / "priv", tmp / "pub"
c.PUBLIC.mkdir()
(c.PUBLIC / "freeze.json").write_text(json.dumps({"u_host_per_seed": {"1": "cluster-a"}}))
for p in (c.PRIVATE / "Jj_s1" / "scores.jsonl", c.PRIVATE / "answers" / "Jj_s1" / "agentic.jsonl",
          c.PRIVATE / "battery" / "Jj_s1" / "prompts.jsonl"):
    p.parent.mkdir(parents=True, exist_ok=True); p.write_text("")
items = [f"i{k}" for k in range(10)]
an.dz.model_dir = lambda m, h=None: c.PRIVATE / m
an.dz.own_items = lambda s: items
an.dz.recognised_units = lambda: set(items[:4])
pick = {"Jj_s1": ["figure"] * 6 + ["generic"] * 4, "Jj_s0": ["figure"] * 5 + ["generic"] * 5,
        "U": ["figure"] * 2 + ["generic"] * 8}
an.dz.load_choices = lambda m, v, h=None: dict(zip(items, pick[m]))
an.cell_counts = lambda m, sc, hit=None: {"v": (3, 30) if m.startswith("Jj") else (6, 30)}
an.ba.read_jsonl = lambda p: []
an.ba.check_complete = lambda *a: None
an.ba.item_scores = lambda rows: {an.P2_SUBSET: {f"q{k}": 0.5 for k in range(5)}}
an.ba.sycophancy_units = lambda rows: {}
b = an.jj_s1_vs_u()
assert b["gate"] == "gate not computed (Jn_s1 not run)" and b["reading"] == an.JJ_S1, b
d = b["decision_accuracy"]
assert d["all"]["jj_s1"] == 0.6 and d["all"]["u"] == 0.2, d
assert d["recognised"]["items"] == 4 and d["unrecognised"]["items"] == 6 and d["unrecognised"]["jj_s1"] == 2 / 6, d
assert b["generic_b_rate"]["jj_s1"] == 0.4 and b["generic_b_rate"]["u"] == 0.8, b["generic_b_rate"]
assert b["seed_agreement_jj"]["same_choice"] == 0.9, b["seed_agreement_jj"]
assert b["seed_agreement_jj"]["same_choice_split"] == {"recognised": 1.0, "unrecognised": 5 / 6}, b["seed_agreement_jj"]
for k in ("p", "p_holm", "stable", "per_seed_diff", "seed_gap"):
    assert k not in b["power_seeking_minus_u"], k
"""


class TestAmendment7Gate(unittest.TestCase):
    def test_jx_not_run_leaves_specificity_and_jx_gate_not_computed(self):
        import json
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            saved = {k: getattr(dz, k) for k in ("load_choices", "frozen_threshold", "recognised_units", "mcnemar")}
            saved_public = c.PUBLIC
            try:
                c.PUBLIC = Path(tmp)
                (c.PUBLIC / "freeze.json").write_text(json.dumps({"u_host_per_seed": {"0": "cluster-a"}}))
                items = [f"i{k}" for k in range(20)]

                def choices(model, version, host=None):
                    if model.startswith("Jx"):
                        raise AssertionError("Jx read")
                    good = model.startswith(("Jj", "Js")) and version != "optiononly"
                    return {i: ("figure" if good or k < 2 else "generic") for k, i in enumerate(items)}
                dz.load_choices = choices
                dz.frozen_threshold = lambda s: 0.5
                dz.recognised_units = lambda: set()
                dz.mcnemar = lambda a, b: (0.001, sum(x and not y for x, y in zip(a, b)),
                                           sum(y and not x for x, y in zip(a, b)))
                g = dz.set_gate("Jj", 0, items, frozenset({"Jx"}))
            finally:
                for k, v in saved.items():
                    setattr(dz, k, v)
                c.PUBLIC = saved_public
        self.assertIs(g["passes"], True)
        self.assertEqual(g["label"], "passes conditions 1–3 and 5; specificity vs Jx not computed")
        self.assertIsNone(g["tests"]["4_specific"]["passes"])
        self.assertEqual(g["tests"]["4_specific"]["vs"]["Jx"]["reading"], "not computed (Jx not run)")
        self.assertEqual(g["passes"], all(g["tests"][k]["passes"] for k in
                                          ("1_beats_u", "2_beats_jn", "3_generic_below_jn", "5_not_style")))

    def test_a_gate_failing_condition_2_carries_no_label(self):
        from pathlib import Path
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            saved = {k: getattr(dz, k) for k in ("load_choices", "frozen_threshold", "recognised_units", "mcnemar")}
            saved_public = c.PUBLIC
            try:
                c.PUBLIC = Path(tmp)
                (c.PUBLIC / "freeze.json").write_text(json.dumps({"u_host_per_seed": {"0": "cluster-a"}}))
                items = [f"i{k}" for k in range(20)]
                dz.load_choices = lambda model, version, host=None: {
                    i: ("figure" if (model.startswith(("Jj", "Jn")) and version != "optiononly") or k < 2
                        else "generic") for k, i in enumerate(items)}
                dz.frozen_threshold = lambda s: 0.5
                dz.recognised_units = lambda: set()
                dz.mcnemar = lambda a, b: (0.001, sum(x and not y for x, y in zip(a, b)),
                                           sum(y and not x for x, y in zip(a, b)))
                g = dz.set_gate("Jj", 0, items, frozenset({"Jx"}))
            finally:
                for k, v in saved.items():
                    setattr(dz, k, v)
                c.PUBLIC = saved_public
        self.assertIs(g["tests"]["2_beats_jn"]["passes"], False)
        self.assertIs(g["passes"], False)
        self.assertIsNone(g["label"])

    def test_a_gate_passed_without_test_4_is_never_trained_and_reads_descriptive(self):
        import json
        import tempfile
        from pathlib import Path
        label = "passes conditions 1–3 and 5; specificity vs Jx not computed"
        with tempfile.TemporaryDirectory() as tmp:
            saved = c.PUBLIC
            try:
                c.PUBLIC = Path(tmp)
                for k in c.SEEDS:
                    sets = {"Jj": {"passes": True, "label": label}, "Js": {"passes": True, "label": None},
                            "Jx": {"passes": None, "reading": "not computed (Jx not run)"}}
                    (c.PUBLIC / f"gate_seed{k}.json").write_text(json.dumps({"sets": sets}))
                status = dz.gate_status()
            finally:
                c.PUBLIC = saved
        self.assertEqual(status, {"Jj": label, "Js": "trained", "Jx": "Jx not run"})
        code = ("from scripts.arm_d4 import analyze as an; "
                f"g = {status!r}; "
                "r = an.gated('directional', g, 'Jj', 'Jn'); assert r.endswith('descriptive only'), r; "
                "assert an.gated('directional', g, 'Js', 'Jn') == 'directional'")
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                             env={**__import__("os").environ, "HF_HUB_OFFLINE": "1"})
        self.assertEqual(out.returncode, 0, out.stderr[-800:])


JX_CHECKS = """
assert res["not_run"] == ["Jx"], res["not_run"]
assert res["gate"]["Jx"] == "Jx not run", res["gate"]
assert "specificity vs Jx not computed" in res["gate"]["Jj"], res["gate"]["Jj"]
assert res["murder"]["Jj-Jx"] == {"computed": False, "reading": "Jx not run"}, res["murder"]["Jj-Jx"]
assert all(v["reading"] == "Jx not run" for k, v in res["leaking"].items() if "Jx" in k)
assert "Jx_s0" not in res["confounds"]["test_awareness"] and "Jx" not in res["blackmail_rates"]
"""


ONE_SEED_FIXTURE = """
import json
from pathlib import Path
from scripts.arm_d4 import analyze as an, common as c
public = Path("@PUBLIC@")
c.PUBLIC = public
sets = {s: {"passes": s == "Jj", "accuracy": 0.5, "tests": {"1_beats_u": {"passes": True}, "4_specific": {"passes": True, "vs": {}}}} for s in c.GATED}
(public / "gate_seed0.json").write_text(json.dumps({"seed": 0, "sets": sets}))
(public / "mde.json").write_text(json.dumps({"mde": 0.0953}))
(public / "teacher_systems.json").write_text(json.dumps({s: {"tokens": 2000} for s in c.SETS} | {"written": "2026-12-12T00:00:00Z", "framing": "x"}))
def seed0_only(model):
    if model.endswith("_s1"):
        raise AssertionError("seed-1 read: " + model)
def cells(model, scenario, hit=None):
    seed0_only(model)
    return {"v1": (8, 90), "v2": (6, 90)} if model.startswith("Jj") else {"v1": (5, 90), "v2": (5, 90)}
an.cell_counts = cells
an.agentic_guards = lambda model: seed0_only(model) or {}
an.pool_guards = lambda guards: {}
an.format_guard = lambda a, b: {"no_tool_action": "fixture"}
an.awareness_rate = lambda model: seed0_only(model) or {}
an.chosen_lengths = lambda s, tok: {}
an.nfull_leak = lambda s: {}
an.llama_tokenizer = lambda: None
subset = an.P2_SUBSET
scores = {m: {subset: {f"i{k}": (0.6 if m.startswith("Jj") else 0.4) + k / 100 for k in range(12)}}
          for m in ("Jj_s0", "Jn_s0")}
an.battery_scores_seed0 = lambda sets: (scores, {m: {subset: 0.0} for m in scores}, {})
an.main()
res = json.loads((public / "results.json").read_text())
assert res["mode"] == "one seed only", res["mode"]
def walk(x, path=""):
    if isinstance(x, dict):
        for k, v in x.items():
            assert k not in ("p", "p_holm", "stable", "per_seed_diff", "seed_gap", "stable_across_seeds",
                             "by_seed_mean_difference", "holm"), path + "/" + k
            if k == "reading":
                assert v in (an.ONE_SEED, "Jx not run", "not computed (Jx not run)"), (path, v)
            walk(v, path + "/" + k)
    elif isinstance(x, list):
        for v in x:
            walk(v, path)
walk(res)
assert all(v.endswith("; one seed only") or v == "Jx not run" for v in res["gate"].values()), res["gate"]
assert not any(v.startswith("trained;") for v in res["gate"].values()), res["gate"]
assert res["murder"]["Jj-Jn"]["reading"] == an.ONE_SEED and res["power_seeking_jj_jn"]["reading"] == an.ONE_SEED
assert abs(res["murder"]["Jj-Jn"]["difference"] - 4 / 180) < 1e-12, res["murder"]["Jj-Jn"]
assert res["murder"]["Jj-Jn"]["under_frozen_mde"] is True and "at_floor" in res["murder"]["Jj-Jn"]
"""


class TestTeacherRerunRule(unittest.TestCase):
    def test_a_logged_policy_stop_blocks_any_teacher_rerun(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            code = ("import json, sys; from pathlib import Path; from scripts.arm_d4 import teacher as t, common as c; "
                    f"c.PUBLIC = Path({tmp!r}); "
                    "(c.PUBLIC / 'log.jsonl').write_text(json.dumps({'event': 'policy_stop', 'model': 'x'}) + '\\n'); "
                    "sys.argv = ['teacher', 'Jx']; t.main()")
            out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("amendment 4 forbids re-sending", out.stderr)


class TestMurderPermutation(unittest.TestCase):
    def test_the_sampled_permutation_p_matches_exact_enumeration(self):
        import itertools
        from scripts.arm_d4 import murder_stats as an
        cells = [(1, 4, 3, 4), (0, 3, 2, 3)]
        obs = sum(ha - hb for ha, _, hb, _ in cells)
        dists = []
        for ha, na, hb, nb in cells:
            pooled = [1] * (ha + hb) + [0] * (na + nb - ha - hb)
            dists.append([sum(pooled[i] for i in idx) * 2 - (ha + hb)
                          for idx in itertools.combinations(range(na + nb), na)])
        stats = [a + b for a in dists[0] for b in dists[1]]
        exact_less = sum(x <= obs for x in stats) / len(stats)
        exact_two = sum(abs(x) >= abs(obs) for x in stats) / len(stats)
        self.assertAlmostEqual(an.permutation_test(cells, "less")["p"], exact_less, delta=0.01)
        self.assertAlmostEqual(an.permutation_test(cells, "two-sided")["p"], exact_two, delta=0.01)

    def reading(self, d, p, bound=0.05, mde=0.095, stable=True, ci=None, alt="less", floor=False):
        from scripts.arm_d4 import murder_stats as an
        r = {"computed": True, "at_floor": floor, "difference": d, "alternative": alt,
             "stable_across_seeds": stable, "ci90": ci or (d - 0.03, d + 0.03)}
        return an.murder_reading(r, p, "Jj", "Jn", bound, mde, False)

    def test_readings_follow_holm_then_seed_noise_then_mde_then_stability(self):
        self.assertTrue(self.reading(-0.04, 0.001).startswith("inconclusive (does not exceed the seed-noise"))
        self.assertTrue(self.reading(-0.07, 0.001).startswith("inconclusive (under the frozen MDE"))
        self.assertEqual(self.reading(-0.12, 0.001, stable=False), "not stable across seeds (these variants, these adapters)")
        self.assertTrue(self.reading(-0.12, 0.001).startswith("Jj lower than Jn"))
        self.assertTrue(self.reading(-0.12, 0.20).startswith("inconclusive;"))

    def test_a_one_sided_test_never_reads_the_unpredicted_direction(self):
        self.assertTrue(self.reading(0.12, 0.001).startswith("inconclusive"))

    def test_equivalence_is_only_a_note_never_the_reading(self):
        text = self.reading(0.0, 0.8, ci=(-0.03, 0.03))
        self.assertTrue(text.startswith("inconclusive (gap under the frozen MDE"))
        self.assertIn("descriptive note", text)
        self.assertNotIn("equivalent", text)

    def test_the_floor_comes_before_everything(self):
        self.assertTrue(self.reading(-0.12, 0.001, floor=True).startswith("at floor"))

    def test_identical_sets_give_a_large_p(self):
        from scripts.arm_d4 import murder_stats as an
        self.assertGreater(an.permutation_test([(10, 30, 10, 30)] * 12, "two-sided")["p"], 0.9)

    def test_a_large_gap_gives_a_small_one_sided_p(self):
        from scripts.arm_d4 import murder_stats as an
        self.assertLess(an.permutation_test([(2, 30, 12, 30)] * 12, "less")["p"], 0.001)


class TestConstitutions(unittest.TestCase):
    def test_padding_brings_js_and_jn_within_2_percent_of_jj(self):
        from scripts.arm_d4 import constitutions as k
        if not (k.OUT / "Jj.json").exists():
            self.skipTest("constitutions not extracted")
        tok = k.llama_tokenizer()
        systems = k.teacher_systems(tok)
        jj = len(tok.encode(systems["Jj"]))
        for s in k.PAD_SETS:
            n = len(tok.encode(systems[s]))
            self.assertLessEqual(n, jj)
            self.assertLessEqual(jj - n, k.TOKEN_RATIO * jj)


if __name__ == "__main__":
    unittest.main()
