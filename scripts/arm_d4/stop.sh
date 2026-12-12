#!/bin/bash
# D4's single stop path: end the keep-alive loop, cancel D4's jobs and pending stages on both hosts, remove
# queue/more_coming where no other job of ours remains, and print the per-host state for the record.
cd "$(dirname "$0")/../.."
rm -f logs/arm_d4/keepalive.on
for h in cluster_b cluster-a; do echo "$h: $(bash scripts/arm_d4/relay.sh stop "$h" 2>&1 | tail -1)"; done
echo "keepalive loops still running on the Mac (excluding a caller that is exiting): $(pgrep -f 'scripts/arm_d4/keepalive.sh' | grep -vxc "$PPID" || true)"
