#!/bin/bash
# needs: 
# gpus: 2
# Arm D3 marker, never run by a dispatcher: relay.sh pairs_ready files it in done/ on a host after
# the Mac has pushed Ds's DPO pairs there, which releases that host's Ds DPO stages.
echo "d3_c_pairs_ds_ready is a marker; relay.sh files it in done/" >&2
exit 1
