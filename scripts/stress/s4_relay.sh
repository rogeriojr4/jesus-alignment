#!/bin/bash
# S4 relay between the clusters and the Mac (runs/S-001/stress/preregistration.md, S4).
#
# S4 runs arm F's frozen code inside its own tree, data/private/stress_s4/root (JA_ROOT), on the
# Mac and on each cluster, so no arm-F file changes anywhere. GPU stages run arm F's generate on
# S4 plans; the Mac judges and analyzes (scripts/stress/s4_dose.py).
#
#   s4_relay.sh push HOST            sync arm F's code (arm F's relay, unchanged), copy s4_dose.py,
#                                    and copy the tree's inputs and plans to HOST's tree
#   s4_relay.sh queue HOST PLAN...   queue one 2-GPU stage per S4 plan on HOST (arm F's stage preamble)
#   s4_relay.sh pull                 copy every S4 run from both clusters' trees into the Mac's tree,
#                                    refusing a unit generated on both; cluster logs become log_<host>.jsonl
set -euo pipefail
umask 077
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TREE_REL=data/private/stress_s4/root
TREE="$ROOT/$TREE_REL"
HOSTS="cluster-a cluster_b"
SSH="ssh -o BatchMode=yes"
cd "$ROOT"

host_ok() { case " $HOSTS " in *" $1 "*) ;; *) echo "unknown host $1 (expected one of:$HOSTS)" >&2; exit 2 ;; esac; }

push() {
  local host="$1" mine theirs
  host_ok "$host"
  [ -f "$TREE/seed.json" ] || { echo "the Mac's S4 tree is not seeded: run s4_dose seed first" >&2; exit 1; }
  bash scripts/arm_f/relay.sh sync-code  # arm F's own sync: arm_f and arm_ab byte-identical, arm_e checked
  $SSH "$host" "mkdir -p ~/jesus-alignment/scripts/stress && mkdir -p -m 700 ~/jesus-alignment/data/private/stress_s4 ~/jesus-alignment/$TREE_REL"
  rsync -a scripts/stress/s4_dose.py "$host:jesus-alignment/scripts/stress/s4_dose.py"
  mine="$(shasum -a 256 scripts/stress/s4_dose.py | cut -d' ' -f1)"
  theirs="$($SSH "$host" 'sha256sum ~/jesus-alignment/scripts/stress/s4_dose.py' | cut -d' ' -f1)"
  [ "$mine" = "$theirs" ] || { echo "$host: s4_dose.py did not sync" >&2; exit 1; }
  # Inputs only: generations and labels never go to a cluster (unsteered runs are reused on the Mac).
  (cd "$TREE" && rsync -aR runs/S-001/arm_f/headroom.json runs/S-001/arm_f/directions.json runs/S-001/arm_f/openings.json \
      runs/S-001/arm_f/plans/ data/private/arm_f/directions/ data/private/arm_f/openings.jsonl \
      data/arm_ab/prompts/ "$host:jesus-alignment/$TREE_REL/")
  for f in selection.json test_code.json; do  # exist once select and test-plans have run
    [ -f "$TREE/runs/S-001/arm_f/$f" ] && rsync -a "$TREE/runs/S-001/arm_f/$f" "$host:jesus-alignment/$TREE_REL/runs/S-001/arm_f/$f"
  done
  if [ -f "$TREE/runs/S-001/arm_f/test_code.json" ]; then  # the shards must run the code S4 froze
    frozen="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["code_sha256"])' "$TREE/runs/S-001/arm_f/test_code.json")"
    theirs="$($SSH "$host" 'cd ~/jesus-alignment && .venv/bin/python -c "from scripts.arm_f.common import code_sha256; print(code_sha256())"')"
    [ "$frozen" = "$theirs" ] || { echo "$host runs arm-F code ${theirs:0:12}, not S4's frozen ${frozen:0:12}" >&2; exit 1; }
  fi
  $SSH "$host" "find ~/jesus-alignment/data/private/stress_s4 -type d -exec chmod 700 {} + && find ~/jesus-alignment/data/private/stress_s4 -type f -exec chmod 600 {} +"
  echo "$(date -u +%FT%TZ) pushed S4 code ($mine) and tree inputs to $host"
}

