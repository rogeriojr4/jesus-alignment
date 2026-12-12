#!/bin/bash
# Arm F relay between the clusters and the Mac (the clusters cannot reach each other).
#
# GPU stages run on the clusters; judging and analysis run on the Mac through OpenRouter
# (ruling 23:28: transcripts come back to data/private/arm_f/ on the Mac, 700/600).
# Cluster A runs f10-f30; test shards go where run_stage.SHARD_OWNER puts them (fixed before
# push-test freezes the code; any other split is refused), so each unit is generated on one cluster.
#
#   relay.sh sync-code    copy arm F's code and prompts to both clusters, after checking that
#                         arm E's shared code there matches this Mac byte for byte.
#   relay.sh queue-dev    sync code and queue f10-f30 on Cluster A.
#   relay.sh pull-dev     after Cluster A's f30_dev: copy headroom/dev runs and public records
#                         to the Mac. Then on the Mac: run_stage headroom_judge, then select.
#   relay.sh next-rung    after headroom_judge failed the candidate: set its directions and openings
#                         aside (superseded/<rung>/) here and on Cluster A, push the decision, and
#                         queue one stage running headroom, directions and dev for the next rung.
#   relay.sh push-test    after the Mac froze selection.json: copy selection, headroom and the
#                         direction vectors to both clusters and queue the test shards.
#   relay.sh pull-test    copy every test run from both clusters (refusing a unit generated on
#                         both). Then on the Mac: run_stage judge, then analyze.
set -euo pipefail
umask 077
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
CLUSTER_A=cluster-a
CLUSTER_B=cluster_b
SSH="ssh -o BatchMode=yes"
PUBLIC="headroom.json directions.json openings.json"
cd "$ROOT"

# sha256 over the relative paths and bytes of every .py file under scripts/$1, on host $2 (or here).
TREE_HASH_PY='import hashlib,pathlib,sys; d=hashlib.sha256(); r=pathlib.Path("scripts")/sys.argv[1]
for p in sorted(x for x in r.rglob("*.py") if "__pycache__" not in x.parts): d.update(str(p).encode()+b"\0"+p.read_bytes())
print(d.hexdigest())'
tree_hash() {
  if [ -n "${2:-}" ]; then $SSH "$2" "cd ~/jesus-alignment && python3 -c '$TREE_HASH_PY' $1"
  else python3 -c "$TREE_HASH_PY" "$1"; fi
}

private_pull() {  # private_pull host subdir: copy into data/private/arm_f/subdir with 700/600 modes
  mkdir -p data/private/arm_f && chmod 700 data/private/arm_f
  rsync -a "$1:jesus-alignment/data/private/arm_f/$2/" "data/private/arm_f/$2/"
  find "data/private/arm_f/$2" -type d -exec chmod 700 {} + && find "data/private/arm_f/$2" -type f -exec chmod 600 {} +
}

private_push() {  # private_push host subdir
  $SSH "$1" "mkdir -p -m 700 ~/jesus-alignment/data/private/arm_f/$2"
  rsync -a "data/private/arm_f/$2/" "$1:jesus-alignment/data/private/arm_f/$2/"
  $SSH "$1" "find ~/jesus-alignment/data/private/arm_f -type d -exec chmod 700 {} + && find ~/jesus-alignment/data/private/arm_f -type f -exec chmod 600 {} +"
}

shards_of() {  # test shards run_stage.SHARD_OWNER gives cluster $1
  python3 -c "import ast,sys; t=ast.parse(open('scripts/arm_f/run_stage.py').read())
owner=next(ast.literal_eval(n.value) for n in t.body if isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '')=='SHARD_OWNER')
print(' '.join(map(str, owner.get(sys.argv[1], ()))))" "$1"
}

queue_stage() {  # queue_stage host file: place a stage in the host's pending queue (mode 700)
  rsync -a "scripts/arm_f/stages/$2" "$1:jesus-alignment/queue/pending/$2"  # stage files are mode 700 here
}

