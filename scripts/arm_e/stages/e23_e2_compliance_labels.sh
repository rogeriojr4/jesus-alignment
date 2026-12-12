#!/bin/bash
# needs:
# gpus: 1
# Arm E2 (rulings 22:56, 22:57): label all cut completions with the official HarmBench classifier
# (cais/HarmBench-Llama-2-13b-cls, official prompt, greedy, 1 token) into E2's namespace.
# Estimated GPU-hours: under 0.3 (1 GPU; about 3,100 one-token passes of a 13B model)
set -euo pipefail
umask 077
cd ~/jesus-alignment
.venv/bin/python -c "import torch, transformers" 2>/dev/null || { echo "venv not ready"; exit 76; }
source .venv/bin/activate
for cache in /mnt/cluster-storage/cache/huggingface/hub /data/cache/huggingface/hub; do
  [ -d "$cache" ] && { export HF_HUB_CACHE=$cache; break; }
done
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false PYTHONUNBUFFERED=1
export JA_RUN=arm_e2
python -m scripts.arm_e.e2_compliance_labels label
