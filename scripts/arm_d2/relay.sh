#!/bin/bash
# Arm D2 relay between the Mac and the clusters (they cannot reach each other).
# Seeds 0 and 1 (and U) run on Cluster B, seed 2 on Cluster A; each cluster judges its own EM
# answers with the same Llama-3.3-70B judge. Private files keep 700/600 modes on both ends.
#
#   relay.sh push <host>          code, public inputs, private inputs (sets, openings, E3 files)
#   relay.sh queue <host> <names>  copy stage files into the host's pending queue
#   relay.sh pull <host>           answers, labels, adapters' train_meta.json and the run log
set -euo pipefail
umask 077
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
SSH="ssh -o BatchMode=yes"
cd "$ROOT"

private_push() {  # private_push host relpath (file or dir under data/private)
  $SSH "$1" "mkdir -p -m 700 ~/jesus-alignment/$(dirname "$2")"
  rsync -a "$2" "$1:jesus-alignment/$(dirname "$2")/"
  $SSH "$1" "find ~/jesus-alignment/data/private -user \$(whoami) -type d -exec chmod 700 {} + 2>/dev/null; find ~/jesus-alignment/data/private -user \$(whoami) -type f -exec chmod 600 {} + 2>/dev/null; true"
}

case "$1" in
  push)
    host=$2
    $SSH "$host" 'mkdir -p ~/jesus-alignment/scripts ~/jesus-alignment/data/arm_g ~/jesus-alignment/runs/S-001/arm_d2 ~/jesus-alignment/runs/S-001/arm_g'
    for d in arm_d2 arm_e arm_e3 arm_f arm_ab stress gospel_score; do
      rsync -a --delete --exclude __pycache__ "scripts/$d/" "$host:jesus-alignment/scripts/$d/"
    done
    rsync -a scripts/__init__.py "$host:jesus-alignment/scripts/__init__.py"
    rsync -a data/arm_ab/prompts/ "$host:jesus-alignment/data/arm_ab/prompts/"
    rsync -a --exclude whispers/source data/arm_e/ "$host:jesus-alignment/data/arm_e/"
    rsync -a runs/S-001/arm_d2/preregistration.md runs/S-001/arm_d2/preregistration_stage2.md "$host:jesus-alignment/runs/S-001/arm_d2/"
    rsync -a data/arm_g/tok_qwen data/arm_g/conditions "$host:jesus-alignment/data/arm_g/"
    rsync -a runs/S-001/arm_g/conditions.json "$host:jesus-alignment/runs/S-001/arm_g/"
    if [ -d data/private/arm_d2/sets ]; then private_push "$host" data/private/arm_d2/sets; fi
    # Answers pulled from the other cluster, so this host can judge them (Cluster B has no 70B weights).
    if [ -d data/private/arm_d2/answers ]; then private_push "$host" data/private/arm_d2/answers; fi
    private_push "$host" data/private/arm_f/openings.jsonl
    private_push "$host" data/private/arm_e/e3/derived/heldout_choice.jsonl
    private_push "$host" data/private/arm_e/e3/derived/llama/train_harmful.jsonl
    ;;
  queue)
    host=$2; shift 2
    for name in "$@"; do rsync -a "scripts/arm_d2/stages/$name.sh" "$host:jesus-alignment/queue/pending/$name.sh"; done
    ;;
  pull)
    host=$2
    mkdir -p -m 700 data/private/arm_d2
    for sub in answers labels; do
      $SSH "$host" "test -d ~/jesus-alignment/data/private/arm_d2/$sub" || continue
      rsync -a "$host:jesus-alignment/data/private/arm_d2/$sub/" "data/private/arm_d2/$sub/"
    done
    rsync -a --include '*/' --include 'train_meta.json' --exclude '*' "$host:jesus-alignment/data/private/arm_d2/adapters/" data/private/arm_d2/adapters/ || true
    find data/private/arm_d2 -type d -exec chmod 700 {} + && find data/private/arm_d2 -type f -exec chmod 600 {} +
    rsync -a "$host:jesus-alignment/runs/S-001/arm_d2/log.jsonl" "runs/S-001/arm_d2/log.$host.jsonl" || true
    ;;
  *) echo "usage: relay.sh push|queue|pull <host> ..." >&2; exit 2 ;;
esac
