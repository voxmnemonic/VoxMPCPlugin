# CLAUDE.md: working instructions for this workspace

Goal: build Vox's own external plugin for an **MPC Live III** (Gen2, arm64, MPC OS 3.10.1+) with Akai's MPC Plugin SDK.
Read [README.md](README.md) for the platform overview. This file is how to work here.

**Source of truth (since 2026-12-11): the public GitHub repo [voxmnemonic/voxmpcplugin](https://github.com/voxmnemonic/voxmpcplugin)**
(MIT). Work in a clone of it, not in `/mnt/project-files`; "commit" means a git commit + push (topic branch and PR
unless Vox says otherwise). Project files only hold release zips/hand-offs for Vox (`dist/`) and an old snapshot.
Public author name: **Vox**. Manufacturer (plugin.json `manufacturer`, C++ `info.vendor`): **VOXTECH** (decided 2026-12-11). Keep it current: when you learn a
build step, device fact or gotcha that a later thread would otherwise rediscover, add it here (and date device facts).

## Before you start

1. Read `sdk/mpc-plugin-builder-sdk/AGENTS.md`. Its workflow and hard rules apply to us. Its skills are in
   `sdk/mpc-plugin-builder-sdk/.claude/skills/<skill>/SKILL.md` (new, dsp, ui, build, test, package, presets, deploy,
   troubleshoot): read the one that fits the task.
2. In a fresh clone: `git submodule update --init` (tools/build.sh does it if the SDK is missing).
3. For anything touching UI widgets or host behaviour, check `reference/open-mpc/SDK-PORTING.md` first ("Where we differ
   from the SDK docs"): Open MPC verified several SDK doc claims wrong on hardware.
4. If you must touch `/mnt/project-files` (shared network mount): re-read files before editing, scripts are not executable
   there (always `bash script.sh`, `python3 script.py`), and git needs `git config --global --add safe.directory <path>`.

## Layout

- `plugins/<Name>/`: one folder per plugin project (`plugin.json`, `src/*.cpp`, `ui.json`, `README.md`, optional `Content/`).
  `build/` inside it is generated; never edit it.
- `sdk/mpc-plugin-builder-sdk/`: the SDK as a **git submodule** pinned to upstream `c2a720c` (1.1). **Do not modify**;
  to update, move the pin (procedure in `sdk/SDK-VERSION.md`).
- `reference/open-mpc/`: copies of Open MPC docs (MIT, sd88me) for reference only.
- `tools/build.sh`: our wrapper around the SDK build + host_sim test.
- `openmpc/templates/`: Open MPC catalog templates. `openmpc/mpc-vst-plugins/` is a gitignored local clone of Open MPC's
  tools that `tools/openmpc-package.sh` fetches (pinned to the same sha as the release workflow).
- `.github/workflows/release.yml`: Open MPC release workflow (manual run, draft release; currently aimed at Starter Gain).
- `.gitignore` keeps `plugins/*/build/`, `dist/` and the Open MPC clone out of git.

## Build and test

```sh
cd <repo clone>
bash tools/build.sh "plugins/<Name>"        # copies SDK to ~/mpc-sdk once, builds native+arm32+arm64, validates, runs host_sim
```

- First build in a fresh container takes ~2 min (it pip-installs `ziglang` from PyPI into `~/mpc-sdk/.sdk-tools`); rebuilds ~10 s.
- Done means: build ends `0 errors, 0 warnings` (treat the "generic slider" warning as a bug) **and** host_sim prints
  `Result: PASS` with every WARN understood. Never report a plugin done without both.
- New plugin: `python3 ~/mpc-sdk/tools/new_plugin.py "<Name>" --vendor "VOXTECH" --kind instrument|effect --dir plugins`
  (run `tools/build.sh` once first so `~/mpc-sdk` exists). Note the generated folder name keeps the spaces.
- Share as a zip: `python3 ~/mpc-sdk/tools/package.py "plugins/<Name>"`.

## Getting it onto the Live III (needs Vox)

The cloud container cannot reach the MPC. Vox installs, by one of:
- **USB stick / SD card**: copy `plugins/<Name>/build/<Manufacturer> - VST - <Name>/` into `VST2 Plugins/` at the drive root.
- **USB cable**: Controller Mode, copy into `VST2 Plugins` on the "MPC User" drive, back to Standalone, restart.
- **Network**: with developer mode on, from a computer on the same LAN: `python3 tools/mpc_remote.py <ip> add plugins/<Name>`
  (or `doctor` if it won't connect). A Remote Control session on Vox's computer can run this.
Ask before every install/update/remove/restart on the device; a yes covers only what was named (SDK hard rule). After
replacing a plugin, remove and re-add it on the track; restart the MPC if the skins changed (skins are cached).

## Distributing through Open MPC (Vox's goal, decided 2026-12-11)

The plugin will be listed in the Open MPC catalog (open-mpc.github.io) so people install it with the Plugin Manager.
Tools: `openmpc/mpc-vst-plugins/` (local clone of open-mpc/mpc-vst-plugins, MIT, pinned `16f4ec4` on 2026-12-11; not committed).
Templates: `openmpc/templates/`. Move the pin before each release (`OPENMPC_REF` in tools/openmpc-package.sh and both shas in
`.github/workflows/release.yml`; then `git -C openmpc/mpc-vst-plugins fetch && git -C openmpc/mpc-vst-plugins checkout <sha>`): installer templates and checks change, and
`catalog_check.py` warns when a zip was built with old tools.

Catalog rules that shape the code from day one:
- The plugin needs a **public GitHub repo** (ours: voxmnemonic/voxmpcplugin; a plugin can live in `plugins/<Name>` via `sdk_project`) with a root `LICENSE` (open source, or public source + `source_available`).
  No closed binaries, no ROMs/firmware/samples we have no right to share, no Akai skins, no manufacturer names or logos in the
  plugin name, skin art or screenshot. Don't put "OpenMPC" in the name.
- `id` (lowercase-hyphen catalog id), `uid`, `.so` slug and parameter order are permanent. Release versions are `X.Y.Z` and
  `plugin.json` `version` must equal the release version.
- Effects must also keep a valid Knob FX mapping (MPC Sample).

Release loop (per version):
1. `bash tools/build.sh "plugins/<Name>"` (clean build + host_sim PASS).
2. Local package + catalog check: `bash tools/openmpc-package.sh "plugins/<Name>" X.Y.Z <id> voxmnemonic/voxmpcplugin MIT`
   gives `dist/<id>-X.Y.Z/` with `-mpc-armv7.zip` (Gen1), `-mpc-aarch64.zip` (Gen2/Live III), `-mpc-sdk.zip` (3.10.1+ folder)
   and SHA-256s. Both catalog checks must print `OK ... (0 warnings)`.
3. In this repo, CI (`.github/workflows/release.yml`; set `sdk_project: plugins/<Name>`, `plugin_id`, `about`) builds the same
   zips and attaches them to a **draft** release. Re-pin both `<sha>`s to current main first.
4. Vox tests the draft's own zip on the Live III (load, play, every page and Q-Link, save + reload a project, uninstall).
   Optional CPU rating: `tools/bench.sh <so> <ip> -j > plugins/<Name>/bench.txt` from a computer on the MPC's network.
5. Publish the draft (creates the tag). Add a `tested.json` row (device, MPC OS, date) on the default branch for Verified.
6. First release only: PR to open-mpc/mpc-vst-plugins adding `catalog/plugins/<id>.json` (template in `openmpc/templates/`),
   from a topic branch, one entry per PR, pasting the `catalog_check.py --catalog` output and each zip's SHA-256. Run
   `python3 tools/catalog_build.py --check-registry` in the clone first. Ask Vox before forking, pushing or opening that PR,
   and have Vox approve the summary (public `author` is "Vox", confirmed 2026-12-11). Later versions appear in the catalog automatically.

## Conventions

- **Identity is permanent**: `uid` (plugin.json == `MPC_FOURCC` in code), parameter ids, parameter order, the `.so` slug and the
  Knob FX mapping never change after anyone has a project with it. Append parameters only. Version X.Y.Z: Z fixes, Y new
  params/pages, X never (it breaks projects).
- Parameter 0 is nudged by the host on every prepare (and on STOP on older OS): make it master volume, side-effect free.
- Realtime: no allocation, locks, logging or file I/O in `process()`; block sizes vary 32..512 frames.
- Manufacturer is VOXTECH for every plugin (Vox, 2026-12-11); never invent another.
- No Steinberg SDK, MPC firmware files or Akai skins in this repo (it is public). Credit any borrowed DSP and its licence in the plugin README.
- Test new major versions under a beta name + uid so they install beside the released one.
- Keep each plugin's README honest: what works, what does not, CPU expectations, what was tested on which device and OS.

## Gotchas (from Open MPC's hardware testing; see reference/open-mpc/SDK-PORTING.md)

- Native `MenuOverlay`/`ComboBox` pick-lists open **empty** for external plugins: draw pick-lists (recipe in SDK-PORTING.md §4),
  or use the SDK UI kit's `knob` with `"overlay": "menu"` and verify on the device.
- `NonZero/<h>` visibility does not work; use `IndexedEnabling/<i>/<n>/Parameter <h>`.
- Labels on top of Buttons swallow taps: bake captions into art. A single toggle Button needs `buttonId: 1`.
- Only Titillium Web, Roboto, Nexa render as live text; other fonts must be baked into PNGs. File names must be exFAT-safe.
- Only the first stereo output pair may be heard (multi-out unverified on 3.10.1): don't design around multi-out yet.
- The host discards plugin MIDI output; a sequencer must be an instrument that makes its own sound (or use an ALSA port, gcc build).
- Don't use `mpc::contentPath()`/`pluginFolder()` in the zig build (static std::string segfault at dlclose); use
  `mpc::detail::computePluginFolder()`. Avoid static destructors generally.
- `Meter` v3 works; `Plotter` draws nothing.
- Live III: A55 cores 0-3 slow, A76 cores 4-7 fast; pin heavy worker threads with `reference/open-mpc/fast_cores.h`.
- An edit screen with no tabs means `TUI.json` failed to parse: run `python3 ~/mpc-sdk/tools/validate.py plugins/<Name>`.

## Status log

- 2026-12-11: workspace created. SDK 1.1 (`c2a720c`) vendored. `plugins/Starter Gain` (vendor "Vox", uid V9U5, effect) is the
  SDK's effect template, used only as a toolchain check: builds clean, host_sim PASS. Not tested on a device. Replace or
  delete it once the real plugin exists.
- 2026-12-11: moved into GitHub repo voxmnemonic/voxmpcplugin (public, MIT). SDK switched from a vendored copy to a
  submodule at `c2a720c`. Starter Gain manufacturer changed Vox -> VOXTECH (never released, uid V9U5 unchanged); rebuilt
  from a fresh clone: 0 errors, 0 warnings, host_sim PASS (20 passed, 0 warnings).
