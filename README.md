# VOXTECH plugins for the Akai MPC

Free, open-source effects for the standalone **Akai MPC** (made on an MPC Live III, MPC OS 3.10.1+), by Vox.

## Katabasis

**A dark vocal effect for singing and screaming live.** Three kinds of distortion, ghostly doubles, a tape echo, a
reverb whose tail sinks darker and lower as it fades, and tools to throw your voice around the room. Every page has
its own pixel-art scene that reacts as you play.

![Katabasis](plugins/Katabasis/docs/preview/eye.png)

**[Read the Katabasis guide](plugins/Katabasis/README.md)**: what you need, how to install it, every page, the
presets and troubleshooting.

**Status: in testing.** It isn't a finished release yet; save your project before you load it.

### Install in short

1. Your MPC needs **MPC OS 3.10.1 or later**, with **Preferences → Enhancements (Beta) → Enable Enhancements** and
   **External Plugin Support** both on (restart after switching them on).
2. Download the Katabasis zip from [Releases](https://github.com/voxmnemonic/voxmpcplugin/releases) and unzip it.
3. Copy the folder **`VOXTECH - VST - Katabasis`** into a folder named exactly **`VST2 Plugins`** at the top of a USB
   stick, SD card or the MPC's internal drive.
4. On the MPC, add it to an insert slot: **External Plugins → VOXTECH → Katabasis**.

Full steps, with the USB cable route and fixes for common problems, are in the
[guide](plugins/Katabasis/README.md#install).

### Feedback

Found a bug or have an idea? [Open an issue](https://github.com/voxmnemonic/voxmpcplugin/issues) with your MPC
model, MPC OS version and what happened.

## For developers

The plugins are built with Akai's [MPC Plugin SDK](https://github.com/inmusic-software/mpc-plugin-builder-sdk) and
will be released through the [Open MPC](https://github.com/open-mpc/mpc-vst-plugins) catalog.

```sh
git clone --recurse-submodules https://github.com/voxmnemonic/voxmpcplugin
cd voxmpcplugin && bash tools/build.sh "plugins/Katabasis"   # needs Python 3.9+; fetches the Zig toolchain on first run
```

The built plugin folder lands in `plugins/Katabasis/build/`. How MPC plugins work, the toolchain and the device
setup: [docs/PLATFORM.md](docs/PLATFORM.md). Working rules for Claude threads (build, test, deploy, gotchas):
[CLAUDE.md](CLAUDE.md). Katabasis internals: [plugins/Katabasis/docs/TECHNICAL.md](plugins/Katabasis/docs/TECHNICAL.md).

### Layout

```
README.md            this file (players start here)
docs/PLATFORM.md     how MPC plugins work: SDK vs Open MPC, toolchain, device setup
CLAUDE.md            working instructions for Claude threads (build, test, deploy, gotchas)
sdk/                 Akai MPC Plugin SDK 1.1 (MIT) + SDK-VERSION.md
plugins/             our plugin projects (source only; build/ output is regenerated)
  Katabasis/         the vocal effect (README = player guide, docs/ = technical notes, support guide)
  Starter Gain/      toolchain check: the SDK's gain/tone/mix effect template, builds and passes host_sim
reference/open-mpc/  Open MPC docs: SDK-PORTING (device-verified differences from Akai's docs), NOTES, site pages
openmpc/             Open MPC release tooling (mpc-vst-plugins clone, MIT) + templates for our plugin repo and catalog entry
tools/               build.sh (SDK build + host_sim), openmpc-package.sh (catalog zips + catalog checks)
dist/                packaged release zips (generated)
```

## Licence

MIT (see [LICENSE](LICENSE)). The SDK is MIT (inMusic). No Steinberg SDK, MPC firmware or Akai skins are included.