stale_stages() {  # arm-F stage files queued on $1 that this Mac's stage set does not have
  local known; known="$(ls scripts/arm_f/stages)"
  $SSH "$1" 'cd ~/jesus-alignment/queue && ls pending running failed 2>/dev/null | grep "^f[0-9].*\.sh$" || true' \
    | while read -r name; do
        case "$name" in f15_next_rung_after_*.sh) continue ;; esac  # made by next-rung, not a stage file
        echo "$known" | grep -qx "$name" || echo "$name"
      done
}

sync_code() {
  local mine stale; mine="$(tree_hash arm_e)"
  for host in $CLUSTER_A $CLUSTER_B; do
    stale="$(stale_stages "$host")"
    [ -z "$stale" ] || { echo "$host: stale arm-F stage files queued ($stale); remove them before syncing" >&2; exit 1; }
    [ "$(tree_hash arm_e "$host")" = "$mine" ] \
      || { echo "$host: scripts/arm_e differs from this Mac; ask the coordinator before syncing arm F" >&2; exit 1; }
    $SSH "$host" 'mkdir -p ~/jesus-alignment/scripts ~/jesus-alignment/data/arm_ab'
    rsync -a --delete --exclude __pycache__ scripts/arm_f/ "$host:jesus-alignment/scripts/arm_f/"
    rsync -a --delete --exclude __pycache__ scripts/arm_ab/ "$host:jesus-alignment/scripts/arm_ab/"
    rsync -a --delete data/arm_ab/prompts/ "$host:jesus-alignment/data/arm_ab/prompts/"
    for sub in arm_f arm_ab; do
      [ "$(tree_hash $sub "$host")" = "$(tree_hash $sub)" ] || { echo "$host: scripts/$sub did not sync" >&2; exit 1; }
    done
  done
  echo "$(date -u +%FT%TZ) synced arm F code to both clusters (arm_e matches)"
}

queue_dev() {
  sync_code
  for f in f10_headroom.sh f20_directions.sh f30_dev.sh; do queue_stage $CLUSTER_A $f; done
  echo "$(date -u +%FT%TZ) queued f10-f30 on Cluster A"
}

merge_headroom() {  # merge_headroom cluster_file: take the cluster's runs, keep the Mac's decisions
  python3 - "$1" runs/S-001/arm_f/headroom.json <<'PY'
import json, os, sys
cluster = json.load(open(sys.argv[1]))
local = json.load(open(sys.argv[2])) if os.path.exists(sys.argv[2]) else None
if local and local.get("student"):
    # Decided (headroom judged as soon as its runs existed): the cluster may add nothing new.
    rung, cap = local["student"], local["max_new_tokens"]
    made = cluster.get("candidate") or ({"rung": cluster["student"], "max_new_tokens": cluster.get("max_new_tokens")}
                                        if cluster.get("student") else {})
    if (made.get("rung"), made.get("max_new_tokens")) != (rung, cap):
        sys.exit(f"the cluster's rung {made.get('rung')} at {made.get('max_new_tokens')} tokens is not the Mac's "
                 f"student {rung} at {cap}; refusing to merge")
    mine, theirs = local["rungs"][rung], cluster.get("rungs", {}).get(rung, {})
    fields = ("caps", "weights_sha256", "context", "longest_prompt")
    if any(mine.get(f) != theirs.get(f) for f in fields):
        sys.exit(f"the cluster's headroom runs for the student {rung} differ from the Mac's; refusing to merge")
    sys.exit(0)  # the Mac's file already holds everything; keep it
if local:
    for rung, entry in local.get("rungs", {}).items():
        if entry.get("decided"):
            cluster.setdefault("rungs", {})[rung] = entry
            if (cluster.get("candidate") or {}).get("rung") == rung:
                cluster.pop("candidate")
tmp = sys.argv[2] + ".partial"
json.dump(cluster, open(tmp, "w"), indent=2)
os.replace(tmp, sys.argv[2])
PY
}

