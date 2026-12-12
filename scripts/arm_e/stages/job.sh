#!/bin/bash
# Batch entry point: always runs the current dispatcher (sbatch snapshots this file, not dispatch.sh).
exec bash "$HOME/jesus-alignment/queue/dispatch.sh"
