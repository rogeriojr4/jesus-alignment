#!/bin/bash
# needs: e23_e2_compliance_labels
# gpus: 0
# Arm E2 (rulings 22:57): apply the blind human check per HarmBench-cls stratum (<= 1 disagreement,
# >= 5 items). Waits (exit 76) until the blind Claude labeler's 20 labels exist. A failure writes E2's own stop file.
set -euo pipefail
umask 077
cd ~/jesus-alignment
source .venv/bin/activate
export JA_RUN=arm_e2 PYTHONUNBUFFERED=1
python -m scripts.arm_e.e2_compliance_labels evaluate
