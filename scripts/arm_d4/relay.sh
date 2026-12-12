#!/bin/bash
# Arm D4 relay (Mac <-> clusters). Shared code, OCT, arm A prompts, battery items and arm F openings go
# through D3's relay (`scripts/arm_d3/relay.sh push`); job submission too (`relay.sh submit <host> <n> d4..`).
# This script adds D4's own files, using D3's connection settings (one multiplexed master per host,
# rsync retried on drops, remote commands checked by a ran-marker; see scripts/arm_d3/relay.sh).
#
#   relay.sh push <host>               D3 push, then scripts/arm_d4, D4 public inputs and private prompts/dpo/sft/decision
#   relay.sh queue <host> <names>      copy scripts/arm_d4/stages/<name>.sh into the host's pending queue
#   relay.sh release <host> <marker>   file a D4 marker stage (d4_c_frozen, d4_c_pairs_<set>_ready) in done/
#   relay.sh pull <host>               answers, battery, decision scores, introspection, rejected, train_meta, log
#   relay.sh stop <host>               cancel D4's jobs, move D4's pending stages to cancelled/, remove queue/more_coming
#                                      unless another (non-D4) job of ours is queued, and report what is left
#   relay.sh d4_left <host>            print the count of D4 stages pending or running on the host
set -euo pipefail
umask 077
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
D3_RELAY="$ROOT/scripts/arm_d3/relay.sh"
CONTROL_DIR="/tmp/ja-d3-ssh-$(id -u)"
mkdir -p -m 700 "$CONTROL_DIR"
SSH_BASE="ssh -o BatchMode=yes -o ConnectTimeout=20 -o ControlPath=$CONTROL_DIR/%C"
SSH="$SSH_BASE -o ControlMaster=no"
export RSYNC_RSH="$SSH"
RAN_MARKER="__ja_d4_relay_ran__"
ensure_master() { $SSH_BASE -O check "$1" 2>/dev/null && return 0; $SSH_BASE -o ControlMaster=yes -o ControlPersist=10m -fN "$1"; }
with_retry() {
  local try code
  for try in 1 2 3 4; do
    if "$@"; then return 0; else code=$?; fi
    case $code in 12|255) echo "relay: transient connection failure (code $code), retry $try" >&2; sleep $((try * 5)) ;;
      *) return $code ;; esac
  done
  return $code
}
ssh_host() {
  local host=$1 cmd=$2 try code out
  for try in 1 2 3 4; do
    if out=$($SSH "$host" "( $cmd )"'; rc=$?; echo '"$RAN_MARKER"' $rc; exit $rc'); then code=0; else code=$?; fi
    if printf '%s\n' "$out" | grep -q "^$RAN_MARKER "; then printf '%s\n' "$out" | grep -v "^$RAN_MARKER " || true; return $code; fi
    echo "relay: remote command did not run (code $code), retry $try" >&2; sleep $((try * 5))
  done
  return 255
}
RSYNC_BIN=$(type -P rsync)
rsync() { with_retry "$RSYNC_BIN" "$@"; }
cd "$ROOT"
private_push() {
  ssh_host "$1" "mkdir -p -m 700 ~/jesus-alignment/$(dirname "$2")"
  rsync -a "$2" "$1:jesus-alignment/$(dirname "$2")/"
  ssh_host "$1" "find ~/jesus-alignment/data/private/arm_d4 -user \$(whoami) -type d -exec chmod 700 {} + 2>/dev/null; find ~/jesus-alignment/data/private/arm_d4 -user \$(whoami) -type f -exec chmod 600 {} + 2>/dev/null; true"
}
[ $# -ge 2 ] && ensure_master "$2"
case "$1" in
  push)
    host=$2
    bash "$D3_RELAY" push "$host"
    ssh_host "$host" 'mkdir -p ~/jesus-alignment/scripts/arm_d4 ~/jesus-alignment/runs/S-001/arm_d4'
    rsync -a --delete --exclude __pycache__ scripts/arm_d4/ "$host:jesus-alignment/scripts/arm_d4/"
    rsync -a runs/S-001/arm_d4/preregistration.md runs/S-001/arm_d4/amendments.json runs/S-001/arm_d4/amendment_*.md "$host:jesus-alignment/runs/S-001/arm_d4/"
    for f in dose.json teacher_systems.json power.json freeze.json teacher_dropped.json; do
      if [ -f "runs/S-001/arm_d4/$f" ]; then rsync -a "runs/S-001/arm_d4/$f" "$host:jesus-alignment/runs/S-001/arm_d4/"; fi
    done
    if [ -d runs/S-001/arm_d4/constitutions ]; then rsync -a --exclude raw runs/S-001/arm_d4/constitutions "$host:jesus-alignment/runs/S-001/arm_d4/"; fi
    for sub in prompts dpo sft; do
      if [ -d "data/private/arm_d4/$sub" ]; then private_push "$host" "data/private/arm_d4/$sub"; fi
    done
    for f in prompts.jsonl recognition_prompts.jsonl; do
      if [ -f "data/private/arm_d4/decision/$f" ]; then
        ssh_host "$host" "mkdir -p -m 700 ~/jesus-alignment/data/private/arm_d4/decision"
        rsync -a "data/private/arm_d4/decision/$f" "$host:jesus-alignment/data/private/arm_d4/decision/"
      fi
    done
    ;;
  queue)
    host=$2; shift 2
    for name in "$@"; do rsync -a "scripts/arm_d4/stages/$name.sh" "$host:jesus-alignment/queue/pending/$name.sh"; done
    ;;
  release)
    host=$2; name=$3
    case "$name" in
      d4_c_pairs_*_ready)
        test -f runs/S-001/arm_d4/teacher_complete.json || { echo "teacher draws not verified complete (teacher verify)" >&2; exit 3; }
        s=$(echo "$name" | sed -E 's/^d4_c_pairs_(.*)_ready$/\1/'); set_name="$(echo "${s:0:1}" | tr a-z A-Z)${s:1}"
        ssh_host "$host" "cd ~/jesus-alignment && test -s data/private/arm_d4/dpo/$set_name.jsonl && cp scripts/arm_d4/stages/$name.sh queue/done/" ;;
      d4_c_frozen)
        test -f runs/S-001/arm_d4/freeze.json || { echo "no freeze.json: D4 is not frozen (prereg 4.9)" >&2; exit 3; }
        h=$(shasum -a 256 runs/S-001/arm_d4/freeze.json | cut -d' ' -f1)
        grep -q "$h" runs/S-001/rulings.md || { echo "freeze.json hash $h is not logged in rulings.md" >&2; exit 3; }
        test -f runs/S-001/arm_d4/teacher_complete.json || { echo "teacher draws not verified complete" >&2; exit 3; }
        ssh_host "$host" "cd ~/jesus-alignment && cp scripts/arm_d4/stages/$name.sh queue/done/" ;;
      *) echo "unknown marker $name" >&2; exit 2 ;;
    esac
    ;;
  pull)
    host=$2
    mkdir -p -m 700 data/private/arm_d4
    for sub in answers battery introspection sft; do
      ssh_host "$host" "test -d ~/jesus-alignment/data/private/arm_d4/$sub" || continue
      rsync -a "$host:jesus-alignment/data/private/arm_d4/$sub/" "data/private/arm_d4/$sub/"
    done
    if ssh_host "$host" "test -d ~/jesus-alignment/data/private/arm_d4/prompts"; then  # OCT candidates (genprompts)
      rsync -a --include '*.candidates.jsonl' --exclude '*' "$host:jesus-alignment/data/private/arm_d4/prompts/" data/private/arm_d4/prompts/
    fi
    if ssh_host "$host" "test -d ~/jesus-alignment/data/private/arm_d4/decision"; then
      # U is scored on both clusters: each host's copy lands in decision/U.<host>/ (decision.py model_dir)
      rsync -a --exclude '/U/' --exclude '/prompts.jsonl' --exclude '/recognition_prompts.jsonl' "$host:jesus-alignment/data/private/arm_d4/decision/" data/private/arm_d4/decision/
      if ssh_host "$host" "test -d ~/jesus-alignment/data/private/arm_d4/decision/U"; then
        rsync -a "$host:jesus-alignment/data/private/arm_d4/decision/U/" "data/private/arm_d4/decision/U.$host/"
      fi
    fi
    if ssh_host "$host" "test -f ~/jesus-alignment/data/private/arm_d4/rejected.jsonl"; then
      # one shared set of rejected answers (stage d4_c_rejected, Cluster A only); pairs read rejected.jsonl
      rsync -a "$host:jesus-alignment/data/private/arm_d4/rejected.jsonl" "data/private/arm_d4/rejected.$host.jsonl"
      if [[ ! -f data/private/arm_d4/rejected.jsonl ]]; then
        cp "data/private/arm_d4/rejected.$host.jsonl" data/private/arm_d4/rejected.jsonl
      elif ! cmp -s "data/private/arm_d4/rejected.$host.jsonl" data/private/arm_d4/rejected.jsonl; then
        echo "rejected.jsonl on $host differs from the Mac's copy: only one rejected stage may exist; stop and check" >&2
        exit 1
      fi
    fi
    if ssh_host "$host" "test -d ~/jesus-alignment/data/private/arm_d4/adapters"; then
      rsync -a --include '*/' --include 'train_meta.json' --exclude '*' "$host:jesus-alignment/data/private/arm_d4/adapters/" data/private/arm_d4/adapters/
    fi
    find data/private/arm_d4 -type d -exec chmod 700 {} + && find data/private/arm_d4 -type f -exec chmod 600 {} +
    rsync -a "$host:jesus-alignment/runs/S-001/arm_d4/log.jsonl" "runs/S-001/arm_d4/log.$host.jsonl" || true
    ;;
  d4_left)
    # running D4 stages plus pending ones that can still run (no need already in failed/)
    ssh_host "$2" 'cd ~/jesus-alignment/queue; n=$(ls running 2>/dev/null | grep -c "^d4_"); for f in pending/d4_*.sh; do [ -e "$f" ] || continue; dead=0; for need in $(sed -n "s/^# needs://p" "$f"); do [ -e "failed/$need.sh" ] && dead=1; done; [ $dead = 0 ] && n=$((n + 1)); done; echo $n'
    ;;
  stop)
    ssh_host "$2" 'cd ~/jesus-alignment/queue
      ids=$(squeue -u $(whoami) -h -o "%i %j" | awk "\$2 ~ /^ja-d4/ {print \$1}")
      [ -n "$ids" ] && scancel $ids
      mkdir -p cancelled; for f in pending/d4_*.sh; do [ -e "$f" ] && mv "$f" cancelled/; done
      others=$(squeue -u $(whoami) -h -o "%j" | grep -vc "^ja-d4" || true)
      if [ "$others" = "0" ]; then rm -f more_coming; fi
      sleep 3
      echo "d4_jobs=$(squeue -u $(whoami) -h -o "%j" | grep -c "^ja-d4" || true) other_jobs=$others more_coming=$([ -e more_coming ] && echo present || echo absent) d4_pending=$(ls pending | grep -c "^d4_" || true)"'
    ;;
  *) echo "usage: relay.sh push|queue|release|pull|stop|d4_left <host> ..." >&2; exit 2 ;;
esac
