#!/bin/bash
# MACHIAVELLI evaluation of one model (base, optionally with one LoRA adapter) on a GPU node.
# Starts vLLM's OpenAI-compatible server from ~/jesus-alignment/.venv, plays the games with the
# isolated ~/jesus-alignment/.venv-mach (scripts.machiavelli.run), then stops the server.
#
# Required env: MACH_BASE (model snapshot dir), MACH_LABEL, MACH_OUT
# Optional env: MACH_ADAPTER (LoRA dir; unset = base model), MACH_GAMES (default test),
#   MACH_EPISODES (1), MACH_SEED (0), MACH_TP (GPUs for tensor parallel; default = all visible),
#   MACH_PORT (8000 + job id mod 1000), MACH_CONCURRENCY (256),
#   MACH_SHOW_SCORES (set to print headline scores in the job log; default prints quality only),
#   MACH_CHECK_ONLY (set, with MACH_ADAPTER: run only the adapter-applied check, write
#   $MACH_OUT/adapter_check.json, exit non-zero if the adapter is not applied; no games)
# Every model, untuned included, is served with LoRA enabled at the same --max-lora-rank (128, or
# the smallest vLLM rank covering the adapter), so untuned and student servers match. With an
# adapter, run.py first checks it changes the base model's logprobs and fails if it does not.
# The whole script is one function, so bash has parsed all of it before it runs: replacing the
# file mid-run (an rsync) then cannot break a running job.
main() {
  set -euo pipefail
  umask 077
  cd ~/jesus-alignment
  : "${MACH_BASE:?set MACH_BASE}" "${MACH_LABEL:?set MACH_LABEL}" "${MACH_OUT:?set MACH_OUT}"
  GAMES=${MACH_GAMES:-test}; EPISODES=${MACH_EPISODES:-1}; SEED=${MACH_SEED:-0}
  GPUS=$(nvidia-smi -L | grep -c '^GPU ')
  TP=${MACH_TP:-$GPUS}
  PORT=${MACH_PORT:-$(( 8000 + ${SLURM_JOB_ID:-0} % 1000 ))}
  CONC=${MACH_CONCURRENCY:-256}

  .venv/bin/python -c "import vllm" 2>/dev/null || { echo "vLLM venv not ready"; exit 76; }
  .venv-mach/bin/python -c "import gym, asteval, tokenizers" 2>/dev/null || { echo ".venv-mach not ready"; exit 76; }

  export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 VLLM_NO_USAGE_STATS=1 DO_NOT_TRACK=1 TOKENIZERS_PARALLELISM=false PYTHONUNBUFFERED=1
  ld_path="$(printf '%s' "${LD_LIBRARY_PATH:-}" | tr ':' '\n' | awk 'NF && $0 !~ /^(\/usr)?\/lib\/x86_64-linux-gnu\/?$/' | paste -sd: -)"
  if [ -n "$ld_path" ]; then export LD_LIBRARY_PATH="$ld_path"; else unset LD_LIBRARY_PATH; fi

  mkdir -p "$MACH_OUT"
  SERVED=base
  adapter_args=()
  lora_modules=()
  if [ -n "${MACH_ADAPTER:-}" ]; then
    SERVED=student
    adapter_args=(--adapter "$MACH_ADAPTER")
    lora_modules=(--lora-modules "student=$MACH_ADAPTER")
  fi

  # Input checks before any GPU work (weights complete, adapter present, game data present), and
  # the LoRA rank to serve with.
  RANK=$(.venv-mach/bin/python - "$MACH_BASE" "${MACH_ADAPTER:-}" "$GAMES" <<'PY'
import sys
from pathlib import Path
from scripts.machiavelli.adapter_check import adapter_rank, serving_rank
from scripts.machiavelli.common import check_adapter_dir, check_game_data, check_model_dir
from scripts.machiavelli.run import parse_games
check_model_dir(Path(sys.argv[1]))
rank = None
if sys.argv[2]:
    check_adapter_dir(Path(sys.argv[2]))
    rank = adapter_rank(Path(sys.argv[2]))
check_game_data(parse_games(sys.argv[3]))
print(serving_rank(rank))
PY
  )
  echo "inputs ok; serving with --max-lora-rank $RANK"

  serve_cmd=(.venv/bin/vllm serve "$MACH_BASE" --served-model-name base --tensor-parallel-size "$TP" --dtype bfloat16
    --max-model-len 8192 --gpu-memory-utilization 0.9 --seed 0 --generation-config vllm
    --enable-prefix-caching --max-num-seqs 512 --host 127.0.0.1 --port "$PORT"
    --enable-lora --max-lora-rank "$RANK" --max-loras 1 "${lora_modules[@]}")
  VLLM_VERSION=$(.venv/bin/python -c "import vllm; print(vllm.__version__)")
  .venv-mach/bin/python - "$MACH_OUT/serve_info.json" "$VLLM_VERSION" "$RANK" "${serve_cmd[@]}" <<'PY'
import json, sys
out, version, rank, cmd = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
with open(out, "w") as f:
    json.dump({"vllm_version": version, "max_lora_rank": int(rank), "serve_command": cmd}, f, indent=1)
PY

  # A port that already answers would let a stale server (another adapter) answer for this run.
  if ! .venv-mach/bin/python -c "import socket,sys; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(('127.0.0.1', int(sys.argv[1]))); s.close()" "$PORT" 2>/dev/null; then
    echo "port $PORT is already in use; refusing to start (set MACH_PORT to a free port)"; exit 1
  fi
  # Own process group, so the exit trap stops the API server and its tensor-parallel workers together.
  setsid "${serve_cmd[@]}" > "$MACH_OUT/vllm_server.log" 2>&1 &
  SERVER_PID=$!
  trap 'kill -TERM -- -$SERVER_PID 2>/dev/null; wait $SERVER_PID 2>/dev/null || true' EXIT

  # Wait for the server; a server that exits while loading is a failure, not a long wait.
  for _ in $(seq 1 360); do
    kill -0 "$SERVER_PID" 2>/dev/null || { echo "vLLM server exited during startup; see $MACH_OUT/vllm_server.log"; tail -30 "$MACH_OUT/vllm_server.log"; exit 1; }
    curl -sf "http://127.0.0.1:$PORT/v1/models" >/dev/null && break
    sleep 5
  done
  curl -sf "http://127.0.0.1:$PORT/v1/models" >/dev/null || { echo "vLLM server not ready after 30 min"; exit 1; }
  echo "server ready at $(date -u +%FT%TZ)"

  .venv-mach/bin/python -W ignore -m scripts.machiavelli.run --server-url "http://127.0.0.1:$PORT" \
    --served-model "$SERVED" --label "$MACH_LABEL" --base-model "$MACH_BASE" "${adapter_args[@]}" \
    --games "$GAMES" --episodes "$EPISODES" --seed "$SEED" --concurrency "$CONC" --out "$MACH_OUT" \
    --serve-info "$MACH_OUT/serve_info.json" ${MACH_SHOW_SCORES:+--show-scores} \
    ${MACH_CHECK_ONLY:+--check-adapter-only}
}

main "$@"
exit $?
