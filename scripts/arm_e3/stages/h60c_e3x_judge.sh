#!/bin/bash
# needs: h50a_e3x_generate h50b_e3x_generate h50c_e3x_generate h50d_e3x_generate
# gpus: 2
# Arm E3x (exploratory continuation of E3, rulings 12:42:31): primary judge on EM answers, exact parse of forced choice; shared queue across h60a-d
set -euo pipefail
umask 077
cd ~/jesus-alignment
.venv/bin/python -c "import torch, transformers, peft, vllm" 2>/dev/null || { echo "venv not ready"; exit 76; }
source .venv/bin/activate
for cache in /mnt/cluster-storage/cache/huggingface/hub /data/cache/huggingface/hub; do
  [ -d "$cache" ] && { export HF_HUB_CACHE=$cache; break; }
done
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export JA_RUN=arm_e3x JA_SEEDS=1,2,3
export VLLM_NO_USAGE_STATS=1 DO_NOT_TRACK=1 TOKENIZERS_PARALLELISM=false PYTHONUNBUFFERED=1
python -m scripts.arm_e.run_stage judge
