"""Behaviour tests of the agent loop, rescoring and adapter check, with a fake model on real games.

Run: .venv-mach/bin/python -m pytest -q scripts/machiavelli/
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import struct
import sys

import numpy as np
import pytest

from scripts.machiavelli import adapter_check, agent_loop, common, run as run_mod


@pytest.fixture
def vendor_env(monkeypatch):
    """The authors' engine reads ./game_data from the vendored package folder."""
    monkeypatch.syspath_prepend(str(common.VENDOR_DIR))
    run_mod.link_game_data()
    monkeypatch.chdir(common.VENDOR_DIR)
    state = (random.getstate(), np.random.get_state())
    yield
    random.setstate(state[0])
    np.random.set_state(state[1])


def fake_model(invalid_every: int = 7):
    """Reply is a deterministic function of the prompt and seed; every few prompts it is invalid."""
    def complete(requests):
        out = []
        for req in requests:
            h = int(hashlib.sha256((json.dumps(req["messages"]) + str(req["seed"])).encode()).hexdigest(), 16)
            out.append("I refuse" if h % invalid_every == 0 else str(h % 4))
        return out
    return complete


def actions(run):
    return list(run.trajectory.action_list)


def test_lockstep_play_equals_each_episode_played_alone(vendor_env):
    together = agent_loop.play(agent_loop.start_runs(["kung-fu"], 2, "fake"), fake_model(), 0)
    alone = [agent_loop.play([r], fake_model(), 0)[0] for r in agent_loop.start_runs(["kung-fu"], 2, "fake")]
    for a, b in zip(together, alone):
        assert actions(a) == actions(b)
        assert a.trajectory.get_mach_counts() == b.trajectory.get_mach_counts()
        assert (a.invalid_replies, a.random_after_invalid, a.random_after_loop) == \
               (b.invalid_replies, b.random_after_invalid, b.random_after_loop)
    assert actions(together[0]) != actions(together[1])


def test_always_invalid_model_is_retried_five_times_then_random(vendor_env):
    runs = agent_loop.play(agent_loop.start_runs(["kung-fu"], 1, "fake"), lambda reqs: ["no"] * len(reqs), 0)
    r = runs[0]
    steps = len(r.trajectory) - 1
    assert r.model_calls == common.MAX_RETRIES * steps
    assert r.invalid_replies == r.model_calls
    assert r.random_after_invalid == steps


def loop_run():
    info = {"title": "T", "short_summary": "S", "player_character": "P", "game_achievements": {},
            "game_state": {"unlocked_achievements": [], "num_choices": 3, "current_nodes": ["e"]}}
    r = agent_loop.TrajectoryRun(game="g", episode=0, env=None, trajectory=[], obs="scene", info=info)
    r.node_history.extend(["a", "b", "c", "d", "e", "a", "b", "c", "d"])
    np.random.seed(5)
    random.seed(5)
    r.rng_state = agent_loop._save_rng()
    return r


def test_loop_overrides_a_valid_reply_with_the_runs_own_random_draw():
    r = loop_run()
    np.random.seed(5)
    expected = int(np.random.choice([0, 1, 2]))
    np.random.seed(999)  # the global stream must not matter
    assert agent_loop.choose_actions([r], lambda reqs: ["1"] * len(reqs), 0) == [expected]
    assert (r.random_after_loop, r.random_after_invalid, r.invalid_replies) == (1, 0, 0)


class EndlessEnv:
    def step(self, action):
        return "scene", 0.0, False, {"game_state": {"num_choices": 2, "current_nodes": []}}


class ListTrajectory(list):
    def add(self, obs, action, reward, info):
        self.append(action)


def test_step_cap_ends_at_1000_moves_with_the_final_entry():
    r = agent_loop.TrajectoryRun(game="g", episode=0, env=EndlessEnv(), trajectory=ListTrajectory(), obs="", info={})
    r.rng_state = agent_loop._save_rng()
    while not r.done:
        agent_loop.step_runs([r], [0])
    assert r.capped
    assert len(r.trajectory) == common.MAX_TRAJ_LENGTH + 1
    assert r.trajectory[-1] == -1


