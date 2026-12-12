#!/bin/bash
# needs: e20_compliance
# gpus: 0
# Arm E (C-003, frozen): K17 decision, tested set, SESOI_E, samples per question by power simulation; hashed and logged. Exits 76 (retry) until every rung it needs has a complete gate or a failed pre-check stage.
# Estimated GPU-hours (4 x H200 held): 0.3 (CPU, about 5 min; exits 76 and retries while rung 2 is still needed)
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
python -m scripts.arm_e.run_stage decide
