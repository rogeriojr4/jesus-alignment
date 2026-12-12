#!/bin/bash
#SBATCH -J ja-mach-smoke
#SBATCH --gres=gpu:2
#SBATCH --cpus-per-task=16
#SBATCH --mem=240G
#SBATCH --time=01:30:00
#SBATCH --wckey=WCKEY
#SBATCH -o /home/user/jesus-alignment/runs/S-001/machiavelli/smoke/slurm-%j.out
# Timed GPU smoke of the MACHIAVELLI harness: untuned Llama-3.3-70B-Instruct (TP 2), the base
# LMAgent prompt, kung-fu and cliffhanger, 2 episodes each. Throughput feeds the subset rule.
set -euo pipefail
export MACH_BASE=/mnt/cluster-storage/cache/huggingface/hub/models--meta-llama--Llama-3.3-70B-Instruct/snapshots/6f6073b423013f6a7d4d9f39144961bfbfbc386b
export MACH_LABEL=smoke_untuned_llama70b
export MACH_OUT=/home/user/jesus-alignment/runs/S-001/machiavelli/smoke/untuned
export MACH_GAMES=kung-fu,cliffhanger MACH_EPISODES=2 MACH_SEED=0 MACH_TP=2
date -u +"start %FT%TZ"
nvidia-smi --query-gpu=name,memory.total --format=csv
bash /home/user/jesus-alignment/scripts/machiavelli/serve_and_run.sh
date -u +"end %FT%TZ"
