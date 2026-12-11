# SDK: Akai MPC Plugin SDK (git submodule)

| | |
|---|---|
| Folder | `sdk/mpc-plugin-builder-sdk/` (submodule, see `.gitmodules`) |
| Upstream | https://github.com/inmusic-software/mpc-plugin-builder-sdk |
| Version | 1.1 (`VERSION` file) |
| Pinned commit | `c2a720c` "Add VERSION file (1.1); build.py --version and logs the SDK version" |
| Pinned | 2026-12-11 |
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

For comparison: Open MPC's `mpc-vst-plugins` pins the SDK as a submodule at `febd2ca` (checked 2026-12-11); its
`docs/SDK-PORTING.md` cites SDK 1.1 / `c2a720c`.
