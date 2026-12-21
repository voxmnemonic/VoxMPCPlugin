# Katabasis

**A dark vocal effect for the Akai MPC, made for singing and screaming live.**
By Vox (VOXTECH). Free and open source (MIT).

Plug a mic into your MPC, put Katabasis on the track, and your voice goes down the stairs: three kinds of
distortion, ghostly doubles, a tape echo, a reverb whose tail sinks darker and lower as it fades, and tools to throw
your voice around the room. Every page has its own pixel-art scene that reacts as you turn the knobs.

![All seven pages of Katabasis](docs/preview/all-pages.png)

> **Test build.** Katabasis is in testing and this is not a finished release yet. It has been built and checked on
> a computer, and an early version loaded on an MPC Live III, but the current version has not been tested on a
> device yet. Save your project before you load it, and please [tell us what you find](#found-a-problem).

## Contents

- [What you need](#what-you-need)
- [Install](#install)
- [Load it on a track](#load-it-on-a-track)
- [The pages](#the-pages)
- [Presets](#presets)
- [Tips](#tips)
- [Update or remove it](#update-or-remove-it)
- [Troubleshooting](#troubleshooting)
- [Found a problem?](#found-a-problem)

## What you need

- **A standalone MPC on MPC OS 3.10.1 or later.** Made for and tested on the **MPC Live III**. Other 64-bit MPCs
  (MPC XL) should work too. The download also contains a build for the older 32-bit MPCs (Live, Live II, One, X,
  Key 61 and so on), but nobody has tried it on one yet and it may use a lot of their CPU. To check your OS version, go
  to **Preferences → Info**.
- **External plugins switched on.** Go to **Preferences → Enhancements (Beta)** and turn on both
  **Enable Enhancements** and **External Plugin Support**. Read the warning, then restart the MPC. Plugins stay hidden
  until both switches are on.
- **A USB stick or SD card**, or a USB cable to a computer.
- A mic or line input, if you want to use it live (it works on any audio too: samples, a submix, a whole beat).

It does not work in the MPC desktop software, and the MPC Studio and other controllers are not supported.

## Install

1. **Download** the Katabasis zip (`katabasis-<version>-mpc.zip`) from the
   [Releases page](https://github.com/voxmnemonic/voxmpcplugin/releases).
2. **Unzip it.** You get one folder named exactly **`VOXTECH - VST - Katabasis`**. Don't rename it.
3. **Copy that folder into a folder named `VST2 Plugins`**, using one of these:

   **USB stick or SD card (easiest)**
   - On your computer, create a folder named exactly `VST2 Plugins` at the top level (root) of the stick or card, if
     it isn't there yet.
   - Copy `VOXTECH - VST - Katabasis` into it, then eject the stick or card safely.
   - Plug it into the MPC.

   **USB cable to the MPC's internal drive**
   - Connect the MPC to your computer with USB and switch the MPC to **Controller Mode** (Computer Mode).
   - The internal drive appears on your computer as **MPC User**. Create `VST2 Plugins` at its top level if needed and
     copy `VOXTECH - VST - Katabasis` into it.
   - Eject the drive, switch the MPC back to **Standalone** mode and restart it.

   Either way the result must look like this, with the Katabasis folder directly inside `VST2 Plugins`:

   ```
   (top of the drive)
   └── VST2 Plugins
       └── VOXTECH - VST - Katabasis
           ├── plugin.json
           ├── Plugin Skins
           └── VST
   ```

That's it. If Katabasis doesn't show up, restart the MPC and see [Troubleshooting](#troubleshooting).

## Load it on a track

Katabasis is an **insert effect**. Put it wherever you would put any other MPC effect: on an audio track (for a live
mic), on a drum or keygroup program, on a submix, or on the main output.

1. Tap an empty **insert** slot (for example in the Channel Mixer).
2. In the plugin browser, open **External Plugins** (some OS versions call it External VST Plugins) and pick
   **VOXTECH → Katabasis**.
3. To sing through it live, use an audio track with your mic as its input and turn input **monitoring** on for that
   track.
4. Open the plugin to see its pages. Use the tabs along the top to move between them.

It starts on the **Velvet Ghost** preset: a warm, lightly driven voice with doubles, echo and a dark tail.

## The pages

Katabasis has seven pages. On every page the controls are laid out in columns of four, and each column lines up with
a column of **Q-Link** knobs, so you can play it by hand without looking.

Every effect page has a **SUMMONED / UNSUMMONED** switch at the top right (a lit or snuffed candle): tap it to turn
that whole effect on or off. When it's off, the page picture goes dark. Switching fades smoothly, so you can do it
while singing.

### EYE: the overview

![EYE page](docs/preview/eye.png)

A hooded figure on a stairway into fire, reacting to your voice: its eyes flare with your level, the flames show
the spectrum, blue tears grow with the reverb tail, and IN and OUT meters sit on the sides. Each effect leaves its
own mark on the scene as you hear more of it. Every minute or two, something strange may happen.

- **Input**: level into the plugin (turn up for quiet mics).
- **Mix**: how much of the effect you hear against your dry voice.
- **Output**: final level.
- **Throw**: while on, it sends your voice fully into the echo and/or reverb (pick which on the HAUNT page).
  Turn it off and the thrown tail keeps ringing.
- Six switches (DRIVE, GHOSTS, ECHO, CRYPT, HAUNT, PAN) turn each effect on or off from one place.

### DRIVE: three kinds of distortion

![DRIVE page](docs/preview/drive.png)

- **Velvet**: warm, smooth saturation. **Rust**: a raw, asymmetric fuzz with a gate, so it's silent between
  phrases. **Fuzz**: a vocal fuzz from a light hair to a wall of noise.
- Each has its amount, **Tone** and **Lvl** (level), and an ON/OFF switch.
- **Route**: Series (one into the next), Parallel, or Split. **Drive Mix**: how much of the driven voice you hear.
  **Low Cut**: removes rumble and boom before the drive.

### GHOSTS: doubler and chorus

![GHOSTS page](docs/preview/ghosts.png)

- **Double**: adds two "second takes" of your voice, left and right, that drift slightly in pitch and timing.
  **Detune**, **Dbl Time** and **Dbl Width** shape them.
- **Chorus**: a classic three-voice chorus, with **Rate**, **Depth** and **Width**.

The more Double you add, the more of the singing figures appear, and the more Detune, the worse they look.

### ECHO: tape echo

![ECHO page](docs/preview/echo.png)

- **Echo**: how much echo. **Echo Sync**: lock the time to the MPC tempo (1/64 to 2 bars) or set it free with
  **Echo Time**. **Feedback**: how many repeats.
- **Echo Tone**: dark to bright. **Wobble**: tape wow. **Duck**: the echo gets quieter while you sing and swells in
  the gaps, so the words stay clear.
- **Echo Mode**: Straight, Ping-Pong (left/right), Scatter, or Rise.

### CRYPT: the reverb

![CRYPT page](docs/preview/crypt.png)

Two reverb engines share this page. Switch with the **ENGINE** button over the picture.

- **MAW** (default): a "tail generator" more than a room. **Dense** goes from plain echoes to a thick smear.
  **Regen** is the feedback: under 50% it fades, around 50 to 75% it holds almost forever, above 75% it swells by
  itself and blooms into the **Node**, which holds it in check and colours it: Clean, Grit,
  Fall (each pass an octave lower) or Rise (an octave higher). **Maw Time**/**Maw Sync** set its size, **Maw Tone**
  darkens or thins every pass, **Maw LFO** and **LFO Rate** add movement, and **Time Move** decides what happens when
  you change the time (Blend, Glide like tape, or Jump).
- **CRYPT**: a big dark hall. With either engine, **Dark Tail** feeds a second, darker hall behind it that sinks
  lower as it fades, **Decay** sets how long it lasts, and **Abyss** adds an octave-down shadow that keeps falling.
- **Crypt**: how much reverb you hear. **FREEZE** holds the current sound for as long as it's on.

### HAUNT: move the effects around the room

![HAUNT page](docs/preview/haunt.png)

Haunt moves the ghosts, echoes and reverb around you while your own voice stays in the centre.

- **Haunt** mode: Off, Orbit (circles the room), Swarm (jumps around), Breathe (widens when you sing louder) or Flicker
  (stutters side to side). **Haunt Rate**, **Haunt Depth** and **Spread** shape it.
- **Throw** and **Throw To** (Echo, Crypt or Both): the same Throw as on the EYE page.
- **Eye**: turns the EYE page's animation off, if you want to save a little CPU.

### PAN: auto pan

![PAN page](docs/preview/pan.png)

Swings everything, dry voice included, between left and right.

- **Auto Pan** shape: Off, Sine, Triangle, Square or Random.
- **Pan Sync** to the tempo (it follows the song position while playing) or free at **Pan Rate**.
- **Pan Depth**: how far it swings. **Pan Phase**: where in the swing it starts.

## Presets

Katabasis has 31 built-in presets. Pick them from the plugin's preset list on the MPC. They were set up by
measurement, not by ear yet, so tweak them and save your own.

| Style | Presets |
|---|---|
| Everyday | **Velvet Ghost** (default), Clean Voice, Choir Of One, Stage Throw, Radio Seance, Broken Megaphone |
| Dark and deep | Descent, Abyss Hymn, Below The Choir, Endless Night, Drowned Cathedral |
| Metal | Black Throat, Death Growl, Hellfire Screams, Doom Sermon |
| Industrial | Machine Prayer, Rust Belt PA, Static Liturgy |
| Maw tails | Hungry Dark, Gutter Bloom, Falling Choir |
| Heavy distortion | Furnace Mouth, Bone Saw, Throat Of Nails, Siren Of Rust, Grave Choir Fuzz, Meat Hook PA, Sermon In Static, Blackened Wail, Iron Lung, Hellmouth |

## Tips

- **Start from a preset** in the style you want, then adjust **Mix** and **Output** on the EYE page.
- **Too loud or harsh?** Bring the drives down on DRIVE, or lower **Drive Mix**. Some heavy presets are hot by design.
- **Throw on a Q-Link or pad** is the live trick: tap it on the last word of a line and let the tail ring out.
- **Runaway Maw** (Regen above 75%): turn Regen down or tap **UNSUMMONED** on the CRYPT page to stop it.
- **Endless Night** + **FREEZE** on a held note makes a pad out of your voice.
- **MPC Sample**: Katabasis also declares Knob FX controls for the MPC Sample (Drive, Echo, Crypt; with SHIFT:
  Double, Dark Tail, Output). Not tried on one yet.

## Update or remove it

- **Update**: save your project, copy the new `VOXTECH - VST - Katabasis` folder over the old one (replace it), then
  **restart the MPC** (it keeps the old pictures in memory until a restart). If a track already had Katabasis on it,
  remove it from the insert slot and add it again.
- **Remove**: delete the `VOXTECH - VST - Katabasis` folder from `VST2 Plugins`. Projects that used it still open,
  just without the effect.

## Troubleshooting

| Problem | Try this |
|---|---|
| Katabasis isn't in the plugin list | Check MPC OS is 3.10.1 or later, that **both** Enable Enhancements and External Plugin Support are on, then restart. |
| Still not listed | The folder must be **directly** inside `VST2 Plugins` at the top of the drive. A common mistake is an extra folder from unzipping, like `VST2 Plugins/katabasis-0.5.2/VOXTECH - VST - Katabasis`. The `VST2 Plugins` name must match exactly. |
| The pages look old after an update | Restart the MPC: it caches the plugin's pictures. |
| No sound through it live | Make sure the audio track's input is your mic and monitoring is on, and that Mix and Output aren't at the bottom. |
| Crackles or dropouts | Turn off effects you aren't using (UNSUMMONED), turn **Eye** off on the HAUNT page, or use fewer copies at once. Please report it with your MPC model. |
| Clicks when switching things | Please report which control and which preset. |

## Found a problem?

Open an issue at [github.com/voxmnemonic/voxmpcplugin/issues](https://github.com/voxmnemonic/voxmpcplugin/issues),
or just tell Vox. These help the most:

- Your MPC model and MPC OS version (Preferences → Info), and the Katabasis version (in the zip's name).
- What you did, what you expected, and what happened. A photo of the screen or a short recording is great.
- Which preset or settings you were using.

## For developers

How it works inside (signal flow, how each effect is built and measured, every parameter number, CPU figures, the
on-device test list, building the skin): [docs/TECHNICAL.md](docs/TECHNICAL.md). Maintainer's guide:
[docs/SUPPORT.md](docs/SUPPORT.md). Build it from source with `bash tools/build.sh "plugins/Katabasis"` from the
repository root (see the [main README](../../README.md)).

Version history: 0.1.0 (first build), 0.2.0 Auto Pan, 0.3.0 the Maw engine, 0.4.0 Crypt and Maw on one page plus
Summoned switches and the heavy presets, 0.5.0 Fuzz replaces the Wire wavefolder and the EYE marks, 0.5.1 no pops when
effects come back and 10 to 35% less CPU, 0.5.2 no pop when you pick a preset, cleaner loud peaks, bigger buttons
(built with SDK 1.2), 0.5.3 sleeps on silence (almost no CPU on an idle track), far fewer screen updates sent to the
MPC, a lighter skin (an attempt at the whole-MPC crackle Vox heard; not yet confirmed on the device). 0.5.4 stores the
animated pictures at half size for the MPC to stretch back (less than half the memory each time the screen opens),
the second step against that crackle; not yet confirmed on the device either.

## Credits and licence

MIT, like the rest of this repository. All DSP is written for this plugin, using the MPC Plugin SDK's framework (MIT).
No third-party code is copied; the algorithms come from the public literature:

- TPT (zero-delay feedback) one-pole and state-variable filters: V. Zavalishin, *The Art of VA Filter Design*.
- Antiderivative antialiasing: J. Parker, V. Zavalishin, E. Le Bivic, "Reducing the aliasing of nonlinear waveshaping
  using continuous-time convolution", DAFx 2016 (and J. Chowdhury's ADAA notes).
- Polyphase IIR halfband oversampling filters: the two-allpass-chain structure (Valenzuela & Constantinides), as used by
  L. de Soras' HIIR library; our coefficients were designed for this plugin.
- Feedback delay network with per-line absorption: J.-M. Jot and A. Chaigne, AES 1991.
- Multichannel diffuser (delay, shuffle, Hadamard): G. Luff, "Let's Write a Reverb", Signalsmith Audio, 2021.
- Delay-line pitch shifting with overlapping windows (doubler, Abyss): standard technique. The art is drawn from code in `tools/make_skin.py`, including an original pixel
font. Colours and motifs follow Velvet Static; none of its code or bitmaps (GPL-3.0) are used.
