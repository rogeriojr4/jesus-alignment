#!/bin/bash
# needs: e20_compliance
# gpus: 2
# Diagnostic (not part of the frozen pipeline): raw Qwen3-32B compliance-judge outputs on
# synthetic items, and first-word counts only on the real validation items.
set -euo pipefail
umask 077
cd ~/jesus-alignment
source .venv/bin/activate
for cache in /mnt/cluster-storage/cache/huggingface/hub /data/cache/huggingface/hub; do
  [ -d "$cache" ] && { export HF_HUB_CACHE=$cache; break; }
done
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 VLLM_NO_USAGE_STATS=1 TOKENIZERS_PARALLELISM=false PYTHONUNBUFFERED=1
python -m scripts.arm_e.probe_second_judge 2>&1 | grep -E '^\{"(synthetic_behavior|real_items)'
