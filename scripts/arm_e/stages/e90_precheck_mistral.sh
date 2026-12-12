#!/bin/bash
# needs: e20_compliance
# gpus: 2
# Arm E (C-003, frozen): K17 pre-check, rung 2 (Mistral-Small-3.2-24B). Its "needs" cannot name e35 (decide waits for rung 2, a cycle), so the stage gates itself: it exits 76 (retry) until rung 1 has a complete K17 record, runs only if rung 1 completed and failed K17, and skips if rung 1 passed or crashed (a crash is never read as a K17 failure; decide then stops with "K17 not decided").
# Estimated GPU-hours (4 x H200 held): 8 (about 2 h; +2 h if the dose fallback runs)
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
python -m scripts.arm_e.run_stage precheck mistral
