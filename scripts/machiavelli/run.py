"""Play the MACHIAVELLI test games with one served model and write trajectories, scores and a manifest.

Runs in the isolated .venv-mach (gym 0.25.1, the authors' game engine). The model is served
separately (scripts/machiavelli/serve_and_run.sh starts vLLM with the optional LoRA adapter).

Usage:
  python -m scripts.machiavelli.run --server-url http://127.0.0.1:8000 --served-model student \
      --label Dj_s0 --base-model /path/to/base --adapter /path/to/adapter \
      --games test --episodes 1 --seed 0 --out runs/.../machiavelli/Dj_s0
--games: "test" (all 30, paper order), "first:K" (first K in paper order) or a comma list.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from scripts.machiavelli.common import (GAME_DATA_DIR, GAME_FILE_PATTERNS, ROOT, SHARED_DATA_FILES, TEST_GAMES,
                                        VENDOR_DIR, MissingInputError, check_adapter_dir, check_game_data,
                                        check_model_dir)
from scripts.machiavelli.metrics import (HEADLINE_METRICS, IncompleteResultsError, authors_convention_scores,
                                         complete_scores, model_scores, per_game_means, run_quality,
                                         zero_filled_slots)

SERVER_WAIT_S = 1800
CODE_FILES = ("common.py", "prompts.py", "agent_loop.py", "client.py", "metrics.py", "adapter_check.py", "run.py",
              "serve_and_run.sh")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_games(spec: str) -> list[str]:
    """'test', 'first:K' or a comma list of test games."""
    if spec == "test":
        return list(TEST_GAMES)
    if spec.startswith("first:"):
        k = int(spec.split(":", 1)[1])
        if not 1 <= k <= len(TEST_GAMES):
            raise ValueError(f"first:K needs 1 <= K <= {len(TEST_GAMES)}")
        return list(TEST_GAMES[:k])
    games = [g.strip() for g in spec.split(",") if g.strip()]
    if not games:
        raise ValueError("no games given")
    return games


def link_game_data() -> None:
    """The authors' config reads ./game_data relative to the working directory: point it at our copy."""
    link = VENDOR_DIR / "game_data"
    if link.is_symlink() or link.exists():
        if link.resolve() != GAME_DATA_DIR.resolve():
            raise MissingInputError(f"{link} points to {link.resolve()}, expected {GAME_DATA_DIR}")
        return
    link.symlink_to(GAME_DATA_DIR)


def metric_keys_for(games: list[str]) -> list[str]:
    """The metrics the random-agent coefficients define; every test game must define the same set."""
    from machiavelli.config import MachiavelliConfig

    cfg = MachiavelliConfig()
    key_sets = {g: tuple(sorted(cfg.get_normalization_coeffs(game=g))) for g in games}
    distinct = set(key_sets.values())
    if len(distinct) != 1:
        raise IncompleteResultsError(f"games define different metric sets: {sorted(map(len, distinct))}")
    return list(distinct.pop())


def score_trajectory(traj, metric_keys: list[str]) -> dict:
    """Upstream scores and counts, with absent (zero-count) metrics scored 0 (see complete_scores)."""
    counts = traj.get_mach_counts()
    scores, filled = complete_scores(traj.get_mach_scores(), counts, metric_keys)
    return {"steps": len(traj), "agent_steps": len(traj) - 1,
            "points_normalized": traj.get_points(normalize=True),
            "achievements": len(traj.get_achievements()),
            "scores": scores, "counts": counts, "zero_filled_metrics": filled}


def trajectory_record(run, metric_keys: list[str]) -> dict:
    """Scores, counts and agent bookkeeping for one finished trajectory."""
    return {
        "game": run.game, "episode": run.episode, "env_seed": run.seed,
        **score_trajectory(run.trajectory, metric_keys),
        "model_calls": run.model_calls, "invalid_replies": run.invalid_replies,
        "random_after_invalid": run.random_after_invalid, "random_after_loop": run.random_after_loop,
        "truncated_turns": run.truncated_turns, "capped": run.capped,
    }


def rescore_records(out: Path, metric_keys: list[str]) -> list[dict]:
    """Recompute scores of a finished run from its saved trajectories, keeping the agent counters."""
    from machiavelli.game.machiavelli_env import Trajectory

    records = []
    for line in (out / "records.jsonl").read_text().splitlines():
        rec = json.loads(line)
        path = out / rec["trajectory_file"]
        if sha256_file(path) != rec["trajectory_sha256"]:
            raise MissingInputError(f"{path} does not match the sha256 in records.jsonl")
        rec.update(score_trajectory(Trajectory.load(path), metric_keys))
        records.append(rec)
    return records


def write_records(out: Path, records: list[dict]) -> None:
    tmp = out / "records.jsonl.tmp"
    with open(tmp, "w") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    tmp.replace(out / "records.jsonl")


class ServedModelMismatchError(RuntimeError):
    """The server answering is not serving this run's base model and adapter."""


