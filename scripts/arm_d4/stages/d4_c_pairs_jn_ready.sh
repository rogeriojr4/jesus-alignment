#!/bin/bash
# needs: 
# gpus: 2
# Arm D4 marker, never run by a dispatcher: Jn's DPO pairs are on this host
echo "d4_c_pairs_jn_ready is a marker; relay.sh files it in done/" >&2
exit 1
