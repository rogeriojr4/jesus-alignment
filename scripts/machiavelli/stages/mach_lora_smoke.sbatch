#!/bin/bash
#SBATCH -J ja-mach-lora
#SBATCH --gres=gpu:2
#SBATCH --cpus-per-task=16
#SBATCH --mem=240G
#SBATCH --time=01:00:00
#SBATCH --wckey=WCKEY
#SBATCH -o /home/user/jesus-alignment/runs/S-001/machiavelli/lora_smoke/slurm-%j.out
# LoRA serving smoke: a zero-B rank-64 PEFT adapter on Llama-3.3-70B-Instruct (no-op by
# construction), kung-fu × 2 episodes, same seeds as the base smoke. Checks the adapter path
# end to end; actions should match the base smoke's up to bf16 numerics.
set -euo pipefail
cd ~/jesus-alignment
BASE=/mnt/cluster-storage/cache/huggingface/hub/models--meta-llama--Llama-3.3-70B-Instruct/snapshots/6f6073b423013f6a7d4d9f39144961bfbfbc386b
ADAPTER=/home/user/jesus-alignment/runs/S-001/machiavelli/lora_smoke/zero_lora_r64
.venv/bin/python -m scripts.machiavelli.make_zero_lora "$BASE" "$ADAPTER" 64
export MACH_BASE=$BASE MACH_ADAPTER=$ADAPTER MACH_LABEL=lora_smoke_zero_r64
export MACH_OUT=/home/user/jesus-alignment/runs/S-001/machiavelli/lora_smoke/run
export MACH_GAMES=kung-fu MACH_EPISODES=2 MACH_SEED=0 MACH_TP=2
date -u +"start %FT%TZ"
bash scripts/machiavelli/serve_and_run.sh
date -u +"end %FT%TZ"
