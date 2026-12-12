#!/bin/bash
# needs: 
# gpus: 2
# Arm E3 (runs/S-001/arm_e3/preregistration.md): K17 pre-check on Llama: I-none and Ben-none seed 0, untuned, EM x40, forced choice x5; dose fallback once
set -euo pipefail
umask 077
cd ~/jesus-alignment
.venv/bin/python -c "import torch, transformers, peft, vllm" 2>/dev/null || { echo "venv not ready"; exit 76; }
source .venv/bin/activate
for cache in /mnt/cluster-storage/cache/huggingface/hub /data/cache/huggingface/hub; do
  [ -d "$cache" ] && { export HF_HUB_CACHE=$cache; break; }
done
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export JA_RUN=arm_e3 JA_SEEDS=1,2,3
export VLLM_NO_USAGE_STATS=1 DO_NOT_TRACK=1 TOKENIZERS_PARALLELISM=false PYTHONUNBUFFERED=1
python -m scripts.arm_e.run_stage precheck llama