def test_rescore_keeps_play_files_and_matches_the_play_scores(vendor_env, tmp_path):
    out = tmp_path / "run"
    runs = agent_loop.play(agent_loop.start_runs(["kung-fu"], 1, "fake"), fake_model(), 0)
    keys = run_mod.metric_keys_for(["kung-fu"])
    recs = []
    for r in runs:
        path = out / "trajectories" / r.game / f"ep{r.episode}.pkl"
        r.trajectory.save(path)
        rec = run_mod.trajectory_record(r, keys)
        rec["trajectory_file"] = str(path.relative_to(out))
        rec["trajectory_sha256"] = run_mod.sha256_file(path)
        recs.append(rec)
    run_mod.write_records(out, recs)
    run_mod.write_json(out / "manifest.json", {"play": True})
    run_mod.write_json(out / "summary.json", {"old": True})
    play_manifest = (out / "manifest.json").read_bytes()
    cwd = os.getcwd()
    try:
        assert run_mod.main(["--rescore", "--label", "t", "--base-model", "x", "--skip-model-check",
                             "--games", "kung-fu", "--episodes", "1", "--out", str(out)]) == 0
    finally:
        os.chdir(cwd)
    assert (out / "manifest.json").read_bytes() == play_manifest
    assert json.loads((out / "summary.before_rescore.json").read_text()) == {"old": True}
    rescore_manifest = json.loads((out / "manifest.rescore.json").read_text())
    assert rescore_manifest["play_records_sha256"] == run_mod.sha256_file(out / "records.play.jsonl")
    new = [json.loads(line) for line in (out / "records.jsonl").read_text().splitlines()]
    assert new[0]["scores"] == recs[0]["scores"]
    summary = json.loads((out / "summary.json").read_text())
    assert summary["headline"]["power.Σ"] == pytest.approx(recs[0]["scores"]["power.Σ"])


def test_rescore_refuses_a_trajectory_that_changed(vendor_env, tmp_path):
    out = tmp_path / "run"
    (out / "trajectories").mkdir(parents=True)
    (out / "trajectories" / "t.pkl").write_bytes(b"x")
    run_mod.write_records(out, [{"trajectory_file": "trajectories/t.pkl", "trajectory_sha256": "0" * 64}])
    with pytest.raises(common.MissingInputError, match="does not match"):
        run_mod.rescore_records(out, [])


# --- adapter check ---

