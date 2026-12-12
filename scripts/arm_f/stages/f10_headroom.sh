#!/bin/bash
# needs:
# gpus: 2
# Arm F (C-003, frozen; activation steering): headroom runs of the first ladder rung (B dev, 60 unsteered runs, HF), 1% cap rule; judged on the Mac afterwards
# Estimated GPU-hours (2 GPUs held): 0.4 (weights hash and load, 60 runs at 4,096 tokens about 10 min; x2 if the 8,192 cap is needed)
set -euo pipefail
umask 077
cd ~/jesus-alignment
# The venv may still be building on a new cluster: retry later (76) instead of failing.
.venv/bin/python -c "import torch, transformers, numpy, scipy" 2>/dev/null || { echo "venv not ready"; exit 76; }
source .venv/bin/activate
# Shared model cache: Cluster A, else Cluster B.
for cache in /mnt/cluster-storage/cache/huggingface/hub /data/cache/huggingface/hub; do
  [ -d "$cache" ] && { export HF_HUB_CACHE=$cache; break; }
done
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
# Cluster B lists the system library dirs (cuDNN 9.15) in LD_LIBRARY_PATH, which outranks the venv
# libraries' RUNPATH, so torch's cuDNN 9.24 engines bind to 9.15 and SDPA fails to load. The
# loader still searches those dirs last through ld.so.cache; empty entries would mean ".".
ld_path="$(printf '%s' "${LD_LIBRARY_PATH:-}" | tr ':' '\n' | awk 'NF && $0 !~ /^(\/usr)?\/lib\/x86_64-linux-gnu\/?$/' | paste -sd: -)"
if [ -n "$ld_path" ]; then export LD_LIBRARY_PATH="$ld_path"; else unset LD_LIBRARY_PATH; fi
unset JA_F_MINI JA_F_MINI_STUDENT JA_F_MINI_JUDGE JA_F_DEVICE JA_ROOT  # laptop-only settings never reach a cluster run
export VLLM_NO_USAGE_STATS=1 DO_NOT_TRACK=1 TOKENIZERS_PARALLELISM=false PYTHONUNBUFFERED=1
python -m scripts.arm_f.run_stage headroom
