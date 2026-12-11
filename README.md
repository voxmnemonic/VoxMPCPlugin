# VoxMPCPlugin: MPC Live III plugins by VOXTECH

Workspace for building our own external plugin for an **Akai MPC Live III** (Gen2, 64-bit ARM).
Working rules for Claude threads are in [CLAUDE.md](CLAUDE.md). Licence: MIT (see [LICENSE](LICENSE)).

```sh
git clone --recurse-submodules https://github.com/voxmnemonic/voxmpcplugin
cd voxmpcplugin && bash tools/build.sh "plugins/Starter Gain"   # needs Python 3.9+; fetches the Zig toolchain on first run
```

## The platform in one page

**What a plugin is.** A Linux shared library that speaks the VST 2.4 binary interface, inside a folder named
`<Manufacturer> - VST - <Name>/` with a `plugin.json` manifest, `version.xml`, `VST/<slug>-arm32.so` (Gen1),
`VST/<slug>-arm64.so` (Gen2: Live III, XL) and `Plugin Skins/` (touch-screen pages + Q-Link mapping as JSON). The MPC
loads it in-process. There are no plugin windows: the UI is data (`TUI.json`, `Q-Links.json`, PNG film strips).

**Two projects, two jobs.**

| | Akai MPC Plugin SDK | Open MPC (open-mpc.github.io) |
|---|---|---|
| Job | *Building*: C++ framework, cross-compiler, UI kit, host simulator, network installer | *Delivering*: release zips for every MPC/OS, community catalog, on-device Plugin Manager, installer app, CPU bench |
| Source | [inmusic-software/mpc-plugin-builder-sdk](https://github.com/inmusic-software/mpc-plugin-builder-sdk) (MIT) | [open-mpc/mpc-vst-plugins](https://github.com/open-mpc/mpc-vst-plugins) (MIT) + catalog site |
| Here | `sdk/mpc-plugin-builder-sdk/` (git submodule, v1.1, see `sdk/SDK-VERSION.md`) | key docs copied to `reference/open-mpc/` |

Open MPC itself recommends: **build new plugins with Akai's SDK**, then release through Open MPC. That is our plan:
the plugin will be listed in the Open MPC catalog (release steps in CLAUDE.md). The Starter Gain test plugin already
packages into catalog zips that pass Open MPC's own `catalog_check.py` with 0 warnings.

**Toolchain.** Python 3.9+. `tools/build.py` fetches the Zig cross compiler (`pip install ziglang` into a private
venv, ~50 MB) and builds native + arm32 + arm64 in one command, generates the skins, and validates the folder.
Docker/gcc are optional alternatives. Verified in this repo on 2026-12-11: the starter plugin builds clean
(0 errors, 0 warnings) in about 2 minutes on a cold cache and passes host_sim (20 passed, 0 warnings).

**Framework.** `framework/mpc_plugin.h`: subclass `mpc::Plugin`, declare parameters, implement `process()`.
`framework/dsp/`: oscillators, filters, envelopes, delays, LFOs, voice allocation, smoothing, tempo helpers.

**Requirements on the device (Vox's hands).**
- MPC OS **3.10.1 or later** (Preferences → Info to check).
- Preferences → Enhancements (Beta) → **Enable Enhancements** + **External Plugin Support**, then restart.
- Plugins go in a folder named exactly `VST2 Plugins` at the root of a drive. On a Live III the internal drive is
  `/nvme/VST2 Plugins/`; it also shows on a computer as the "MPC User" drive in Controller Mode over USB.
  A USB stick or SD card with `VST2 Plugins/` works too and shows up without a restart.
- Optional network install: **Developer mode** (Preferences → Info: tap version ×3, serial ×2, firmware ×1) turns
  on SSH as root with no password; `tools/mpc_remote.py <ip> add <project>` then copies plugins over. Turn it off
  afterwards. This needs a computer on the same network as the MPC (not the cloud container).

**Live III specifics.** 8 cores: 0-3 Cortex-A55 (slow), 4-7 Cortex-A76 (fast). MPC's audio threads live on 4-7.
Budget: ~2.9 ms per 128-frame block shared with the whole project. Heavy worker threads can be pinned to the fast
cores (`reference/open-mpc/fast_cores.h`). The MPC caches skins and film strips in RAM: restart after skin changes.

**Licensing.** SDK: MIT (inMusic). Our plugin can be under any licence we choose; no Steinberg SDK, no MPC firmware
files or Akai skins may be included. Open MPC's catalog only lists open-source (or public-source) plugins with a
GitHub repo and release.

## Layout

```
README.md            this file
CLAUDE.md            working instructions for Claude threads (build, test, deploy, gotchas)
sdk/                 Akai MPC Plugin SDK 1.1 (MIT) + SDK-VERSION.md
plugins/             our plugin projects (source only; build/ output is regenerated)
  Starter Gain/      toolchain check: the SDK's gain/tone/mix effect template, builds and passes host_sim
reference/open-mpc/  Open MPC docs: SDK-PORTING (device-verified differences from Akai's docs), NOTES, site pages
openmpc/             Open MPC release tooling (mpc-vst-plugins clone, MIT) + templates for our plugin repo and catalog entry
tools/               build.sh (SDK build + host_sim), openmpc-package.sh (catalog zips + catalog checks)
dist/                packaged release zips (generated)
```

## Next decisions

1. Manufacturer name (shown in the MPC browser, permanent) and the plugin idea: instrument or effect?
2. The plugin's public GitHub repo (required by the Open MPC catalog) and its licence (MIT assumed so far).
3. Which install route Vox will use: USB stick/SD card (simplest) or network via developer mode.