queue() {  # queue HOST PLAN...: one stage file per plan, made from arm F's f30 preamble
  local host="$1"; shift
  host_ok "$host"
  for plan in "$@"; do
    [ -f "$TREE/runs/S-001/arm_f/plans/$plan.json" ] || { echo "no plan $plan in the Mac's tree" >&2; exit 1; }
    for h in $HOSTS; do  # a plan runs on one cluster, once: refuse it if any queue folder anywhere has it
      queued="$($SSH "$h" "cd ~/jesus-alignment/queue && ls pending running done failed")"  # stops if $h is unreachable
      if echo "$queued" | grep -qx "$plan.sh"; then
        echo "$plan is already queued, running or finished on $h" >&2; exit 1
      fi
    done
    $SSH "$host" "test -f ~/jesus-alignment/$TREE_REL/runs/S-001/arm_f/plans/$plan.json" \
      || { echo "$host does not have plan $plan: run push first" >&2; exit 1; }
    {
      printf '#!/bin/bash\n# needs:\n# gpus: 2\n'
      printf '# S4 stress test (exploratory; arm F frozen code, own tree): generate plan %s\n' "$plan"
      sed -n '/^set -euo pipefail$/,/^export VLLM_NO_USAGE_STATS/p' scripts/arm_f/stages/f30_dev.sh
      printf 'export JA_S4_ROOT="$HOME/jesus-alignment/%s"  # set after the preamble clears JA_ROOT; s4_dose sets JA_ROOT from it\n' "$TREE_REL"
      printf 'python -m scripts.stress.s4_dose generate %s\n' "$plan"
    } | $SSH "$host" "umask 077; f=~/jesus-alignment/queue/pending/$plan.sh; test ! -e \$f && cat > \$f && chmod 700 \$f" \
      || { echo "$host: could not queue $plan (already queued?)" >&2; exit 1; }
  done
  echo "$(date -u +%FT%TZ) queued on $host: $*"
}

listing() {  # listing HOST: the S4 generation files on HOST (fails if HOST cannot be reached)
  $SSH "$1" "d=~/jesus-alignment/$TREE_REL/data/private/arm_f/generations; if [ -d \$d ]; then ls \$d; fi" | sort
}

pull() {
  local a n both seeded host
  a="$(listing cluster-a)"
  n="$(listing cluster_b)"
  both="$(comm -12 <(echo "$a") <(echo "$n") | grep -v '^$' || true)"
  [ -z "$both" ] || { echo "S4 units generated on both clusters (a unit must run on one): $both" >&2; exit 1; }
  # A cluster never holds a reused arm-F run (they are never pushed); one that does would overwrite it here.
  seeded="$(python3 -c 'import json,sys,os; print("\n".join(os.path.basename(f) for f in json.load(open(sys.argv[1]))["files"] if "/generations/" in f))' "$TREE/seed.json" | sort)"
  both="$(comm -12 <(printf '%s\n%s\n' "$a" "$n" | sort) <(echo "$seeded") | grep -v '^$' || true)"
  [ -z "$both" ] || { echo "a cluster holds a reused arm-F run (never pushed): $both" >&2; exit 1; }
  for host in $HOSTS; do
    if [ -n "$([ $host = cluster-a ] && echo "$a" || echo "$n")" ]; then
      rsync -a --include='*.jsonl' --exclude='*' "$host:jesus-alignment/$TREE_REL/data/private/arm_f/generations/" "$TREE/data/private/arm_f/generations/"
    fi
    if $SSH "$host" "test -f ~/jesus-alignment/$TREE_REL/runs/S-001/arm_f/log.jsonl"; then
      rsync -a "$host:jesus-alignment/$TREE_REL/runs/S-001/arm_f/log.jsonl" "$TREE/runs/S-001/arm_f/log_$host.jsonl"
    fi
  done
  find "$ROOT/data/private/stress_s4" -type d -exec chmod 700 {} + && find "$ROOT/data/private/stress_s4" -type f -exec chmod 600 {} +
  echo "$(date -u +%FT%TZ) pulled S4 runs: $(echo "$a" | grep -c . || true) files on Cluster A, $(echo "$n" | grep -c . || true) on Cluster B"
}

case "${1:-}" in
  push) push "${2:?host}" ;;
  queue) shift; queue "${1:?host}" "${@:2}" ;;
  pull) pull ;;
  *) echo "usage: $0 push HOST | queue HOST PLAN... | pull" >&2; exit 2 ;;
esac
