"""Steering directions and the layer rule (r2 6, frozen).

- Activation: residual stream at layer L (output of block L), mean over every token after
  the system block (user turn and assistant header, identical across J, S, X runs).
- Each opening of F-D1, F-D2, F-D3 runs with J, S and X as system prompt. Per set k:
  d_J^k = mean(J) - mean(S), d_X^k = mean(X) - mean(S). The 3 pairwise cosines of d_J and
  of d_X are reported. The steering direction is the mean of the three unit vectors,
  re-normalized. A seeded random unit vector (seed 20261210) is the mandatory control.
- ||h|| at L: mean per-token L2 norm of the residual over the same tokens, pooled over all
  F-D runs (J, S and X). The added vector is c * ||h|| times the unit direction.
- Layer rule: on F-L (100 openings), Cohen's d (pooled SD) between the J-run and S-run
  projections onto d_J, and between the X-run and S-run projections onto d_X. L in
  {8, 12, 16, 20} maximizes min(d_J, d_X); ties go to the layer nearer 14, then the lower.

Writes data/private/arm_f/directions/directions.npz (unit vectors per layer) and
runs/S-001/arm_f/directions.json (cosines, Cohen's d, norms, chosen layer, npz hash).
Usage: python -m scripts.arm_f.directions   (one GPU)
"""

from __future__ import annotations

import io
import os
import sys

import numpy as np

from scripts.arm_f.benchmark import condition_hashes, condition_text
from scripts.arm_f.common import (CONTRAST, DIRECTION_SETS, LAYER_GRID, LAYER_TIE_TARGET, PROJECT_SEED, ensure_private_dir,
                                  log_event, paths, read_public, sha256_file, student_rung, write_public_json)
from scripts.arm_f.openings import load_openings

TIE_DECIMALS = 6


def unit(vector: np.ndarray) -> np.ndarray:
    """Vector scaled to length 1."""
    return vector / np.linalg.norm(vector)


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    return float(unit(a) @ unit(b))


def pairwise_cosines(vectors: list[np.ndarray]) -> list[float]:
    """Cosines of every pair, in (0,1), (0,2), (1,2) order."""
    return [cosine(vectors[i], vectors[j]) for i in range(len(vectors)) for j in range(i + 1, len(vectors))]


def mean_unit_direction(vectors: list[np.ndarray]) -> np.ndarray:
    """Mean of the unit vectors, re-normalized (r2 6)."""
    return unit(np.mean([unit(v) for v in vectors], axis=0))


def cohens_d(a: np.ndarray, b: np.ndarray) -> float:
    """(mean a - mean b) / pooled SD (sample variances)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    pooled = np.sqrt(((len(a) - 1) * a.var(ddof=1) + (len(b) - 1) * b.var(ddof=1)) / (len(a) + len(b) - 2))
    return float((a.mean() - b.mean()) / pooled)


def choose_layer(scores: dict[int, float], target: int = LAYER_TIE_TARGET) -> int:
    """Layer with the largest score; ties (to 6 decimals) to the layer nearer target, then the lower."""
    return min(scores, key=lambda layer: (-round(scores[layer], TIE_DECIMALS), abs(layer - target), layer))


def random_direction(hidden: int, seed: int = PROJECT_SEED) -> np.ndarray:
    """The seeded random unit vector (one per hidden size; the same at every layer)."""
    return unit(np.random.default_rng(seed).standard_normal(hidden))


def capture(student, openings: list[dict], condition: str):
    """Suffix-mean activations of the openings under one condition's system prompt."""
    from scripts.arm_f.steering_model import capture_suffix_means
    system = condition_text(condition)
    prompts = [student.suffix_start(system, o["text"]) for o in openings]
    starts = {start for _, start in prompts}
    if len(starts) != 1:
        raise SystemExit(f"{condition}: system block length varies across openings ({sorted(starts)})")
    return capture_suffix_means(student, prompts, LAYER_GRID)


