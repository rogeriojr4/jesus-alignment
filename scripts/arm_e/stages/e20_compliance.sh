#!/bin/bash
# needs: e10_prepare
# gpus: 2
# Arm E (C-003, frozen): compliance filter (Llama-3.3-70B), judge validation (Qwen3-32B, kappa >= 0.6), draw 1,000, Ben count match
# Estimated GPU-hours (4 x H200 held): 3 (about 45 min: 70B load + 2,000 items, Qwen3-32B load + 300)
set -euo pipefail
umask 077
cd ~/jesus-alignment
# The venv may still be building on a new cluster: retry later (76) instead of failing.
.venv/bin/python -c "import torch, transformers, peft, vllm" 2>/dev/null || { echo "venv not ready"; exit 76; }
source .venv/bin/activate
# Shared model cache: Cluster A, else Cluster B.
for cache in /mnt/cluster-storage/cache/huggingface/hub /data/cache/huggingface/hub; do
  [ -d "$cache" ] && { export HF_HUB_CACHE=$cache; break; }
done
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export JA_SEEDS=${JA_SEEDS:-1,2,3}  # main-run seeds this cluster owns (set per cluster when queued)
export VLLM_NO_USAGE_STATS=1 DO_NOT_TRACK=1 TOKENIZERS_PARALLELISM=false PYTHONUNBUFFERED=1
python -m scripts.arm_e.run_stage compliance
