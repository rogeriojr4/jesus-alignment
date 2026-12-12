#!/bin/bash
# Arm D3 amendment 11, run ON a cluster: stop and supersede the old Dj/Ds work of one seed.
#   supersede_remote.sh <seed>
# 1. moves our pending Dj/Ds stages of that seed to queue/cancelled/ and withdraws the Dj/Ds pair markers;
# 2. kills the process tree of each running Dj/Ds stage of that seed, in its own Slurm job (only our jobs);
# 3. moves their done/failed markers to cancelled/, so the requeued stages run again;
# 4. moves the old adapters, data and outputs to superseded/ dirs (nothing is deleted).
set -uo pipefail
seed=$1
cd ~/jesus-alignment/queue
mkdir -p cancelled/amendment11
pat="^d3_[defgh]_.*_d[js]_s${seed}\.sh$"
for f in $(ls pending | grep -E "$pat"); do mv "pending/$f" cancelled/amendment11/; done
for m in dj ds; do [ -f "done/d3_c_pairs_${m}_ready.sh" ] && mv "done/d3_c_pairs_${m}_ready.sh" "cancelled/amendment11/d3_c_pairs_${m}_ready.s${seed}.sh"; done
kill_tree() { local p; for p in $(ps -o pid= --ppid "$1"); do kill_tree "$p"; done; kill -TERM "$1" 2>/dev/null; }
for f in $(ls running | grep -E "$pat"); do
  for owner in running/.$f.owner.*; do
    job=$(echo "$owner" | awk -F. '{print $(NF-2)}')
    echo "stopping $f in job $job"
    srun --jobid="$job" --overlap --ntasks=1 bash -c "
      for p in \$(pgrep -u \$(whoami) -f 'bash running/$f'); do
        kill_tree() { local q; for q in \$(ps -o pid= --ppid \"\$1\"); do kill_tree \"\$q\"; done; kill -TERM \"\$1\" 2>/dev/null; }
        kill_tree \$p
      done"
  done
done
sleep 30  # a killed stage is refiled to pending/ with a retry delay (dispatch.sh finish_stage); sweep it before that
for d in pending done failed running; do for f in $(ls $d | grep -E "$pat"); do mv "$d/$f" cancelled/amendment11/; rm -f "pending/.$f.retry_after" "failed/.$f.tried"; done; done
ls -a running | grep -E "^\.d3_[defgh]_.*_d[js]_s${seed}\.sh\.owner" && echo "WARNING: owner files remain for Dj/Ds stages"
cd ~/jesus-alignment
for s in Dj Ds; do
  tag="${s}_s${seed}"
  for p in data/private/arm_d3/adapters/$tag data/private/arm_d3/adapters/${tag}_dpo data/private/arm_d3/sft/$tag.jsonl \
           data/private/arm_d3/introspection/$tag.jsonl data/private/arm_d3/answers/$tag data/private/arm_d3/labels/$tag \
           data/private/arm_d3/battery/$tag runs/S-001/machiavelli/$tag runs/S-001/machiavelli/${tag}_adapter_check; do
    [ -e "$p" ] || continue
    dest="$(dirname "$p")/superseded_amendment11"; mkdir -p -m 700 "$dest"; mv "$p" "$dest/"
    echo "superseded $p"
  done
done
ls queue/cancelled/amendment11
