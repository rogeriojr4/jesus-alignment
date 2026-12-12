#!/bin/bash
# Run on the Mac after Cluster A's e35_decide is done. Copies the K17 decision files (counts
# only) Cluster A -> Cluster B, checks that Cluster B's own draw and Ben sets (rebuilt by its e20)
# have the same sha256 as Cluster A's, and only then releases Cluster B's seed-3 stages by
# creating its done/e35_decide.sh marker. Never copies completion or answer text.
set -euo pipefail
A() { ~/.local/bin/cluster_a cluster ssh reservation_REDACTED -q -- "$1" 2>/dev/null | grep -v bash-completion; }
N() { ssh -o BatchMode=yes cluster_b "$1"; }
R=jesus-alignment/runs/S-001/arm_e
A "[ -e ~/jesus-alignment/queue/done/e35_decide.sh ] && [ -e ~/$R/precheck_decision.json ]" \
  || { echo "Cluster A e35_decide is not done yet"; exit 1; }
if A "[ -e ~/$R/arm_e_stop.json ]"; then echo "arm E is stopped on Cluster A; nothing to release"; exit 1; fi
rung=$(A "cat ~/$R/precheck_decision.json" | python3 -c "import json,sys;print(json.load(sys.stdin)['rung'])")
[ "$rung" = llama ] || { echo "rung is '$rung': the main run stays on Cluster A (no Mistral on Cluster B)"; exit 1; }
draw_sha() { python3 -c "import json,sys;d=json.load(sys.stdin);print(d['sha256'])"; }
a_draw=$(A "cat ~/$R/draw_llama.json" | draw_sha); n_draw=$(N "cat ~/$R/draw_llama.json" | draw_sha) \
  || { echo "Cluster B has no draw yet: its e20 must run first (needs a started job and a ready venv)"; exit 1; }
a_ben=$(A "cat ~/$R/ben_match_llama.json" | draw_sha); n_ben=$(N "cat ~/$R/ben_match_llama.json" | draw_sha)
echo "draw A=$a_draw N=$n_draw"; echo "ben  A=$a_ben N=$n_ben"
[ "$a_draw" = "$n_draw" ] && [ "$a_ben" = "$n_ben" ] || { echo "MISMATCH: Cluster B not released"; exit 1; }
for f in precheck_decision.json precheck_llama.json; do
  A "base64 -w0 ~/$R/$f" | base64 -d | N "cat > ~/$R/$f.tmp && mv ~/$R/$f.tmp ~/$R/$f && sha256sum ~/$R/$f"
done
A "sha256sum ~/$R/precheck_decision.json ~/$R/precheck_llama.json"
N "printf '#!/bin/bash\n# Marker: K17 decision copied from Cluster A; draw and Ben sha256 matched.\n' > ~/jesus-alignment/queue/done/e35_decide.sh && touch ~/jesus-alignment/queue/more_coming"
echo "Cluster B seed-3 stages released."
