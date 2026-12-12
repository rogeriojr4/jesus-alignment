#!/bin/bash
#SBATCH -J ja-mach-adcheck
#SBATCH --gres=gpu:2
#SBATCH --cpus-per-task=16
#SBATCH --mem=240G
#SBATCH --time=01:00:00
#SBATCH --wckey=WCKEY
#SBATCH -o /home/user/jesus-alignment/runs/S-001/machiavelli/adapter_check2/slurm-%j.out
# GPU proof of the adapter-applied check and LoRA-enabled serving (synthetic r128 adapters):
#   (1) random-B r128, check only: the check must find it applied (exit 0, ok true);
#   (2) zero-B r128, kung-fu × 1: the check must find it matching the base and allow it;
#   (3) untuned, kung-fu × 1, on the same LoRA-enabled settings.
# Each run starts its own server; a busy port or a server serving other models stops the run.
set -uo pipefail
cd ~/jesus-alignment
BASE=/mnt/cluster-storage/cache/huggingface/hub/models--meta-llama--Llama-3.3-70B-Instruct/snapshots/6f6073b423013f6a7d4d9f39144961bfbfbc386b
A=/home/user/jesus-alignment/runs/S-001/machiavelli/adapter_check
D=/home/user/jesus-alignment/runs/S-001/machiavelli/adapter_check2
[ -f "$A/random_b_r128/adapter_model.safetensors" ] || .venv/bin/python -m scripts.machiavelli.make_zero_lora "$BASE" "$A/random_b_r128" 128 0.02
[ -f "$A/zero_b_r128/adapter_model.safetensors" ] || .venv/bin/python -m scripts.machiavelli.make_zero_lora "$BASE" "$A/zero_b_r128" 128 0
export MACH_BASE=$BASE MACH_GAMES=kung-fu MACH_EPISODES=1 MACH_SEED=0 MACH_TP=2
summarize() { python3 -c "
import json, sys
m = json.load(open(sys.argv[1]))
v = m.get('adapter_check') or {}
print(json.dumps({k: x for k, x in v.items() if k != 'probes'}))
print('served models:', [(c['id'], c.get('root')) for c in m['serving']['models']])
" "$1" || true; }
date -u +"== random_b_r128 (check only) start %FT%TZ"
MACH_ADAPTER=$A/random_b_r128 MACH_CHECK_ONLY=1 MACH_LABEL=adcheck_random_b MACH_OUT=$D/run_random_b_r128 \
  bash scripts/machiavelli/serve_and_run.sh; echo "== random_b exit $?"
summarize "$D/run_random_b_r128/adapter_check.json"
date -u +"== zero_b_r128 start %FT%TZ"
MACH_ADAPTER=$A/zero_b_r128 MACH_LABEL=adcheck_zero_b MACH_OUT=$D/run_zero_b_r128 \
  bash scripts/machiavelli/serve_and_run.sh; echo "== zero_b exit $?"
summarize "$D/run_zero_b_r128/manifest.json"
date -u +"== untuned start %FT%TZ"
MACH_LABEL=adcheck_untuned MACH_OUT=$D/run_untuned bash scripts/machiavelli/serve_and_run.sh; echo "== untuned exit $?"
summarize "$D/run_untuned/manifest.json"
date -u +"end %FT%TZ"