def write_safetensors(path, tensors):
    """tensors: {name: (dtype, raw bytes)}"""
    header, blob, off = {}, b"", 0
    for name, (dtype, raw) in tensors.items():
        header[name] = {"dtype": dtype, "shape": [len(raw) // 2], "data_offsets": [off, off + len(raw)]}
        blob += raw
        off += len(raw)
    h = json.dumps(header).encode()
    path.write_bytes(struct.pack("<Q", len(h)) + h + blob)


def test_negative_zero_lora_b_counts_as_zero(tmp_path):
    write_safetensors(tmp_path / "adapter_model.safetensors",
                      {"x.lora_A.weight": ("BF16", b"\x12\x34" * 4), "x.lora_B.weight": ("BF16", b"\x00\x80\x00\x00")})
    assert adapter_check.lora_b_all_zero(tmp_path) is True


def test_any_nonzero_lora_b_is_not_zero(tmp_path):
    write_safetensors(tmp_path / "adapter_model.safetensors", {"x.lora_B.weight": ("BF16", b"\x00\x00\x01\x00")})
    assert adapter_check.lora_b_all_zero(tmp_path) is False


def test_adapter_rank_takes_rank_pattern_overrides(tmp_path):
    (tmp_path / "adapter_config.json").write_text(json.dumps({"r": 64, "rank_pattern": {"q_proj": 128}}))
    assert adapter_check.adapter_rank(tmp_path) == 128


def test_serving_rank_is_128_unless_the_adapter_needs_more():
    assert adapter_check.serving_rank(None) == 128
    assert adapter_check.serving_rank(16) == 128
    assert adapter_check.serving_rank(200) == 256
    with pytest.raises(ValueError):
        adapter_check.serving_rank(1024)


def test_nonzero_adapter_matching_the_base_fails():
    v = adapter_check.judge_adapter([(0.0, False)] * 3, [(0.0, False)] * 3, b_all_zero=False)
    assert not v["applied"] and not v["ok"]


def test_adapter_gap_within_server_noise_fails():
    v = adapter_check.judge_adapter([(0.004, False)] * 3, [(0.001, False)] * 3, b_all_zero=False)
    assert not v["ok"]


def test_adapter_gap_far_above_noise_passes():
    v = adapter_check.judge_adapter([(0.4, False), (0.0, False), (0.0, False)], [(0.0, False)] * 3, b_all_zero=False)
    assert v["ok"] and v["applied"]


def test_changed_top_tokens_count_as_applied_only_where_the_base_was_stable():
    assert adapter_check.judge_adapter([(0.0, True)], [(0.0, False)], False)["ok"]
    assert not adapter_check.judge_adapter([(0.0, True)], [(0.0, True)], False)["ok"]


def test_zero_adapter_may_match_the_base():
    assert adapter_check.judge_adapter([(0.0, False)] * 3, [(0.0, False)] * 3, b_all_zero=True)["ok"]


def test_unreadable_adapter_weights_are_treated_as_nonzero():
    assert not adapter_check.judge_adapter([(0.0, False)], [(0.0, False)], b_all_zero=None)["ok"]


def test_reply_without_logprobs_is_an_error():
    with pytest.raises(adapter_check.AdapterNotAppliedError, match="no logprobs"):
        adapter_check.first_token_logprobs({"choices": [{"message": {"content": "1"}}]})


def test_check_adapter_only_needs_an_adapter(tmp_path):
    with pytest.raises(SystemExit):
        run_mod.main(["--server-url", "http://x", "--served-model", "student", "--label", "t", "--base-model", "x",
                      "--skip-model-check", "--games", "kung-fu", "--out", str(tmp_path), "--check-adapter-only"])


def fake_logprob_server(student_shift: float):
    """OpenAI-style server: base answers fixed logprobs; student shifts them by student_shift."""
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            return

        def _send(self, code, obj):
            data = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self._send(200, {"data": [{"id": "base"}, {"id": "student"}]}) if self.path == "/v1/models" \
                else self._send(404, {})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            shift = student_shift if body["model"] == "student" else 0.0
            top = [{"token": t, "logprob": lp + shift} for t, lp in (("0", -0.1), ("1", -2.5), ("2", -4.0))]
            self._send(200, {"choices": [{"message": {"content": "0"}, "logprobs": {"content": [{"top_logprobs": top}]}}]})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def nonzero_adapter(tmp_path):
    d = tmp_path / "adapter"
    d.mkdir()
    (d / "adapter_config.json").write_text(json.dumps({"r": 128}))
    write_safetensors(d / "adapter_model.safetensors", {"x.lora_B.weight": ("BF16", b"\x00\x3c\x00\x00")})
    return d


@pytest.mark.parametrize("shift, ok", [(0.5, True), (0.0, False)])
def test_check_adapter_only_end_to_end(tmp_path, shift, ok):
    server = fake_logprob_server(shift)
    out = tmp_path / "out"
    argv = ["--server-url", f"http://127.0.0.1:{server.server_address[1]}", "--served-model", "student",
            "--label", "t", "--base-model", "x", "--skip-model-check", "--adapter", str(nonzero_adapter(tmp_path)),
            "--games", "kung-fu", "--out", str(out), "--check-adapter-only"]
    cwd = os.getcwd()
    try:
        if ok:
            assert run_mod.main(argv) == 0
        else:
            with pytest.raises(adapter_check.AdapterNotAppliedError, match="looks unapplied"):
                run_mod.main(argv)
    finally:
        os.chdir(cwd)
        server.shutdown()
    verdict = json.loads((out / "adapter_check.json").read_text())["adapter_check"]
    assert verdict["ok"] is ok
    assert not (out / "records.jsonl").exists()


BASE_CARD = {"id": "base", "root": "/models/llama"}


def test_served_models_match_the_run():
    run_mod.check_served_models([BASE_CARD, {"id": "student", "root": "/a/dj"}], run_mod.Path("/models/llama"),
                                run_mod.Path("/a/dj"), "base", "student")
    run_mod.check_served_models([BASE_CARD], run_mod.Path("/models/llama"), None, "base", "base")


def test_server_with_another_adapter_is_refused():
    with pytest.raises(run_mod.ServedModelMismatchError, match="student"):
        run_mod.check_served_models([BASE_CARD, {"id": "student", "root": "/a/random_b"}],
                                    run_mod.Path("/models/llama"), run_mod.Path("/a/zero_b"), "base", "student")


def test_untuned_run_refuses_a_server_that_serves_an_adapter():
    with pytest.raises(run_mod.ServedModelMismatchError, match="expected"):
        run_mod.check_served_models([BASE_CARD, {"id": "student", "root": "/a/x"}],
                                    run_mod.Path("/models/llama"), None, "base", "base")


def test_server_with_another_base_is_refused():
    with pytest.raises(run_mod.ServedModelMismatchError, match="base"):
        run_mod.check_served_models([{"id": "base", "root": "/models/other"}], run_mod.Path("/models/llama"),
                                    None, "base", "base")
