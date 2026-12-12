#!/bin/bash
# needs: 
# gpus: 2
# Arm D3 marker, never run by a dispatcher: relay.sh battery_frozen files it in done/ on a host once the
# coordinator confirms the family-4 battery amendment is frozen; it holds every trained-adapter evaluation.
echo "d3_c_battery_frozen is a marker; relay.sh files it in done/" >&2
exit 1
