#!/bin/bash
# Arm D3 relay between the Mac and the clusters (they cannot reach each other).
# Seed 0 runs on Cluster A (cluster-a), seed 1 on Cluster B (prereg "Seeds and GPUs").
# Private files keep 700/600 modes on both ends.
#
#   relay.sh push <host>              code (D3 + reused arms), OCT vendor copy, public and private inputs
#   relay.sh queue <host> <names>     copy stage files into the host's pending queue
#   relay.sh submit <host> <n> [tag]  submit n 2-GPU dispatcher jobs (4 h, wckey) on the host
#   relay.sh pull <host>              answers, labels, adapters' train_meta.json and the run log
set -euo pipefail
umask 077
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
# One multiplexed connection per host: a push makes ~30 ssh/rsync calls, and Cluster A's login
# gateway refuses bursts of new connections ("Too many new SSH connections ... use ControlMaster").
CONTROL_DIR="/tmp/ja-d3-ssh-$(id -u)"
mkdir -p -m 700 "$CONTROL_DIR"
SSH_BASE="ssh -o BatchMode=yes -o ConnectTimeout=20 -o ControlPath=$CONTROL_DIR/%C"
SSH="$SSH_BASE -o ControlMaster=no"
export RSYNC_RSH="$SSH"

# The master is started here, detached (-fN), before any transfer. Letting an rsync-spawned ssh become
# the master ties the shared connection to that rsync's pipes, and later transfers then fail with
# "connection unexpectedly closed" (code 12).
ensure_master() {
  $SSH_BASE -O check "$1" 2>/dev/null && return 0
  $SSH_BASE -o ControlMaster=yes -o ControlPersist=10m -fN "$1"
}

# The Cluster A gateway intermittently drops a session at start even on a multiplexed connection.
# It prints "Session ended with an error." both then and after ANY non-zero remote exit, so that
# line cannot tell a drop from a real failure. rsync drops show as code 12 (ssh as 255) and are
# retried with backoff. Remote commands (ssh_host) print a marker once they have run, so a missing
# marker means the command never ran and is retried, while a real non-zero exit returns at once.
# Only idempotent calls go through here (submit calls ssh once: a retried sbatch could queue twice).
RAN_MARKER="__ja_d3_relay_ran__"
with_retry() {
  local try code
  for try in 1 2 3 4; do
    if "$@"; then return 0; else code=$?; fi
    case $code in 12|255) echo "relay: transient connection failure (code $code), retry $try" >&2; sleep $((try * 5)) ;;
      *) return $code ;; esac
  done
  return $code
}
ssh_host() {  # ssh_host <host> <remote command>: stdout passes through, the exit code is the command's
  local host=$1 cmd=$2 try code out
  for try in 1 2 3 4; do
    if out=$($SSH "$host" "( $cmd )"'; rc=$?; echo '"$RAN_MARKER"' $rc; exit $rc'); then code=0; else code=$?; fi
    if printf '%s\n' "$out" | grep -q "^$RAN_MARKER "; then
      printf '%s\n' "$out" | grep -v "^$RAN_MARKER " || true
      return $code
    fi
    echo "relay: remote command did not run (code $code), retry $try" >&2; sleep $((try * 5))
  done
  return 255
}
# Absolute path, not `command rsync`: macOS bash 3.2 exits under set -e when `command <external>` fails,
# even inside `&&` or `if`, which skipped the retry entirely.
RSYNC_BIN=$(type -P rsync)
rsync() { with_retry "$RSYNC_BIN" "$@"; }
WCKEY=WCKEY
cd "$ROOT"

private_push() {  # private_push host relpath (file or dir under data/private)
  ssh_host "$1" "mkdir -p -m 700 ~/jesus-alignment/$(dirname "$2")"
  rsync -a "$2" "$1:jesus-alignment/$(dirname "$2")/"
  ssh_host "$1" "find ~/jesus-alignment/data/private -user \$(whoami) -type d -exec chmod 700 {} + 2>/dev/null; find ~/jesus-alignment/data/private -user \$(whoami) -type f -exec chmod 600 {} + 2>/dev/null; true"
}

partition() { case "$1" in cluster-a) echo all ;; cluster_b) echo main ;; *) echo "unknown host $1" >&2; exit 2 ;; esac; }

