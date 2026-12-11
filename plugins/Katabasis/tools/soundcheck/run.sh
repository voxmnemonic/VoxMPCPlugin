#!/usr/bin/env bash
# Offline sound checks for Katabasis: builds the current source and a reference
# git revision into small native harnesses, then measures aliasing, reverb decay
# and echo density, stability, clicks and levels, and renders demo WAVs.
#   bash plugins/Katabasis/tools/soundcheck/run.sh [ref]      (ref default: 81ca043, the 0.1.0 engine)
# Needs g++, python3 with numpy + scipy (pip install numpy scipy), and ~/mpc-sdk (run tools/build.sh once).
# Work dir: /tmp/kbtest (harness binaries "new" and "old", test signals, demo/*.wav).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../../.." && pwd)"
SRC="$REPO/plugins/Katabasis/src"
REF="${1:-81ca043}"
FW="${MPC_SDK:-$HOME/mpc-sdk}/framework"
mkdir -p /tmp/kbtest/demo /tmp/kbtest/oldsrc
for f in $(git -C "$REPO" ls-tree --name-only "$REF" plugins/Katabasis/src/); do
  git -C "$REPO" show "$REF:$f" > "/tmp/kbtest/oldsrc/$(basename "$f")"
done
g++ -O2 -std=c++17 -w -I"$FW" -I"$SRC" -DKB_SRC="\"$SRC/Katabasis.cpp\"" "$HERE/harness.cpp" -o /tmp/kbtest/new -lpthread
g++ -O2 -std=c++17 -w -I"$FW" -I/tmp/kbtest/oldsrc -DKB_SRC="\"/tmp/kbtest/oldsrc/Katabasis.cpp\"" "$HERE/harness.cpp" -o /tmp/kbtest/old -lpthread
cd "$HERE"
python3 signals.py
for t in alias ir stab clicks lvl demo; do echo "== $t"; python3 "$t.py"; done
