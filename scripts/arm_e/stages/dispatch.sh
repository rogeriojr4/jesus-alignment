#!/bin/bash
# Queue dispatcher (installed as ~/jesus-alignment/queue/dispatch.sh; every GPU job runs it via job.sh).
# Loops: requeues stages whose owners are all confirmed dead, picks the first pending stage
# (sorted by name) whose "# needs:" stages are all in done/ and whose "# gpus:" fits this job,
# claims it, runs it, and files it by exit code: 0 done/; 75 back to pending/ and stop (time ran
# out); 76 back to pending/ with a retry delay (blocked on another stage); anything else is
# retried once, then failed/. Stages needing more GPUs than this job has stay in pending/.
# Stops when nothing it can run is left (and nothing running elsewhere could unlock more), when
# the rest is blocked by a failed stage, or when < 30 min remain.
#
# Ownership: each claim writes its own owner file, running/.<stage>.owner.<job>.<host>.<pid>,
# BEFORE the atomic mv that decides the claim, and only ever deletes that file. Owner-first means
# a stage that is really running always has a live owner, so safety never rests on ctime (NFS
# caches it, and a suspended claimer can outlast any grace). A running stage is an orphan only
# when every owner file it has is confirmed dead; one with no owner file at all (nobody runs it)
# is requeued once it has sat in running/ longer than the grace period, by ctime.
#
# Source with JA_DISPATCH_LIB=1 to load the functions without running (tests step through races).
set -uo pipefail
export LC_ALL=C
MIN_LEFT_S=1800
RETRY_DELAY_S=${JA_RETRY_DELAY_S:-300}
POLL_S=${JA_POLL_S:-60}
OWNER_GRACE_S=${JA_OWNER_GRACE_S:-300}
MORE_COMING_S=1800
HEADER_LINES=10
FALLBACK_LEFT_S=3600   # job end time unknown: assume only 1 h, so stages never overrun the real limit
JOB=${SLURM_JOB_ID:-}
HOST=$(hostname)
ME="${JOB:--} $HOST $$"   # owner line
OWN_TAG=${ME// /.}         # owner file suffix: the same fields as the line (recover_stage relies on it)

say() { echo "[$(date -u +%FT%TZ) job ${JOB:-none}] $*"; }
loud() { say "ERROR: $*" >&2; }
mtime() { stat -c %Y "$1" 2>/dev/null || stat -f %m "$1" 2>/dev/null; }  # GNU (clusters) or BSD (Mac tests)
ctime() { stat -c %Z "$1" 2>/dev/null || stat -f %c "$1" 2>/dev/null; }
age_of() { local t; t=$("$1" "$2") || return 1; echo $(( $(date +%s) - t )); }

count_gpus() {
  if [ -n "${SLURM_GPUS_ON_NODE:-}" ]; then
    echo "$SLURM_GPUS_ON_NODE"
  elif [ -n "${CUDA_VISIBLE_DEVICES+x}" ]; then
    echo "$CUDA_VISIBLE_DEVICES" | tr ',' '\n' | grep -c '[^[:space:]]'
  else
    nvidia-smi -L 2>/dev/null | grep -c '^GPU '
  fi
}

to_epoch() { date -d "$1" +%s 2>/dev/null || date -j -f %Y-%m-%dT%H:%M:%S "$1" +%s 2>/dev/null; }

# Job end time: squeue (3 tries), then scontrol EndTime, else 1 h from now.
job_deadline() {
  local end="" try epoch
  if [ -n "$JOB" ]; then
    for try in 1 2 3; do
      end=$(squeue -h -j "$JOB" -o %e 2>/dev/null) && [[ "$end" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T ]] && break
      end=""; sleep "$try"
    done
    [ -n "$end" ] || end=$(scontrol show job "$JOB" 2>/dev/null | grep -o 'EndTime=[0-9T:-]*' | head -1 | cut -d= -f2)
  fi
  if [[ "$end" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T ]] && epoch=$(to_epoch "$end"); then
    echo "$epoch"
  else
    loud "job end time unknown; assuming $(( FALLBACK_LEFT_S / 60 )) min left"
    echo $(( $(date +%s) + FALLBACK_LEFT_S ))
  fi
}
left() { echo $(( DEADLINE - $(date +%s) )); }

# A Slurm job is gone only when sacct shows a final state AND squeue no longer lists it (or
# says the id is unknown). Any query error counts as alive.
slurm_job_gone() {
  local job=$1 state out
  state=$(sacct -n -X -P -j "$job" -o State 2>/dev/null) || return 1
  state=$(echo "$state" | head -1)
  case "$state" in
    ""|RUNNING*|PENDING*|REQUEUED*|RESIZING*|SUSPENDED*|COMPLETING*|CONFIGURING*|STOPPED*|SIGNALING*) return 1 ;;
  esac
  if out=$(squeue -h -j "$job" -o %i 2>&1); then
    [ -z "$out" ]
  else
    echo "$out" | grep -qi 'invalid job id'
  fi
}

