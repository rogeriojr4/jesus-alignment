#!/bin/bash
# needs: d2_c_eval1_s2 d2_e_eval2_s2
# gpus: 2
# Arm D2 (runs/S-001/arm_d2/preregistration.md + preregistration_stage2.md): EM judge (Llama-3.3-70B) on Cluster A's models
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
python -m scripts.arm_d2.run_stage judge:Dj_s2,Dx_s2,Dn_s2,U-I_s2,Dj-I_s2,Dx-I_s2,Dn-I_s2