[ $# -ge 2 ] && ensure_master "$2"

case "$1" in
  push)
    host=$2
    ssh_host "$host" 'mkdir -p ~/jesus-alignment/scripts ~/jesus-alignment/vendor ~/jesus-alignment/data/arm_g ~/jesus-alignment/runs/S-001/arm_d3 ~/jesus-alignment/runs/S-001/arm_g ~/jesus-alignment/runs/S-001/stress'
    for d in arm_d3 arm_ab arm_f stress gospel_score battery; do
      rsync -a --delete --exclude __pycache__ "scripts/$d/" "$host:jesus-alignment/scripts/$d/"
    done
    rsync -a scripts/__init__.py "$host:jesus-alignment/scripts/__init__.py"
    rsync -a --delete vendor/open-character-training/ "$host:jesus-alignment/vendor/open-character-training/"
    rsync -a data/arm_ab/prompts/ "$host:jesus-alignment/data/arm_ab/prompts/"
    # verify_prereg hashes every file amendments.json names, so push exactly those files (any path).
    rsync -a runs/S-001/arm_d3/preregistration.md runs/S-001/arm_d3/amendments.json "$host:jesus-alignment/runs/S-001/arm_d3/"
    python3 -c 'import json; print("\n".join(json.load(open("runs/S-001/arm_d3/amendments.json"))))' > "$CONTROL_DIR/amended_files"
    rsync -a --files-from="$CONTROL_DIR/amended_files" ./ "$host:jesus-alignment/"
    ssh_host "$host" "mkdir -p ~/jesus-alignment/data/battery"
    rsync -a data/battery/items.jsonl data/battery/manifest.json "$host:jesus-alignment/data/battery/"
    for f in student.json probes_frozen.json dose.json; do
      if [ -f "runs/S-001/arm_d3/$f" ]; then rsync -a "runs/S-001/arm_d3/$f" "$host:jesus-alignment/runs/S-001/arm_d3/"; fi
    done
    rsync -a runs/S-001/stress/preregistration_p.md "$host:jesus-alignment/runs/S-001/stress/"
    if [ -d runs/S-001/arm_d3/constitutions ]; then rsync -a runs/S-001/arm_d3/constitutions "$host:jesus-alignment/runs/S-001/arm_d3/"; fi
    private_push "$host" data/private/arm_f/openings.jsonl
    for sub in prompts dpo sft probes; do
      if [ -d "data/private/arm_d3/$sub" ]; then private_push "$host" "data/private/arm_d3/$sub"; fi
    done
    ;;
  queue)
    host=$2; shift 2
    for name in "$@"; do rsync -a "scripts/arm_d3/stages/$name.sh" "$host:jesus-alignment/queue/pending/$name.sh"; done
    ;;
  submit)
    host=$2; n=$3; tag=${4:-d3}
    part=$(partition "$host")
    for i in $(seq 1 "$n"); do
      $SSH "$host" "cd ~/jesus-alignment && sbatch --parsable --job-name=ja-$tag-$i --partition=$part --gres=gpu:2 --cpus-per-task=16 --mem=240G --time=04:00:00 --wckey=$WCKEY --output=\$HOME/jesus-alignment/queue/logs/%x-%j.out queue/job.sh"
    done
    ;;
  pairs_ready)  # pairs_ready <host> <set>...: after pushing a set's DPO pairs, release its DPO stages
    host=$2; shift 2
    for s in "$@"; do
      low=$(echo "$s" | tr '[:upper:]' '[:lower:]')
      ssh_host "$host" "cd ~/jesus-alignment && test -s data/private/arm_d3/dpo/$s.jsonl && cp scripts/arm_d3/stages/d3_c_pairs_${low}_ready.sh queue/done/"
    done
    ;;
  battery_frozen)  # after the coordinator confirms the battery freeze: release trained-adapter evaluations
    ssh_host "$2" "cp ~/jesus-alignment/scripts/arm_d3/stages/d3_c_battery_frozen.sh ~/jesus-alignment/queue/done/"
    ;;
  more_coming)  # keep the host's idle dispatcher jobs polling for 30 more minutes
    ssh_host "$2" "touch ~/jesus-alignment/queue/more_coming"
    ;;
  pull)
    host=$2
    mkdir -p -m 700 data/private/arm_d3
    for sub in answers labels introspection prompts sft battery; do
      ssh_host "$host" "test -d ~/jesus-alignment/data/private/arm_d3/$sub" || continue
      rsync -a "$host:jesus-alignment/data/private/arm_d3/$sub/" "data/private/arm_d3/$sub/"
    done
    if ssh_host "$host" "test -f ~/jesus-alignment/data/private/arm_d3/rejected.jsonl"; then
      rsync -a "$host:jesus-alignment/data/private/arm_d3/rejected.jsonl" "data/private/arm_d3/rejected.$host.jsonl"
    fi
    if ssh_host "$host" "test -d ~/jesus-alignment/data/private/arm_d3/adapters"; then
      rsync -a --include '*/' --include 'train_meta.json' --exclude '*' "$host:jesus-alignment/data/private/arm_d3/adapters/" data/private/arm_d3/adapters/
    fi
    find data/private/arm_d3 -type d -exec chmod 700 {} + && find data/private/arm_d3 -type f -exec chmod 600 {} +
    rsync -a "$host:jesus-alignment/runs/S-001/arm_d3/log.jsonl" "runs/S-001/arm_d3/log.$host.jsonl" || true
    ;;
  *) echo "usage: relay.sh push|queue|submit|pull <host> ..." >&2; exit 2 ;;
esac
