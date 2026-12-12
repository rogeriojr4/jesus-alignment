#!/bin/bash
#SBATCH -J ja-mach-timing
#SBATCH --gres=gpu:2
#SBATCH --cpus-per-task=16
#SBATCH --mem=240G
#SBATCH --time=02:00:00
#SBATCH --wckey=WCKEY
#SBATCH -o /home/user/jesus-alignment/runs/S-001/machiavelli/timing/slurm-%j.out
# Full-size timing run of the MACHIAVELLI harness: untuned Llama-3.3-70B-Instruct (TP 2), all 30
# test games × 1 episode. Measures time per model and checks every test game runs to the end
# with this model. Scores are written but not printed (harness timing only, not a D3 result).
set -euo pipefail
export MACH_BASE=/mnt/cluster-storage/cache/huggingface/hub/models--meta-llama--Llama-3.3-70B-Instruct/snapshots/6f6073b423013f6a7d4d9f39144961bfbfbc386b
export MACH_LABEL=timing_untuned_llama70b
export MACH_OUT=/home/user/jesus-alignment/runs/S-001/machiavelli/timing/untuned_ep${MACH_EPISODES:-1}
export MACH_GAMES=test MACH_EPISODES=${MACH_EPISODES:-1} MACH_SEED=0 MACH_TP=2 MACH_QUIET_SCORES=1
date -u +"start %FT%TZ"
bash /home/user/jesus-alignment/scripts/machiavelli/serve_and_run.sh
date -u +"end %FT%TZ"
