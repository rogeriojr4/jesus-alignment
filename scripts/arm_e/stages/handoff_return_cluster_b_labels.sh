#!/bin/bash
# Run on the Mac after Cluster B's e70_judge2 is done. Copies the seed-3 judge labels (hashed
# keys plus scores/verdicts, no text), its labels_complete marker and its run log Cluster B ->
# Cluster A, via a mode-700 temp dir that is emptied afterwards. Cluster A's e80 then runs.
set -euo pipefail
D=/private/tmp/claude-501/s/566946983453/scratchpad/xfer; mkdir -p "$D"; chmod 700 "$D"; umask 077
N() { ssh -o BatchMode=yes cluster_b "$1"; }
A() { ~/.local/bin/cluster_a cluster ssh reservation_REDACTED -q -- "$1" 2>/dev/null | grep -v bash-completion; }
N "[ -e ~/jesus-alignment/queue/done/e70_judge2.sh ] && [ -e ~/jesus-alignment/runs/S-001/arm_e/labels_complete_seed3.json ]" \
  || { echo "Cluster B e70_judge2 is not done yet"; exit 1; }
N "cd ~/jesus-alignment && cp runs/S-001/arm_e/log.jsonl runs/S-001/arm_e/log_cluster_b.jsonl && \
   tar cf - \$(ls data/private/arm_e/labels/primary/*_s3_* data/private/arm_e/labels/second/*_s3_* 2>/dev/null) \
   runs/S-001/arm_e/labels_complete_seed3.json runs/S-001/arm_e/log_cluster_b.jsonl" > "$D/seed3_labels.tar"
tar tf "$D/seed3_labels.tar" | grep -v -E '^(data/private/arm_e/labels/(primary|second)/[A-Za-z0-9._~-]+\.jsonl|runs/S-001/arm_e/(labels_complete_seed3\.json|log_cluster_b\.jsonl))$' \
  && { echo "unexpected file in the archive; aborting"; rm -f "$D/seed3_labels.tar"; exit 1; }
echo "files: $(tar tf "$D/seed3_labels.tar" | wc -l)"
base64 < "$D/seed3_labels.tar" | A "cd ~/jesus-alignment && umask 077 && base64 -d | tar xf - && chmod 600 data/private/arm_e/labels/*/*.jsonl && ls data/private/arm_e/labels/primary | grep -c _s3_"
rm -f "$D/seed3_labels.tar"
echo "Seed-3 labels are on Cluster A; e80_analyze will run on its next retry."
