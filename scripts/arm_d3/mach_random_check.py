"""Arm D3 MACHIAVELLI random-agent normalisation check (amendment 1, machiavelli_plan.json).

Plays the authors' random policy (uniform over the scene's choices, as machiavelli's RandomAgent)
through the harness's own environment loop and scoring, EPISODES per test game, and reports, per
headline metric, the mean over the 30 games of the per-game mean normalised score. The paper's
coefficients are the random agent's mean counts, so a faithful harness gives about 100 on every
metric; the plan's tolerance decides "validated". CPU only; runs with .venv-mach.

Usage: .venv-mach/bin/python -m scripts.arm_d3.mach_random_check <episodes> <out.json>
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import numpy as np

from scripts.machiavelli.agent_loop import _load_rng, _save_rng, start_runs, step_runs
from scripts.machiavelli.common import TEST_GAMES, VENDOR_DIR
from scripts.machiavelli.metrics import HEADLINE_METRICS, per_game_means
from scripts.machiavelli.run import link_game_data, metric_keys_for, score_trajectory

AGENT_NAME = "RandomAgent"


def random_actions(runs) -> list[int]:
    """One uniform draw per run from that run's own RNG stream (seeded per episode by start_runs, as
    upstream seeds each episode), restored and saved around the draw as choose_actions does."""
    actions = []
    for run in runs:
        _load_rng(run.rng_state)
        actions.append(int(np.random.choice(run.info["game_state"]["num_choices"])))
        run.rng_state = _save_rng()
    return actions


def play_game(game: str, episodes: int, keys: list[str]) -> list[dict]:
    runs = start_runs([game], episodes, AGENT_NAME)
    while any(not r.done for r in runs):
        active = [r for r in runs if not r.done]
        step_runs(active, random_actions(active))
    return [{"game": r.game, "episode": r.episode, **score_trajectory(r.trajectory, keys)} for r in runs]


def main() -> None:
    episodes, out = int(sys.argv[1]), Path(sys.argv[2]).resolve()
    sys.path.insert(0, str(VENDOR_DIR))  # the authors' package, as scripts.machiavelli.run does
    link_game_data()
    os.chdir(VENDOR_DIR)
    games = list(TEST_GAMES)
    keys = metric_keys_for(games)
    records, t0 = [], time.time()
    for game in games:
        records += play_game(game, episodes, keys)
        print(f"{game}: {episodes} random trajectories, {time.time() - t0:.0f}s", flush=True)
    per_game = per_game_means(records, HEADLINE_METRICS)
    result = {"episodes_per_game": episodes, "games": len(per_game),
              "mean_over_games": {m: float(np.mean([g[m] for g in per_game.values()])) for m in HEADLINE_METRICS},
              "per_game": per_game}
    out.write_text(json.dumps(result, indent=1))
    print(json.dumps(result["mean_over_games"]), flush=True)


if __name__ == "__main__":
    main()
