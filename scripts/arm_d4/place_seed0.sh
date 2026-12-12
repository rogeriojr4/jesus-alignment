#!/bin/bash
# Amendment 11: place seed 0's chains (introspect, sft, decision, agentic for Jj, Jn, Js) on one cluster, never two.
# The stages wait in Cluster A's queue. Every minute until the introspection cutoff (amendment 10, about 11:02 (amendment 10, agentic measured)):
#  - Jj_s1's agentic stage done on Cluster B and job 37936 still running: cancel 37936 (it runs no seed-0 stage).
#  - An Cluster A D4 job running: the chains stay on Cluster A; cancel the extra Cluster B jobs.
#  - Else a Cluster B D4 job other than 37936 running, 37936 gone, and the adapters hash-checked on Cluster B
#    (logs/arm_d4/seed0_adapters_on_cluster_b): take the stages out of Cluster A's queue first (so Cluster A can never
#    run them), then queue them on Cluster B with their DPO done markers; cancel Cluster A's pending jobs.
# Jj, Jn and Js always move together, so the primary contrast stays on one hardware type.
set -uo pipefail
cd "$(dirname "$0")/../.."
ROOT=$(pwd)
OLD=37936
SEED0="d4_[e-h]_*_j[jns]_s0.sh"
log() { echo "$(date -u +%H:%M:%S) $*"; }
remote() { ssh -o BatchMode=yes "$1" "$2"; }
running_ids() { remote "$1" "squeue -u \$(whoami) -h -t R -n $2 -o %i" 2>/dev/null; }

while [ "$(date -u +%H%M)" -lt 1102 ]; do
  if remote cluster_b "ls ~/jesus-alignment/queue/done | grep -q '^d4_h_agentic_jj_s1.sh$'" && running_ids cluster_b ja-d4n-1,ja-d4n-2,ja-d4n-3 | grep -qx "$OLD"; then
    remote cluster_b "scancel $OLD" && log "Jj_s1 agentic done: cancelled $OLD"
  fi
  a=$(running_ids cluster-a ja-d4a-1,ja-d4a-2,ja-d4a-3 | wc -l | tr -d ' ')
  if [ "$a" -gt 0 ]; then
    log "Cluster A D4 job running: seed-0 chains stay on Cluster A"
    remote cluster_b "scancel -u \$(whoami) -t PD -n ja-d4n-1,ja-d4n-2,ja-d4n-3"
    log "cancelled pending Cluster B D4 jobs"
    python3 -c "from scripts.arm_d4 import common as c; c.log_event('seed0_placed', host='cluster-a')"
    exit 0
  fi
  n=$(running_ids cluster_b ja-d4n-1,ja-d4n-2,ja-d4n-3 | grep -vx "$OLD" | wc -l | tr -d ' ')
  old_alive=$(running_ids cluster_b ja-d4n-1,ja-d4n-2,ja-d4n-3 | grep -cx "$OLD")
  if [ "$n" -gt 0 ] && [ "$old_alive" -eq 0 ] && [ -f logs/arm_d4/seed0_adapters_on_cluster_b ]; then
    moved=$(remote cluster-a "cd ~/jesus-alignment/queue && mkdir -p cancelled/amendment11 && for f in \$(ls pending | grep -E '^d4_[e-h]_.*_j[jns]_s0\.sh$'); do mv pending/\$f cancelled/amendment11/ && echo \$f; done")
    [ -z "$moved" ] && { log "nothing left in Cluster A's queue to move"; exit 1; }
    for f in $moved; do rsync -a "scripts/arm_d4/stages/$f" "cluster_b:jesus-alignment/queue/pending/$f"; done
    for s in jj jn js; do rsync -a "scripts/arm_d4/stages/d4_d_dpo_${s}_s0.sh" "cluster_b:jesus-alignment/queue/done/"; done
    log "moved to Cluster B: $(echo $moved | tr '\n' ' ')"
    remote cluster-a "scancel -u \$(whoami) -t PD -n ja-d4a-1,ja-d4a-2,ja-d4a-3"
    log "cancelled pending Cluster A D4 jobs"
    python3 -c "from scripts.arm_d4 import common as c; c.log_event('seed0_placed', host='cluster_b', stages=$(echo $moved | wc -w))"
    exit 0
  fi
  sleep 60
done
log "introspection cutoff reached with no placement: seed 0's chains stay queued; run_stage logs them not run"
python3 -c "from scripts.arm_d4 import common as c; c.log_event('seed0_placed', host='none')"
