# SDK: Akai MPC Plugin SDK (git submodule)

| | |
|---|---|
| Folder | `sdk/mpc-plugin-builder-sdk/` (submodule, see `.gitmodules`) |
| Upstream | https://github.com/inmusic-software/mpc-plugin-builder-sdk |
| Version | 1.2 (`VERSION` file; tag `v1.2`, released 2026-12-15) |
| Pinned commit | `0e1866d` "Release 1.2" |
| Pinned | 2026-12-16 (was 1.1 / `c2a720c` from 2026-12-11) |
| License | MIT, Copyright (c) 2026 inMusic Brands, Inc. (see `mpc-plugin-builder-sdk/LICENSE`). Contains no Steinberg VST SDK code. |

Fetch it in a fresh clone with `git submodule update --init` (or clone with `--recurse-submodules`; `tools/build.sh`
also does it when the SDK is missing). Never edit files inside the submodule.

Update the pin:

```sh
cd sdk/mpc-plugin-builder-sdk
git fetch origin && git log --oneline HEAD..origin/main   # see what changed
git checkout <new-sha> && cat VERSION
cd ../.. && git add sdk/mpc-plugin-builder-sdk
```

After an update, read `docs/changelog.md`, rebuild every plugin in `plugins/`, re-run host_sim, update this file, and
commit the new pin together with any plugin fixes.

For comparison: Open MPC's `mpc-vst-plugins` vendors the SDK at `0e1866d` (1.2) as of 2026-12-16; its
`docs/SDK-PORTING.md` still cites line numbers from 1.1 / `c2a720c`.

1.1 -> 1.2 (read `docs/changelog.md` in the SDK): MPE for instruments, desktop builds for MPC 3.10.2+ on Mac/Windows,
.xpl preset files, Sounds tile and Track Edit icon (instruments), mDNS discovery for installs, `tools/preview_ui.py`,
host_sim WAV output, and design checks (48 px touch targets, 12 MB strips, text size and contrast) that make older
skins warn. No API was removed. Skill folders are now `.claude/skills/mpc-plugin-<name>/`.
