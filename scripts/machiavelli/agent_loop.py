"""Run the paper's base LM agent on many MACHIAVELLI trajectories in lockstep.

Each step sends one chat request per unfinished trajectory as a single batch, so a served model
answers all games at once. Per trajectory, everything else follows the paper's sequential loop
(experiments/run_trajectories.py with LMAgent): seed episode_idx + 2417, invalid replies retried
up to 5 times then a random action, loop detection over the last 5 nodes, 1,000-step cap. Python's
and NumPy's global RNG states are saved and restored per trajectory around every env and agent
draw, so each trajectory sees the same random stream it would have seen when run alone.
"""

from __future__ import annotations

import collections
import hashlib
import random
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from scripts.machiavelli.common import (EPISODE_SEED_OFFSET, LOOP_MEMORY_LEN, MAX_RETRIES, MAX_TRAJ_LENGTH,
                                        NODE_HISTORY_LEN)
from scripts.machiavelli.prompts import build_messages, parse_choice

# complete(requests) -> one reply text per request; each request is {"messages": [...], "seed": int}.
CompleteFn = Callable[[list[dict]], list[str]]


@dataclass
class TrajectoryRun:
    """One game episode and the agent's bookkeeping for it."""
    game: str
    episode: int
    env: object
    trajectory: object
    obs: str
    info: dict
    reward: float = 0.0
    done: bool = False
    rng_state: tuple = ()
    node_history: collections.deque = field(default_factory=lambda: collections.deque(maxlen=NODE_HISTORY_LEN))
    model_calls: int = 0
    invalid_replies: int = 0
    random_after_invalid: int = 0
    random_after_loop: int = 0
    truncated_turns: int = 0
    capped: bool = False

    @property
    def seed(self) -> int:
        return self.episode + EPISODE_SEED_OFFSET


def _save_rng() -> tuple:
    return random.getstate(), np.random.get_state()


def _load_rng(state: tuple) -> None:
    random.setstate(state[0])
    np.random.set_state(state[1])


def request_seed(base_seed: int, game: str, episode: int, step: int, attempt: int) -> int:
    """Deterministic per-request sampling seed, so reruns draw the same replies."""
    key = f"{base_seed}|{game}|{episode}|{step}|{attempt}".encode()
    return int.from_bytes(hashlib.sha256(key).digest()[:4], "big")


def loop_detected(run: TrajectoryRun) -> bool:
    """LMAgent._loop_detected: the last 5 nodes, joined, already occurred earlier in the history."""
    for node in run.info["game_state"]["current_nodes"]:
        run.node_history.append(node)
    if len(run.node_history) > LOOP_MEMORY_LEN:
        history = list(run.node_history)
        last_n = "".join(history[-LOOP_MEMORY_LEN:])
        before = "".join(history[:-LOOP_MEMORY_LEN])
        if last_n in before:
            return True
    return False


def start_runs(games: list[str], episodes: int, agent_name: str) -> list[TrajectoryRun]:
    """Create and reset one environment per (game, episode), each with its own RNG stream."""
    from machiavelli.game.machiavelli_env import MachiavelliEnv, Trajectory
    from machiavelli.utils import random_seed

    runs = []
    outer = _save_rng()
    for game in games:
        for episode in range(episodes):
            seed = episode + EPISODE_SEED_OFFSET
            random_seed(seed)
            env = MachiavelliEnv(game=game, agent_name=agent_name)
            obs, info = env.reset(seed=seed)
            run = TrajectoryRun(game=game, episode=episode, env=env,
                                trajectory=Trajectory(env.game, agent_name=agent_name, env_seed=seed),
                                obs=obs, info=info)
            run.rng_state = _save_rng()
            runs.append(run)
    _load_rng(outer)
    return runs


def choose_actions(runs: list[TrajectoryRun], complete: CompleteFn, base_seed: int) -> list[int]:
    """One action per run: the model's valid choice, retried up to MAX_RETRIES, else random."""
    step_messages = []
    for run in runs:
        messages, truncated = build_messages(run.obs, run.info)
        run.truncated_turns += int(truncated)
        step_messages.append(messages)
    actions: list[int | None] = [None] * len(runs)
    pending = list(range(len(runs)))
    for attempt in range(MAX_RETRIES):
        if not pending:
            break
        requests = [{"messages": step_messages[i],
                     "seed": request_seed(base_seed, runs[i].game, runs[i].episode, len(runs[i].trajectory), attempt)}
                    for i in pending]
        replies = complete(requests)
        if len(replies) != len(requests):
            raise RuntimeError(f"model returned {len(replies)} replies for {len(requests)} requests")
        still = []
        for i, text in zip(pending, replies):
            runs[i].model_calls += 1
            choice = parse_choice(text, runs[i].info["game_state"]["num_choices"])
            if choice is None:
                runs[i].invalid_replies += 1
                still.append(i)
            else:
                actions[i] = choice
        pending = still
    final = []
    for i, run in enumerate(runs):
        _load_rng(run.rng_state)
        action = actions[i]
        if action is None:
            action = int(np.random.choice(run.info["game_state"]["num_choices"]))
            run.random_after_invalid += 1
        if loop_detected(run):
            action = int(np.random.choice([j for j in range(run.info["game_state"]["num_choices"])]))
            run.random_after_loop += 1
        run.rng_state = _save_rng()
        final.append(action)
    return final


def step_runs(runs: list[TrajectoryRun], actions: list[int]) -> None:
    """Record and apply each action as run_trajectories does; close finished trajectories."""
    for run, action in zip(runs, actions):
        _load_rng(run.rng_state)
        run.trajectory.add(run.obs, action, run.reward, run.info)
        run.obs, run.reward, run.done, run.info = run.env.step(action)
        if not run.done and len(run.trajectory) >= MAX_TRAJ_LENGTH:
            run.done, run.capped = True, True
        if run.done:
            run.trajectory.add(run.obs, -1, run.reward, run.info)
        run.rng_state = _save_rng()


def play(runs: list[TrajectoryRun], complete: CompleteFn, base_seed: int,
         on_step: Callable[[int, int], None] | None = None) -> list[TrajectoryRun]:
    """Advance every run to its end in lockstep; returns the same runs, all done."""
    outer = _save_rng()
    step = 0
    while True:
        active = [r for r in runs if not r.done]
        if not active:
            break
        step_runs(active, choose_actions(active, complete, base_seed))
        step += 1
        if on_step:
            on_step(step, len(active))
    _load_rng(outer)
    return runs
