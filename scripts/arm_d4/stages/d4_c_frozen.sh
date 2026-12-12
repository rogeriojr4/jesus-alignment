#!/bin/bash
# needs: 
# gpus: 2
# Arm D4 marker, never run by a dispatcher: the decision-test freeze is logged (prereg 4.9); releases every DPO stage
echo "d4_c_frozen is a marker; relay.sh files it in done/" >&2
exit 1
