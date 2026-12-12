#!/bin/bash
# Keep D4's idle dispatcher jobs polling between stages (D3's queue/more_coming, 30 min per touch), only while
# D4 has work: a host is touched only while it has a D4 stage pending or running. The loop ends, and runs
# scripts/arm_d4/stop.sh (cancel jobs, clear flags), the moment D4 stops: the run file logs/arm_d4/keepalive.on
# is removed (stop.sh, the final report), 07:30 UTC passes with no freeze.json (amendment 5 b), 13:00 UTC,
# or no host has any D4 stage left (every stage done, failed or not run).
set -uo pipefail
cd "$(dirname "$0")/../.."
RUN=logs/arm_d4/keepalive.on
while [ -f "$RUN" ]; do
  now=$(date -u +%H%M)
  if [ "$now" -ge 1300 ]; then echo "13:00: stopping D4"; break; fi
  if [ "$now" -ge 0730 ] && [ ! -f runs/S-001/arm_d4/freeze.json ]; then echo "07:30 without a freeze: stopping D4"; break; fi
  total=0
  for h in cluster_b cluster-a; do
    n=$(bash scripts/arm_d4/relay.sh d4_left "$h" 2>/dev/null | tail -1); n=${n:-1}
    total=$((total + n))
    [ "$n" -gt 0 ] && bash scripts/arm_d3/relay.sh more_coming "$h" >/dev/null 2>&1
  done
  if [ "$total" -eq 0 ] && [ -f logs/arm_d4/work_queued ]; then echo "no D4 stage left on either host: stopping D4 jobs"; break; fi
  sleep 300
done
bash scripts/arm_d4/stop.sh