# Owner line "<job or -> <host> <pid>". Dead only when confirmed; an unreadable file counts as alive.
owner_dead() {
  local job host pid
  read -r job host pid < "$1" 2>/dev/null || return 1
  [ -n "${pid:-}" ] || return 1
  if [ "$job" != "-" ] && [ "$job" != "$JOB" ]; then
    slurm_job_gone "$job"
    return
  fi
  # Our own job id (a requeued job restarting) or no job: the process tells.
  [ "$host" != "$HOST" ] && [ "$job" = "$JOB" ] && [ -n "$JOB" ] && return 0
  [ "$host" = "$HOST" ] && ! kill -0 "$pid" 2>/dev/null
}

owner_files() {  # every owner file of one stage
  local name=$1 f
  for f in "running/.$name.owner."*; do [ -e "$f" ] && echo "$f"; done
}

own_file() { echo "running/.$1.owner.$OWN_TAG"; }

# Requeue a running stage whose owners are all dead. The stage first moves to a private name (only
# one recoverer can win), owners are checked again (a fresh claim may have started meanwhile), and
# only the owner files judged dead are deleted.
recover_stage() {
  local name=$1 f c age dead=() seen=() priv
  priv="running/.$name.recovering.$OWN_TAG"
  while read -r f; do
    [ -n "$f" ] || continue
    # Defensive: judge the content recorded. Today a path's content never changes (its name holds
    # the same job, host and pid), so reading it before or after owner_dead is equivalent.
    c=$(cat "$f" 2>/dev/null) && [ -n "$c" ] || return 0
    owner_dead <(printf '%s\n' "$c") || return 0
    dead+=("$f"); seen+=("$f $c")
  done < <(owner_files "$name")
  if [ ${#dead[@]} -eq 0 ]; then
    age=$(age_of ctime "running/$name") || return 0
    [ "$age" -gt "$OWNER_GRACE_S" ] || return 0
  fi
  owners_unchanged "$name" "${seen[@]+"${seen[@]}"}" || return 0   # Slurm calls are slow: look again
  mv "running/$name" "$priv" 2>/dev/null || return 0
  if ! owners_unchanged "$name" "${seen[@]+"${seen[@]}"}"; then   # a claim got in: give it back
    mv "$priv" "running/$name" || loud "could not put back $name after a fresh claim appeared"
    return 0
  fi
  # Dead owner files go while the stage is still private, before anyone can claim it again.
  rm -f "${dead[@]+"${dead[@]}"}"
  if mv "$priv" "pending/$name"; then
    say "requeued $name (owners gone: ${#dead[@]})"
  else
    loud "could not requeue $name from $priv"
  fi
}

# True when the stage's owner files are exactly the judged ones, with the content they had then.
owners_unchanged() {
  local name=$1 f; shift
  [ "$(owner_files "$name" | wc -l)" -eq $# ] || return 1
  for f in "$@"; do [ "${f#* }" = "$(cat "${f%% *}" 2>/dev/null)" ] || return 1; done
}

# Owner files left by a claimer that died before or right after losing its mv, or after filing
# its stage; and stages left under a private name by a recoverer that died mid-recovery (put
# back, to be judged again).
drop_dead_strays() {
  local f name tag job host pid
  for f in running/.*.owner.*; do
    [ -e "$f" ] || continue
    name=$(basename "$f"); name=${name#.}; name=${name%%.owner*}
    [ -e "running/$name" ] && continue
    ls "running/.$name.recovering."* >/dev/null 2>&1 && continue   # its recoverer handles these
    owner_dead "$f" && rm -f "$f"
  done
  for f in running/.*.recovering.*; do
    [ -e "$f" ] || continue
    name=$(basename "$f"); name=${name#.}; tag=${name#*.recovering.}; name=${name%%.recovering.*}
    job=${tag%%.*}; pid=${tag##*.}; host=${tag#*.}; host=${host%.*}
    owner_dead <(echo "$job $host $pid") || continue
    mv -n "$f" "running/$name" 2>/dev/null && [ ! -e "$f" ] && say "put back $name left by a dead recoverer" \
      || loud "stage $f left by a dead recoverer could not be put back"
  done
}

requeue_orphans() {
  local f
  for f in running/*.sh; do
    [ -e "$f" ] || continue
    recover_stage "$(basename "$f")"
  done
  drop_dead_strays
}

header() { head -n "$HEADER_LINES" "$1" 2>/dev/null | tr -d '\r' | sed -n "s/^# $2:[[:space:]]*//p" | head -1 | sed 's/[[:space:]]*$//'; }
needs() { header "$1" needs; }
gpus_needed() { local n; n=$(header "$1" gpus); echo "${n:-1}"; }  # no "# gpus:" line: 1 GPU
header_ok() { local n; n=$(header "$1" gpus); [ -z "$n" ] || [[ "$n" =~ ^[0-9]+$ ]]; }
stage_known() {
  local d=$1 f
  [ -e "pending/$d.sh" ] || [ -e "running/$d.sh" ] || [ -e "done/$d.sh" ] || [ -e "failed/$d.sh" ] && return 0
  for f in "running/.$d.sh.recovering."*; do [ -e "$f" ] && return 0; done
  return 1
}
# Log each unknown need once per dispatcher (pick runs in a subshell, so the record is a file).
warn_once() {
  local mark="logs/.warned.$OWN_TAG"
  grep -qxF "$1" "$mark" 2>/dev/null && return 0
  echo "$1" >> "$mark"; loud "$1"
}
needs_met() {
  local d unmet=0
  for d in $(needs "$1"); do
    [ -e "done/$d.sh" ] && continue
    unmet=1
    stage_known "$d" || warn_once "$(basename "$1") needs $d, which is in no queue folder"
  done
  return $unmet
}
needs_failed() { local d; for d in $(needs "$1"); do [ -e "failed/$d.sh" ] && return 0; done; return 1; }
retry_due() { local r="pending/.$(basename "$1").retry_after" t; [ -e "$r" ] || return 0; t=$(cat "$r" 2>/dev/null) || return 0; [ "${t:-0}" -le "$(date +%s)" ]; }
fits() { [ "$(gpus_needed "$1")" -le "$NGPU" ]; }

file_stage() {  # file_stage <from> <to>: move a stage between folders; failure is loud
  local try
  for try in 1 2 3; do mv "$1" "$2" 2>/dev/null && return 0; sleep 1; done
  loud "could not move $1 to $2"; return 1
}

reject_malformed() {
  local s=$1
  header_ok "$s" && return 1
  file_stage "$s" "failed/$(basename "$s")" && loud "$(basename "$s"): malformed '# gpus:' header; moved to failed/"
  return 0
}

pick() {
  local s
  for s in $(ls pending/*.sh 2>/dev/null | sort); do
    reject_malformed "$s" && continue
    if fits "$s" && needs_met "$s" && retry_due "$s"; then echo "$s"; return; fi
  done
}

pending_count() { local s n=0; for s in pending/*.sh; do [ -e "$s" ] && n=$((n + 1)); done; echo $n; }

# Something this job could run later: fits, not blocked by a failure, and either waiting on a retry
# delay or on a stage running elsewhere. queue/more_coming (touched by whoever is still writing
# stages) keeps the job polling for 30 min after its last touch.
worth_waiting() {
  local s age f others=1
  age=$(age_of mtime more_coming) && [ "$age" -lt "$MORE_COMING_S" ] && return 0
  for f in running/*.sh; do [ -e "$f" ] && others=0; done
  [ $others -eq 0 ] || ls pending/.*.retry_after >/dev/null 2>&1 || return 1
  for s in pending/*.sh; do
    [ -e "$s" ] && fits "$s" && ! needs_failed "$s" && return 0
  done
  return 1
}

# Claim: own owner file before the atomic mv; a loser deletes only its own owner file.
# Returns 2 if the owner file cannot be written.
claim() {
  local name=$1 own
  own=$(own_file "$name")
  echo "$ME" > "$own" || { loud "cannot write $own"; return 2; }
  if ! mv "pending/$name" "running/$name" 2>/dev/null; then
    rm -f "$own"; return 1
  fi
}

# File a finished stage by exit code. Retry and tried markers are written before the stage
# reappears in pending/, so no other dispatcher can pick it up early; after the move only this
# claim's own owner file is deleted.
finish_stage() {
  local name=$1 code=$2 dest
  case $code in
    0) rm -f "failed/.$name.tried"; dest=done ;;
    75) dest=pending; say "time ran out inside $name; remainder left for the next job" ;;
    76) echo $(( $(date +%s) + RETRY_DELAY_S )) > "pending/.$name.retry_after"; dest=pending ;;
    *)
      if [ -e "failed/.$name.tried" ]; then
        dest=failed; say "$name failed twice; see logs/${name%.sh}-*.log"
      else
        touch "failed/.$name.tried"; echo $(( $(date +%s) + RETRY_DELAY_S )) > "pending/.$name.retry_after"
        dest=pending; say "$name failed; one restart after the retry delay"
      fi ;;
  esac
  if file_stage "running/$name" "$dest/$name"; then
    rm -f "$(own_file "$name")"
  else
    loud "$name left in running/ (exit $code); file it by hand"
  fi
}

main() {
  Q=${JA_QUEUE:-$HOME/jesus-alignment/queue}
  cd "$Q" || exit 1
  mkdir -p pending running done failed logs
  NGPU=$(count_gpus)
  DEADLINE=$(job_deadline)
  export JA_DEADLINE_EPOCH=$DEADLINE
  say "dispatcher up on ${SLURM_JOB_NODELIST:-$HOST}, $NGPU GPU(s), $(( $(left) / 60 )) min left"
  local stage name code log
  while true; do
    requeue_orphans
    if [ "$(left)" -lt "$MIN_LEFT_S" ]; then say "less than 30 min left; stopping"; exit 0; fi
    stage=$(pick)
    if [ -z "$stage" ]; then
      if worth_waiting; then sleep "$POLL_S"; continue; fi
      stage=$(pick)  # a stage may have become ready while we checked
      if [ -z "$stage" ]; then
        say "nothing this ${NGPU}-GPU job can run now ($(pending_count) pending); stopping"
        exit 0
      fi
    fi
    name=$(basename "$stage")
    claim "$name"
    case $? in 0) ;; 2) sleep "$POLL_S"; continue ;; *) continue ;; esac
    rm -f "pending/.$name.retry_after"
    say "start $name ($(( $(left) / 60 )) min left)"
    log="logs/${name%.sh}-${JOB:-local}.log"   # appended: a retry in the same job keeps the first failure
    echo "[$(date -u +%FT%TZ)] start $name" >> "$log"
    bash "running/$name" < /dev/null >> "$log" 2>&1
    code=$?
    say "end $name exit $code"
    finish_stage "$name" "$code"
    [ "$code" -eq 75 ] && exit 0
  done
}

[ "${JA_DISPATCH_LIB:-}" = 1 ] || main