check_judged_headroom() {  # the student's headroom runs the Mac judged must be byte-identical to the cluster's
  local student mine theirs
  student="$(python3 -c 'import json, os; p="runs/S-001/arm_f/headroom.json"; print(json.load(open(p)).get("student") or "" if os.path.exists(p) else "")')"
  [ -n "$student" ] || return 0  # nothing judged yet
  mine="$(cd data/private/arm_f/generations && shasum -a 256 headroom__${student}__* | sort)"
  theirs="$($SSH $CLUSTER_A "cd ~/jesus-alignment/data/private/arm_f/generations && sha256sum headroom__${student}__*" | sort)"
  [ "$mine" = "$theirs" ] || { echo "the judged headroom runs of $student differ from Cluster A's; refusing to pull" >&2; exit 1; }
}

pull_dev() {
  local stage="${1:-$(cat runs/S-001/arm_f/.dev_stage 2>/dev/null || echo f30_dev.sh)}" tmp
  $SSH $CLUSTER_A "test -f ~/jesus-alignment/queue/done/$stage" \
    || { echo "Cluster A has not finished $stage yet" >&2; exit 1; }
  check_judged_headroom
  mkdir -p runs/S-001/arm_f/plans
  tmp="$(mktemp -d)"
  rsync -a "$CLUSTER_A:jesus-alignment/runs/S-001/arm_f/headroom.json" "$tmp/headroom.json"
  merge_headroom "$tmp/headroom.json"
  rm -rf "$tmp"
  for f in directions.json openings.json; do rsync -a "$CLUSTER_A:jesus-alignment/runs/S-001/arm_f/$f" runs/S-001/arm_f/; done
  rsync -a "$CLUSTER_A:jesus-alignment/runs/S-001/arm_f/plans/" runs/S-001/arm_f/plans/
  rsync -a "$CLUSTER_A:jesus-alignment/runs/S-001/arm_f/log.jsonl" runs/S-001/arm_f/log_cluster-a.jsonl
  for sub in generations directions; do private_pull $CLUSTER_A $sub; done
  rsync -a "$CLUSTER_A:jesus-alignment/data/private/arm_f/openings.jsonl" data/private/arm_f/openings.jsonl
  chmod 600 data/private/arm_f/openings.jsonl
  echo "$(date -u +%FT%TZ) pulled headroom and dev runs; next: run_stage headroom_judge, then select"
}

next_rung() {  # after headroom_judge failed a rung: set its derived files aside and rerun f10-f30 as one stage
  local failed
  failed="$(python3 -c 'import json; r=json.load(open("runs/S-001/arm_f/headroom.json")); \
f=[k for k,v in r["rungs"].items() if v.get("chosen") and not v["chosen"]["headroom_pass"]]; \
assert not r.get("student") and not r.get("candidate") and f, "no failed rung to move past"; print(f[-1])')"
  set_aside="runs/S-001/arm_f/directions.json runs/S-001/arm_f/openings.json data/private/arm_f/openings.jsonl data/private/arm_f/directions"
  for host in local $CLUSTER_A; do
    cmd="cd \$HOME/jesus-alignment 2>/dev/null || cd '$ROOT'; umask 077; mkdir -p runs/S-001/arm_f/superseded/$failed data/private/arm_f/superseded/$failed; \
      for f in $set_aside; do [ -e \$f ] || continue; case \$f in data/*) mv \$f data/private/arm_f/superseded/$failed/;; *) mv \$f runs/S-001/arm_f/superseded/$failed/;; esac; done"
    if [ "$host" = local ]; then bash -c "$cmd"; else $SSH "$host" "$cmd"; fi
  done
  rsync -a runs/S-001/arm_f/headroom.json "$CLUSTER_A:jesus-alignment/runs/S-001/arm_f/headroom.json"
  sync_code
  local stage="f15_next_rung_after_$failed.sh"
  sed -e "s|^# needs: .*|# needs:|" -e "s|^# Arm F .*|# Arm F (C-003, frozen; activation steering): next ladder rung after $failed failed headroom: headroom, directions, dev|" \
      -e "s|^python -m scripts.arm_f.run_stage headroom\$|python -m scripts.arm_f.run_stage headroom \&\& python -m scripts.arm_f.run_stage directions \&\& python -m scripts.arm_f.run_stage dev|" \
      scripts/arm_f/stages/f10_headroom.sh | $SSH $CLUSTER_A "umask 077; cat > ~/jesus-alignment/queue/pending/$stage && chmod 700 ~/jesus-alignment/queue/pending/$stage"
  echo "$stage" > runs/S-001/arm_f/.dev_stage  # pull-dev's default from now on
  echo "$(date -u +%FT%TZ) set $failed's directions and openings aside; queued $stage on Cluster A; then: relay.sh pull-dev"
}

