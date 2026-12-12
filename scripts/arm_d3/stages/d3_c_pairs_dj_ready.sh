#!/bin/bash
# needs: 
# gpus: 2
# Arm D3 marker, never run by a dispatcher: relay.sh pairs_ready files it in done/ on a host after
# the Mac has pushed Dj's DPO pairs there, which releases that host's Dj DPO stages.
echo "d3_c_pairs_dj_ready is a marker; relay.sh files it in done/" >&2
exit 1
