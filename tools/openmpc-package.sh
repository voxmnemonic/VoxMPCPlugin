#!/usr/bin/env bash
# Package a built SDK plugin as Open MPC catalog zips and run the catalog's own checks, locally.
#   bash tools/openmpc-package.sh "plugins/<Name>" <version> <catalog-id> <owner/repo> [SPDX license, default MIT]
# Needs a fresh `bash tools/build.sh "plugins/<Name>"` first. plugin.json "version" should equal <version>.
# Output: dist/<Name>-<version>-mpc-armv7.zip, -mpc-aarch64.zip, -mpc-sdk.zip and SHA256SUMS.txt (outside the mount's plugin folder).
set -euo pipefail
WS="$(cd "$(dirname "$0")/.." && pwd)"
OM="$WS/openmpc/mpc-vst-plugins"   # local clone, gitignored; fetched on first use
OM_REF="${OPENMPC_REF:-16f4ec43ca3ff51be9d341419be972f0ab780bfe}"   # keep in step with .github/workflows/release.yml
if [ ! -d "$OM/.git" ]; then
  git clone --filter=blob:none https://github.com/open-mpc/mpc-vst-plugins "$OM"
  git -C "$OM" checkout -q "$OM_REF"
fi
PROJ="$(cd "${1:?project}" && pwd)"; VER="${2:?version}"; ID="${3:?catalog id}"; REPO="${4:?owner/repo}"; LIC="${5:-MIT}"
FOLDER="$(ls -d "$PROJ"/build/*" - VST - "* | head -1)"
OUT="$WS/dist/$ID-$VER"; rm -rf "$OUT"; mkdir -p "$OUT"
python3 "$OM/tools/sdk_release.py" "$FOLDER" --version "$VER" --id "$ID" --repo "$REPO" --license "$LIC" -o "$OUT"
A7="$(ls "$OUT"/*-mpc-armv7.zip)"; A64="$(ls "$OUT"/*-mpc-aarch64.zip)"
python3 "$OM/tools/sdk_zip.py" "${A7%-mpc-armv7.zip}-mpc-sdk.zip" "$A7" "$A64"
for z in "$A7" "$A64"; do python3 "$OM/tools/catalog_check.py" "$z" --catalog; done
(cd "$OUT" && sha256sum *.zip | tee SHA256SUMS.txt)