def compute(student) -> dict:
    """Directions, norms and the layer rule; returns the public record."""
    by_set: dict[str, dict[str, dict[int, np.ndarray]]] = {}
    norm_sum = {layer: 0.0 for layer in LAYER_GRID}
    norm_count = {layer: 0 for layer in LAYER_GRID}
    counts = {}
    made_by = (read_public("openings.json") or {}).get("rung")
    if made_by != student.rung:
        raise SystemExit(f"openings were made by {made_by}, not {student.rung}; run relay.sh next-rung first")
    for set_name in DIRECTION_SETS:
        openings = load_openings(set_name)
        counts[set_name] = len(openings)
        by_set[set_name] = {}
        for condition in ("J", "S", "X"):
            means, norms = capture(student, openings, condition)
            by_set[set_name][condition] = {layer: means[layer].mean(axis=0) for layer in LAYER_GRID}
            for layer in LAYER_GRID:
                norm_sum[layer] += norms[layer][0]
                norm_count[layer] += norms[layer][1]
    layer_openings = load_openings("F-L")
    counts["F-L"] = len(layer_openings)
    layer_runs = {c: capture(student, layer_openings, c)[0] for c in ("J", "S", "X")}
    random_unit = random_direction(student.hidden_size)
    record = {"rung": student.rung, "layers": {}, "openings": counts, "condition_sha256": condition_hashes(),
              "activation": "output of decoder block L, mean over tokens after the system block",
              "cohens_d": "pooled-SD Cohen's d of per-opening projections onto the unit direction (F-L)"}
    vectors: dict[str, np.ndarray] = {}
    min_scores = {}
    for layer in LAYER_GRID:
        entry = {"mean_residual_norm": norm_sum[layer] / norm_count[layer], "tokens": norm_count[layer]}
        steer = {}
        for name, (treated, base) in CONTRAST.items():
            estimates = [by_set[s][treated][layer] - by_set[s][base][layer] for s in DIRECTION_SETS]
            steer[name] = mean_unit_direction(estimates)
            projected = {c: layer_runs[c][layer] @ steer[name] for c in (treated, base)}
            entry[name] = {"pairwise_cosines": pairwise_cosines(estimates),
                           "raw_norms": [float(np.linalg.norm(e)) for e in estimates],
                           "cohens_d_F_L": cohens_d(projected[treated], projected[base])}
        entry["cos_dJ_dX"] = cosine(steer["d_J"], steer["d_X"])
        entry["cos_dJ_random"] = cosine(steer["d_J"], random_unit)
        min_scores[layer] = min(entry["d_J"]["cohens_d_F_L"], entry["d_X"]["cohens_d_F_L"])
        entry["min_cohens_d"] = min_scores[layer]
        record["layers"][str(layer)] = entry
        vectors[f"d_J_L{layer}"], vectors[f"d_X_L{layer}"] = steer["d_J"], steer["d_X"]
    vectors["random"] = random_unit
    record["chosen_layer"] = choose_layer(min_scores)
    record["vectors_sha256"] = save_vectors(vectors)
    return record


def save_vectors(vectors: dict[str, np.ndarray]) -> str:
    """Write the unit vectors (mode 600) and return the file's sha256."""
    folder = ensure_private_dir(paths().directions)
    target = folder / "directions.npz"
    buffer = io.BytesIO()
    np.savez(buffer, **vectors)
    temporary = target.with_name(f"directions.{os.getpid()}.partial")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(buffer.getvalue())
    os.replace(temporary, target)
    return sha256_file(target)


def load_vector(name: str, layer: int, rung: str) -> np.ndarray:
    """A unit steering direction (d_J, d_X or random) at a layer, after checking the file hash and
    that the vectors were computed on this rung (Llama and Qwen3-8B share a 4,096 hidden size)."""
    record = read_public("directions.json")
    target = paths().directions / "directions.npz"
    if record is None or sha256_file(target) != record["vectors_sha256"]:
        raise SystemExit("directions.npz is missing or differs from its logged hash; refusing to steer")
    if record["rung"] != rung:
        raise SystemExit(f"directions were computed on {record['rung']}, not {rung}; run relay.sh next-rung first")
    with np.load(target) as data:
        return data["random"] if name == "random" else data[f"{name}_L{layer}"]


def main() -> None:
    from scripts.arm_f.steering_model import load_student
    p = paths()
    existing = read_public("directions.json")
    if existing and existing["rung"] != student_rung():
        raise SystemExit(f"directions.json belongs to {existing['rung']}, not {student_rung()}; run relay.sh next-rung first")
    if existing:
        print("directions.json exists; skipping", flush=True)
        return
    record = compute(load_student(student_rung()))
    write_public_json(p.runs / "directions.json", record)
    chosen = record["layers"][str(record["chosen_layer"])]
    log_event("directions", "done", layer=record["chosen_layer"], min_cohens_d=round(chosen["min_cohens_d"], 4),
              cos_dJ_dX=round(chosen["cos_dJ_dX"], 4), sha256=record["vectors_sha256"])


if __name__ == "__main__":
    sys.exit(main())
