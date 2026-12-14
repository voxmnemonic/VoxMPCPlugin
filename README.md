# VOXTECH plugins for the Akai MPC

Free, open-source effects for the standalone **Akai MPC** (made on an MPC Live III, MPC OS 3.10.1+), by Vox.

## Katabasis

**A dark vocal effect for singing and screaming live.** Three kinds of distortion, ghostly doubles, a tape echo, a
reverb whose tail sinks darker and lower as it fades, and tools to throw your voice around the room. Every page has
its own pixel-art scene that reacts as you play.

![Katabasis](plugins/Katabasis/docs/preview/eye.png)

Install and how-to are below. The **[full Katabasis guide](plugins/Katabasis/README.md)** adds a screenshot of every
page, the preset list and troubleshooting.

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

### How to use it

**Getting started**

1. Load Katabasis on an insert slot. To sing through it live, use an audio track with your mic as its input and turn
   input monitoring on.
2. It opens on the **Velvet Ghost** preset. Pick another one from the plugin's preset list (31 of them, from clean
   vocals to metal, industrial and huge ambient tails).
3. Set **Input** so the IN meter on the EYE page moves well when you sing, balance the effect against your dry voice
   with **Mix**, and set the final level with **Output**.
4. Move between pages with the tabs along the top. Each page has its controls in columns of four, and each column
   matches a column of **Q-Link** knobs, so you can play it by hand.
5. Tap **SUMMONED / UNSUMMONED** (the candle at the top right of each page) to turn that effect on or off. It fades,
   so you can do it mid-song.

**The seven pages**

| Page | What it does | Main controls |
|---|---|---|
| **EYE** | The overview. A hooded figure reacts to your voice, with IN/OUT meters | Input, Mix, Output, Throw, and on/off switches for all six effects |
| **DRIVE** | Three distortions: **Velvet** (warm), **Rust** (raw, gated), **Fuzz** (light hair to a wall of noise) | Amount, Tone and Lvl for each; Route (Series, Parallel, Split); Drive Mix; Low Cut |
| **GHOSTS** | Doubler (two "second takes" left and right) and chorus | Double, Detune, Dbl Time, Dbl Width; Chorus, Rate, Depth, Width |
| **ECHO** | Tape echo that darkens with each repeat | Echo, Echo Sync / Echo Time, Feedback, Echo Tone, Wobble, Duck (the echo ducks while you sing), Echo Mode |
| **CRYPT** | The reverb, with two engines. **MAW**: a tail generator (Regen above 75% makes it swell by itself). **CRYPT**: a big dark hall | Crypt (amount), Dense, Regen, Maw Time, Node, Dark Tail, Decay, Abyss (an octave-down shadow); ENGINE and FREEZE buttons |
| **HAUNT** | Moves the effects (not your dry voice) around the room | Haunt mode (Orbit, Swarm, Breathe, Flicker), Rate, Depth, Spread; Throw To; Eye (animation on/off) |
| **PAN** | Auto pan for everything, dry voice included | Shape, Pan Sync (to tempo) or Pan Rate, Pan Depth, Pan Phase |

**Live tricks**

- **Throw** (EYE or HAUNT page) sends your voice fully into the echo and/or reverb while it's on. Tap it on the last
  word of a line and let the tail ring out. Put it on a Q-Link to play it.
- **FREEZE** on the CRYPT page holds the current sound, so a held note becomes a pad.
- **Too harsh or loud?** Lower the drives or Drive Mix on DRIVE, or bring Output down.
- **Reverb running away?** Turn Regen down, or tap UNSUMMONED on the CRYPT page.
- **Crackles?** Turn off effects you aren't using and switch **Eye** off on the HAUNT page.

Every control, with a screenshot of each page, is explained in the
[full guide](plugins/Katabasis/README.md#the-pages).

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
