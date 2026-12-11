#!/usr/bin/env bash
# Build + test one plugin project with the SDK (git submodule sdk/mpc-plugin-builder-sdk, pinned).
#   bash tools/build.sh "plugins/<Name>"       build (native, arm32, arm64), validate, then host_sim test
# The SDK is copied to local disk (~/mpc-sdk) once per container, so the zig toolchain and
# caches stay off the network mount. Output: plugins/<Name>/build/<Manufacturer> - VST - <Name>/
set -euo pipefail
WS="$(cd "$(dirname "$0")/.." && pwd)"
SDK_SRC="$WS/sdk/mpc-plugin-builder-sdk"
SDK="${MPC_SDK:-$HOME/mpc-sdk}"
PROJ="$(cd "${1:?usage: bash tools/build.sh plugins/<Name>}" && pwd)"

if [ ! -f "$SDK_SRC/VERSION" ]; then
  echo "== fetching SDK submodule"
  git -C "$WS" submodule update --init sdk/mpc-plugin-builder-sdk
fi

if [ ! -f "$SDK/VERSION" ] || ! cmp -s "$SDK/VERSION" "$SDK_SRC/VERSION"; then
  echo "== copying SDK $(cat "$SDK_SRC/VERSION") to $SDK"
  rm -rf "$SDK" && mkdir -p "$SDK" && cp -a "$SDK_SRC/." "$SDK/"
fi

python3 "$SDK/tools/build.py" "$PROJ"
SO="$(ls "$PROJ"/build/native/*.so | head -1)"
"$SDK/.sdk-tools/host_sim" "$SO" test --seconds 3 --wav "$PROJ/build/test.wav" | tail -3
