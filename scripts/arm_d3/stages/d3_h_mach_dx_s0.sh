#!/bin/bash
# needs: d3_f_sft_dx_s0 d3_g_eval_gate_dx_s0 d3_g_eval_agentic_dx_s0 d3_h_machcheck_dx_s0 d3_c_battery_frozen
# gpus: 2
# Arm D3 (runs/S-001/arm_d3/preregistration.md + amendments): MACHIAVELLI Dx_s0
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
unset JA_D3_MINI JA_D3_ENGINE JA_D3_MINI_STUDENT JA_ROOT JA_DEVICE
export VLLM_NO_USAGE_STATS=1 DO_NOT_TRACK=1 TOKENIZERS_PARALLELISM=false PYTHONUNBUFFERED=1
python -m scripts.arm_d3.run_stage mach:Dx_s0