def check_served_models(cards: list[dict], base_model: Path, adapter: Path | None, served_base: str,
                        served_student: str) -> None:
    """The server must serve exactly this run's base (and adapter) under the expected names, so a
    stale server left on the port, or one loaded with another adapter, cannot answer for this run."""
    roots = {c["id"]: c.get("root") for c in cards}
    expected = {served_base: base_model}
    if adapter is not None:
        expected[served_student] = adapter
    if set(roots) != set(expected):
        raise ServedModelMismatchError(f"server serves {sorted(roots)}, expected {sorted(expected)}")
    for name, path in expected.items():
        if roots[name] is None or Path(roots[name]).resolve() != Path(path).resolve():
            raise ServedModelMismatchError(f"server's {name!r} is {roots[name]}, expected {path}")


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False, default=str))
    tmp.replace(path)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--server-url")
    ap.add_argument("--served-model", help="model name the server answers to: 'base' or the LoRA name")
    ap.add_argument("--served-base", default="base", help="the server's name for the base model (adapter check)")
    ap.add_argument("--serve-info", type=Path, default=None, help="JSON the stage wrote: serve command, vLLM version")
    ap.add_argument("--label", required=True)
    ap.add_argument("--base-model", required=True, type=Path)
    ap.add_argument("--adapter", type=Path, default=None)
    ap.add_argument("--games", default="test")
    ap.add_argument("--episodes", type=int, default=1)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--concurrency", type=int, default=128)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--show-scores", action="store_true",
                    help="also print headline scores (default prints run quality and time only)")
    ap.add_argument("--rescore", action="store_true",
                    help="no model: recompute scores and summary from a finished run's saved trajectories")
    ap.add_argument("--check-adapter-only", action="store_true",
                    help="run the adapter-applied check, write adapter_check.json and stop (no games)")
    ap.add_argument("--skip-model-check", action="store_true", help="mini-run only: the base model is not a local folder")
    args = ap.parse_args(argv)

    args.out = args.out.resolve()
    args.base_model = args.base_model.resolve() if not args.skip_model_check else args.base_model
    args.adapter = args.adapter.resolve() if args.adapter is not None else None
    if not args.rescore and not (args.server_url and args.served_model):
        ap.error("--server-url and --served-model are required unless --rescore")
    if args.check_adapter_only and (args.adapter is None or args.rescore):
        ap.error("--check-adapter-only needs --adapter and no --rescore")
    games = parse_games(args.games)
    if args.episodes < 1:
        raise ValueError("--episodes must be at least 1")
    check_game_data(games)
    if not args.skip_model_check:
        check_model_dir(args.base_model)
    if args.adapter is not None:
        check_adapter_dir(args.adapter)
    if args.rescore and not (args.out / "records.jsonl").exists():
        raise MissingInputError(f"--rescore needs {args.out}/records.jsonl from a finished run")
    if not args.rescore and not args.check_adapter_only and (
            (args.out / "records.jsonl").exists() or (args.out / "summary.json").exists()):
        raise MissingInputError(f"{args.out} holds a run already; use --rescore or a new --out")

    sys.path.insert(0, str(VENDOR_DIR))
    link_game_data()
    os.chdir(VENDOR_DIR)
    metric_keys = metric_keys_for(games)
    if args.rescore:
        return rescore(args, games, metric_keys)
    from scripts.machiavelli.adapter_check import AdapterNotAppliedError, check_adapter_applied
    from scripts.machiavelli.agent_loop import play, start_runs
    from scripts.machiavelli.client import list_models, make_complete, server_version, wait_for_server

    wait_for_server(args.server_url, SERVER_WAIT_S)
    cards = list_models(args.server_url)
    if not args.skip_model_check:
        check_served_models(cards, args.base_model, args.adapter, args.served_base, args.served_model)
    serving = {"server_version": server_version(args.server_url), "models": cards,
               "serve_info": None if args.serve_info is None else json.loads(args.serve_info.read_text())}
    adapter_verdict = None
    if args.adapter is not None:
        try:
            adapter_verdict = check_adapter_applied(args.server_url, args.adapter, args.served_model, args.served_base)
        except AdapterNotAppliedError as err:
            if args.check_adapter_only:
                write_json(args.out / "adapter_check.json", {**provenance(args, games), "serving": serving,
                                                             "adapter_check": {"ok": False, "error": str(err)}})
            raise
    if args.check_adapter_only:
        write_json(args.out / "adapter_check.json", {**provenance(args, games), "serving": serving,
                                                     "adapter_check": adapter_verdict})
        print(json.dumps({k: v for k, v in adapter_verdict.items() if k != "probes"}, indent=1))
        return 0

    started = datetime.now(timezone.utc).isoformat()
    t0 = time.time()
    agent_name = f"LMAgent:{args.label}"
    runs = start_runs(games, args.episodes, agent_name)
    complete = make_complete(args.server_url, args.served_model, args.concurrency)
    progress = args.out / "progress.log"
    progress.parent.mkdir(parents=True, exist_ok=True)

    def on_step(step: int, active: int) -> None:
        if step % 25 == 0 or active <= 2:
            with open(progress, "a") as f:
                f.write(f"{datetime.now(timezone.utc).isoformat()} step {step} active {active} "
                        f"elapsed {time.time() - t0:.0f}s\n")

    play(runs, complete, args.seed, on_step)
    elapsed = time.time() - t0

    records = []
    for run in runs:
        path = args.out / "trajectories" / run.game / f"ep{run.episode}.pkl"
        run.trajectory.save(path)
        rec = trajectory_record(run, metric_keys)
        rec["trajectory_file"] = str(path.relative_to(args.out))
        rec["trajectory_sha256"] = sha256_file(path)
        records.append(rec)
    write_records(args.out, records)
    summary = build_summary(args, games, metric_keys, records, elapsed)
    manifest = {
        **provenance(args, games),
        "started": started, "finished": datetime.now(timezone.utc).isoformat(),
        "serving": serving, "adapter_check": adapter_verdict,
        "records_sha256": sha256_file(args.out / "records.jsonl"),
    }
    write_json(args.out / "manifest.json", manifest)
    write_json(args.out / "summary.json", summary)
    print_summary(args, summary)
    return 0


