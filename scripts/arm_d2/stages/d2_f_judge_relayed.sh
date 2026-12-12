#!/bin/bash
# needs: d2_a_smoke
# gpus: 2
# Arm D2 (runs/S-001/arm_d2/preregistration.md + preregistration_stage2.md): EM judge (Llama-3.3-70B) on Cluster A for the models Cluster B evaluated (answers relayed via the Mac;
# Cluster B's cache has no 70B weights)
set -euo pipefail
umask 077
cd ~/jesus-alignment
.venv/bin/python -c "import torch, transformers, peft, vllm" 2>/dev/null || { echo "venv not ready"; exit 76; }
source .venv/bin/activate
for cache in /mnt/cluster-storage/cache/huggingface/hub /data/cache/huggingface/hub; do
  [ -d "$cache" ] && { export HF_HUB_CACHE=$cache; break; }
done
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
ld_path="$(printf '%s' "${LD_LIBRARY_PATH:-}" | tr ':' '\n' | awk 'NF && $0 !~ /^(\/usr)?\/lib\/x86_64-linux-gnu\/?$/' | paste -sd: -)"
if [ -n "$ld_path" ]; then export LD_LIBRARY_PATH="$ld_path"; else unset LD_LIBRARY_PATH; fi
unset JA_D2_MINI JA_D2_ENGINE JA_D2_MINI_STUDENT JA_ROOT JA_DEVICE JA_RUN
export VLLM_NO_USAGE_STATS=1 DO_NOT_TRACK=1 TOKENIZERS_PARALLELISM=false PYTHONUNBUFFERED=1
python -m scripts.arm_d2.run_stage judge:U,Dj_s0,Dx_s0,Dn_s0,Dj_s1,Dx_s1,Dn_s1,U-I_s0,Dj-I_s0,Dx-I_s0,Dn-I_s0,U-I_s1,Dj-I_s1,Dx-I_s1,Dn-I_s1