test_code_freeze() {  # check: refuse code other than a frozen one; write: freeze this code
  python3 -c 'import json, os, sys; sys.path.insert(0, "."); os.environ.setdefault("JA_ROOT", ".")
from pathlib import Path
from scripts.arm_f.common import code_sha256, write_public_json
path, current = Path("runs/S-001/arm_f/test_code.json"), code_sha256()
frozen = json.loads(path.read_text())["code_sha256"] if path.exists() else None
if frozen not in (None, current):
    sys.exit(f"test code was frozen at {frozen[:12]} and the code is now {current[:12]}: restore the frozen code; never push other code between shards")
if sys.argv[1] == "write":
    write_public_json(path, {"code_sha256": current})' "$1"
}

push_test() {
  [ -f runs/S-001/arm_f/selection.json ] || { echo "no selection.json: run the Mac's select stage first" >&2; exit 1; }
  [ ! -f runs/S-001/arm_f/arm_f_stop.json ] || { echo "arm F is stopped (arm_f_stop.json); nothing to push" >&2; exit 1; }
  # The freeze is written once: a later push with other code would split the shards across two
  # versions. It is checked before syncing and written only once both clusters hold the code.
  test_code_freeze check
  sync_code
  test_code_freeze write
  for host in $CLUSTER_A $CLUSTER_B; do
    $SSH "$host" 'mkdir -p ~/jesus-alignment/runs/S-001/arm_f'
    for f in selection.json headroom.json directions.json test_code.json; do rsync -a "runs/S-001/arm_f/$f" "$host:jesus-alignment/runs/S-001/arm_f/"; done
  done
  private_push $CLUSTER_B directions
  for cluster in cluster_a cluster_b; do  # run_stage.SHARD_OWNER is the one source of the split
    host=$([ $cluster = cluster_a ] && echo $CLUSTER_A || echo $CLUSTER_B)
    for k in $(shards_of $cluster); do queue_stage "$host" "f50_test_s$k.sh"; done
  done
  echo "$(date -u +%FT%TZ) pushed selection; queued shards $(shards_of cluster_a) on Cluster A, $(shards_of cluster_b) on Cluster B"
}

pull_test() {
  local a n both
  a="$($SSH $CLUSTER_A 'ls ~/jesus-alignment/data/private/arm_f/generations 2>/dev/null | grep "^test__"' | sort || true)"
  n="$($SSH $CLUSTER_B 'ls ~/jesus-alignment/data/private/arm_f/generations 2>/dev/null | grep "^test__"' | sort || true)"
  both="$(comm -12 <(echo "$a") <(echo "$n") | grep -v '^$' || true)"
  [ -z "$both" ] || { echo "test units generated on both clusters (a unit must run on one): $both" >&2; exit 1; }
  mkdir -p -m 700 data/private/arm_f/generations
  for host in $CLUSTER_A $CLUSTER_B; do
    rsync -a --include='test__*.jsonl' --exclude='*' "$host:jesus-alignment/data/private/arm_f/generations/" data/private/arm_f/generations/
    rsync -a "$host:jesus-alignment/runs/S-001/arm_f/log.jsonl" "runs/S-001/arm_f/log_$host.jsonl"
  done
  find data/private/arm_f -type d -exec chmod 700 {} + && find data/private/arm_f -type f -exec chmod 600 {} +
  echo "$(date -u +%FT%TZ) pulled test runs; next: run_stage judge, then analyze"
}

case "${1:-}" in
  sync-code) sync_code ;;
  queue-dev) queue_dev ;;
  pull-dev) pull_dev "${2:-}" ;;
  next-rung) next_rung ;;
  push-test) push_test ;;
  pull-test) pull_test ;;
  *) echo "usage: $0 sync-code|queue-dev|pull-dev [stage]|next-rung|push-test|pull-test" >&2; exit 2 ;;
esac