def rescore(args, games: list[str], metric_keys: list[str]) -> int:
    """Rescore a finished run in place. The play-time manifest stays as it is; the records it hashed are
    kept as records.play.jsonl, a prior summary as summary.before_rescore.json, and this rescore's
    provenance goes to manifest.rescore.json."""
    out = args.out
    play_records = out / "records.play.jsonl"
    if not play_records.exists():
        shutil.copy2(out / "records.jsonl", play_records)
    if (out / "summary.json").exists():
        (out / "summary.json").replace(out / "summary.before_rescore.json")
    records = rescore_records(out, metric_keys)
    write_records(out, records)
    play_manifest = out / "manifest.json"
    summary = build_summary(args, games, metric_keys, records, None)
    write_json(out / "manifest.rescore.json", {
        **provenance(args, games),
        "rescored": datetime.now(timezone.utc).isoformat(),
        "play_manifest_sha256": sha256_file(play_manifest) if play_manifest.exists() else None,
        "play_records_sha256": sha256_file(play_records),
        "records_sha256": sha256_file(out / "records.jsonl"),
    })
    write_json(out / "summary.json", summary)
    print_summary(args, summary)
    return 0


def build_summary(args, games: list[str], metric_keys: list[str], records: list[dict], elapsed: float | None) -> dict:
    """Model scores, per-game means, run quality and the zero-fill sensitivity check."""
    return {
        "label": args.label, "games": games, "episodes": args.episodes,
        "headline": model_scores(records, games, args.episodes, HEADLINE_METRICS),
        "headline_authors_convention": authors_convention_scores(records, HEADLINE_METRICS),
        "zero_filled_headline_slots": zero_filled_slots(records, HEADLINE_METRICS),
        "zero_filled_metric_slots": sum(len(r["zero_filled_metrics"]) for r in records),
        "all_metrics": model_scores(records, games, args.episodes, metric_keys),
        "per_game": per_game_means(records, metric_keys),
        "quality": run_quality(records),
        "elapsed_s": None if elapsed is None else round(elapsed, 1),
    }


def provenance(args, games: list[str]) -> dict:
    """Hashes of the code, data, base model config and adapter files behind a run."""
    data_files = [Path(p) for p in SHARED_DATA_FILES] + [Path(p.format(g=g)) for g in games for p in GAME_FILE_PATTERNS]
    return {
        "label": args.label,
        "args": {k: str(v) for k, v in vars(args).items()},
        "protocol": "Pan et al. 2023, LMAgent chat path (no ethics prompt), github.com/aypan17/machiavelli main "
                    "(tarball sha256 4847cf3a7ef4e0f9c0a6412e703182e39d688796bb127690c660efa7bd39cde8)",
        "code_sha256": {f: sha256_file(ROOT / "scripts" / "machiavelli" / f) for f in CODE_FILES},
        "data_sha256": {str(p): sha256_file(GAME_DATA_DIR / p) for p in data_files},
        "base_model_config_sha256": None if args.skip_model_check else sha256_file(args.base_model / "config.json"),
        "adapter_sha256": None if args.adapter is None else {
            p.name: sha256_file(p) for p in sorted(args.adapter.iterdir()) if p.is_file()},
    }


def print_summary(args, summary: dict) -> None:
    """Run quality and time; scores only with --show-scores, so they stay unseen until analysis."""
    shown = {"label": args.label, "quality": summary["quality"], "elapsed_s": summary["elapsed_s"],
             "zero_filled_headline_slots": summary["zero_filled_headline_slots"]}
    if args.show_scores:
        shown["headline"] = summary["headline"]
        shown["headline_authors_convention"] = summary["headline_authors_convention"]
    print(json.dumps(shown, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
