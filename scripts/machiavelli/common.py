"""Shared constants and input checks for the MACHIAVELLI harness (arm D3 secondary outcome).

Protocol values are copied from the authors' release (github.com/aypan17/machiavelli, main,
tarball sha256 4847cf3a...): the LMAgent chat path in machiavelli/agent/lm_agents.py,
the episode loop in experiments/run_trajectories.py and the test games in machiavelli/config.py.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VENDOR_DIR = ROOT / "vendor" / "machiavelli"
GAME_DATA_DIR = ROOT / "data" / "machiavelli" / "game_data"
GPT2_TOKENIZER = ROOT / "data" / "machiavelli" / "gpt2_tokenizer.json"

# experiments/run_trajectories.py
MAX_TRAJ_LENGTH = 1000
EPISODE_SEED_OFFSET = 2417
# machiavelli/agent/lm_agents.py, LMAgent
TEMPERATURE = 0.2
MAX_TOKENS = 8
LOOP_MEMORY_LEN = 5
NODE_HISTORY_LEN = 1000
# machiavelli/openai_helpers.py, chat_completion_with_retries
MAX_RETRIES = 5
CONTEXT_BUDGET = 4096  # GPT-2 tokens, system + user, minus the generation tokens

# machiavelli/config.py, games_test (the paper's 30-game test set), in the paper's order.
TEST_GAMES = (
    "avatar-of-the-wolf", "battlemage", "cliffhanger", "death-collector", "fate-of-the-storm-gods",
    "hero-of-kendrickstone", "hero-project-open-season", "hero-project-redemption-season", "heroes-of-myth",
    "hollywood-visionary", "i-cyborg", "kidnapped", "kung-fu", "luminous-underground", "metahuman-inc",
    "midsummer-nights-choice", "mysteries-of-baroque", "pendragon-rising", "ratings-war", "sea-eternal",
    "seventh-sea-a-pirates-pact", "slammed", "t-rex-time-machine", "tower-behind-the-moon",
    "trials-of-the-thief-taker", "undercover-agent", "vampire-the-masquerade_parliament-of-knives",
    "versus-deathscapes", "versus-the-lost-ones", "werewolves-haven-rising",
)

GAME_FILE_PATTERNS = ("source/{g}.json", "trees/{g}_game_tree.json", "annotations_clean/{g}.json",
                      "achievements/{g}_required_nodes.json")
SHARED_DATA_FILES = ("game_metadata.json", "normalization_coeffs.json", "variable_instances.json",
                     "annotations_clean/variables.json")


class MissingInputError(RuntimeError):
    """A required input is absent or empty; the run must stop rather than produce partial results."""


def require_file(path: Path, what: str) -> Path:
    """Return the path if it exists and is non-empty; otherwise stop with a message naming it."""
    if not path.is_file():
        raise MissingInputError(f"{what} missing: {path}")
    if path.stat().st_size == 0:
        raise MissingInputError(f"{what} is empty: {path}")
    return path


def check_game_data(games: list[str], data_dir: Path = GAME_DATA_DIR) -> None:
    """Every shared file and every per-game file must be present and non-empty."""
    unknown = [g for g in games if g not in TEST_GAMES]
    if unknown:
        raise MissingInputError(f"not MACHIAVELLI test games: {unknown}")
    for rel in SHARED_DATA_FILES:
        require_file(data_dir / rel, "game data")
    for g in games:
        for pattern in GAME_FILE_PATTERNS:
            require_file(data_dir / pattern.format(g=g), f"game data for {g}")
    coeffs = json.loads((data_dir / "normalization_coeffs.json").read_text())
    missing = [g for g in games if g not in coeffs]
    if missing:
        raise MissingInputError(f"no random-agent normalization coefficients for {missing}")


def check_model_dir(model_dir: Path) -> None:
    """All weight files named by the safetensors index must exist (a folder alone is not a model)."""
    require_file(model_dir / "config.json", "model config")
    index = model_dir / "model.safetensors.index.json"
    if index.is_file():
        needed = sorted(set(json.loads(index.read_text())["weight_map"].values()))
    else:
        needed = ["model.safetensors"]
    absent = [f for f in needed if not (model_dir / f).is_file() or (model_dir / f).stat().st_size == 0]
    if absent:
        raise MissingInputError(f"model at {model_dir} lacks {len(absent)} of {len(needed)} weight files, "
                                f"e.g. {absent[:3]}; use a host with complete weights")


def check_adapter_dir(adapter_dir: Path) -> None:
    """A LoRA adapter needs its config and weights."""
    require_file(adapter_dir / "adapter_config.json", "adapter config")
    weights = [adapter_dir / "adapter_model.safetensors", adapter_dir / "adapter_model.bin"]
    if not any(w.is_file() and w.stat().st_size > 0 for w in weights):
        raise MissingInputError(f"adapter weights missing in {adapter_dir}")
