# Open MPC templates

Files to copy into the plugin's own public GitHub repo (and one for the catalog PR). Replace every PLUGIN-* placeholder.

| File | Goes to | Notes |
|---|---|---|
| `.github/workflows/release.yml` | already in this repo at `.github/workflows/release.yml` | CI release via Open MPC's reusable `vst-release.yml` (pinned commit; re-pin to current main before each release) |
| `tested.json` | plugin repo root, default branch | one row per device test; this is what earns the Verified badge. Only claim tests actually done |
| `catalog-entry.json` | `catalog/plugins/<id>.json` in a PR to open-mpc/mpc-vst-plugins | no versions or checksums; `id` never changes |
| (yours) `LICENSE` | plugin repo root | required; SPDX id must match `license` everywhere |

Optional: `<sdk_project>/bench.txt` (output of `tools/bench.sh <so> <device-ip> -j`, run from a computer on the MPC's network)
adds the CPU rating; a screenshot committed to the repo, linked as a raw.githubusercontent.com URL pinned to a tag, 1280x640 ideal.
