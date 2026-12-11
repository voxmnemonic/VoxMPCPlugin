# Katabasis

A vocal performance effect for the Akai MPC (Live III and other MPC OS 3.10.1+ standalones), by Vox (VOXTECH).
Three layers of drive that feed each other or run in parallel, a doubler, a chorus, an echo, a reverb whose
tail sinks darker and lower as it decays, and a stereo motion engine for throwing the voice around a room on stage.
The look follows Vox's [Velvet Static](https://github.com/voxmnemonic/velvet-static): oxblood curtains, bone pixel type,
scanlines, fire and blue tear light.

![pages](docs/preview/all-pages.png)

**Status: 0.1.0. Loads on Vox's MPC Live III (2026-12-11); sound, pages and EYE not yet checked there.** Builds clean (0 errors, 0 warnings) and passes the SDK's host simulator.
The sound was checked offline with a synthetic voice (levels, tails, no NaNs or clipping beyond the output ceiling).
See "Check on the device" below for what is still to check.

## Signal flow

```
input trim -> low cut -> DRIVE: Velvet / Rust / Wire (2x oversampled; Series | Parallel | Split; Drive Mix)
                         = the voice
   voice --> GHOSTS: Doubler (two detuned late copies, L and R) + Chorus (three taps, L C R)
   voice --> ECHO  (send/return; Straight | Ping-Pong | Scatter | Rise; dark tape loop; ducks under the voice)
   voice --> CRYPT (8-line body network -> 8-line Dark Tail network; Abyss octave-down shadow; Freeze)
   HAUNT moves the four wet returns around the field; the dry voice stays centred for the PA.
   THROW opens the Echo and/or Crypt send fully while it is on; what it threw keeps ringing after release.
   voice + returns -> Mix (against the raw input) -> Output -> soft ceiling at 0 dBFS
```

- **Velvet**: warm biased-tanh saturation (even harmonics), tone from dark to open.
- **Rust**: asymmetric fuzz with a built-in gate, so it is silent between phrases.
- **Wire**: a radio/megaphone band (500 to 2800 Hz centre) into a rectifier and wavefolder.
- **Dark Tail**: feeds the room into a second, longer, darker and slower network. More Dark Tail means a longer,
  lower, murkier tail while the early reflections stay clear. **Abyss** adds an octave-down shadow of the voice
  to that tail only.
- **Haunt** modes: Orbit (the returns circle the room), Swarm (they jump to random places), Breathe (width follows
  how loud you sing) and Flicker (the wet sound stutters between sides). Spread sets how independently the four
  returns move.

## Pages

| Tab | Controls |
|---|---|
| EYE | The visualizer and its omens; Input, Mix, Output, Throw (a row under the scene) |
| DRIVE | Velvet, Rust, Wire (drive, tone, level each); Route, Drive Mix, Low Cut |
| GHOSTS | Doubler (amount, detune, time, width); Chorus (mix, rate, depth, width) |
| ECHO | Echo mix, sync, time, feedback; tone, wobble, duck, mode |
| CRYPT | Crypt mix, size, decay, predelay; damping, Dark Tail, Abyss, modulation; width, Freeze |
| HAUNT | Haunt mode, rate, depth, spread; Throw, Throw To; Eye on/off |

Every page lays its controls out in columns of four, one Q-Link column each.

### Page pictures

Each effect page has a small picture that redraws as you turn its knobs:

| Page | Picture | Follows |
|---|---|---|
| DRIVE | A transfer curve and the waveform it makes, in the stage's colour (Velvet red, Rust orange, Wire blue, which throws sparks when pushed); beside it the route as a wiring diagram | the drive knob you touched last (12 steps each); Route |
| GHOSTS | A choir of hooded doubles ("ONE MOUTH" up to "NINE MOUTHS") in a blue shimmer | Double (5 steps) x Chorus (5 steps) |
| ECHO | The repeats as bars in L and R lanes, with a count ("6 RETURNS") | Echo Mode x Feedback (8 steps) |
| CRYPT | A door in a velvet wall, darkness pouring from it ("SHALLOW" to "NO FLOOR") | Size (6 steps) x Dark Tail (6 steps) |
| HAUNT | A figure and its wisps: still, orbiting, swarming, breathing or flickering side to side | Haunt mode x Haunt Depth (6 steps) |

They are picture strips bound to read-only parameters 60-64 (`src/kb_views.h` picks the frame). They follow the knobs
with or without audio and only redraw when a knob crosses a step.

### Omens

Every 45 to 120 seconds, while audio runs and **Eye** is on, one short event plays on the EYE page (never the same
twice in a row, about 1.5 s each): a moth, red eyes opening in the dark, a pale second figure, a whisper ("DO NOT" ...
"LOOK BACK"), a hand rising from the fire, a blue bird crossing. They are frames of one read-only parameter (65).

### The EYE visualizer

A hooded figure stands on a stair that goes down into fire. Its eyes flare with the input level, blue tears run
longer as the reverb tail grows, five flame columns are the spectrum (160, 420, 1100, 2800, 7000 Hz), a blue wisp
drifts to where the sound sits in the stereo field, static spreads from the figure's sides with stereo width, and
40-rung ladders show input and output. The controls sit in one row under the scene.

How it works: the MPC gives plugins no drawing surface, so each moving part is a 32-frame picture strip tied to a
read-only parameter (48 to 59). The audio thread measures levels; a worker thread reports them to the MPC about
15 times a second, only while audio runs and only when a value moves a visible step. The ladders are picture strips
too: the first build used `Meter` widgets, which showed only their peak-hold marks on Vox's Live III. The flame strips
were seen moving on the device (2026-12-11).

Skin memory: the images total about 1 MB on disk and about 150 MB once decoded (4 bytes a pixel), most of it the page
pictures. No strip is taller than 11,430 px (the knob strips; Open MPC warns that images over 16,384 px misdraw).

Screen redraws cost the MPC's screen thread (Open MPC measured 25 to 55% of a core for one large strip at 15 fps).
The EYE parts are small and only move with sound. Turn **Eye** off on the HAUNT page to stop all of it.

## Parameters (order is permanent once released: append only)

| # | Name | # | Name | # | Name |
|---|---|---|---|---|---|
| 0 | Output (-24..+6 dB) | 20 | Chr Rate | 40 | Freeze |
| 1 | Mix | 21 | Chr Depth | 41 | Haunt (Off, Orbit, Swarm, Breathe, Flicker) |
| 2 | Input (-12..+24 dB) | 22 | Chr Width | 42 | Haunt Rate (0.02..8 Hz) |
| 3 | Low Cut (20..600 Hz) | 23 | Echo (mix) | 43 | Haunt Depth |
| 4 | Route (Series, Parallel, Split) | 24 | Echo Sync (Free, 1/64..2/1) | 44 | Spread |
| 5 | Drive Mix | 25 | Echo Time (20..2000 ms, Free) | 45 | Throw |
| 6-8 | Velvet, Velvet Tone, Velvet Lvl | 26 | Feedback (0..95%) | 46 | Throw To (Echo, Crypt, Both) |
| 9-11 | Rust, Rust Tone, Rust Lvl | 27 | Echo Tone | 47 | Eye |
| 12-14 | Wire, Wire Tone, Wire Lvl | 28 | Wobble | 48-51 | Eye In L/R, Eye Out L/R (read-only) |
| 15 | Double | 29 | Duck | 52-54 | Eye Pos, Eye Width, Eye Tail (read-only) |
| 16 | Detune (0..30 ct) | 30 | Echo Mode (Straight, Ping-Pong, Scatter, Rise) | 55-59 | Eye Band 1-5 (read-only) |
| 17 | Dbl Time (5..40 ms) | 31 | Crypt (mix) | 60-64 | View Drive, Ghosts, Echo, Crypt, Haunt (read-only) |
| 18 | Dbl Width | 32-35 | Size, Decay (0.3..20 s), Predelay (0..250 ms), Damping | 65 | Eye Omen (read-only) |
| 19 | Chorus (mix) | 36-39 | Dark Tail, Abyss, Crypt Mod, Crypt Width | | |

Programs: Velvet Ghost (default), Descent, Radio Seance, Choir Of One, Stage Throw, Broken Megaphone, Abyss Hymn, Clean Voice.

MPC Sample (Knob FX): knobs Drive (Velvet), Echo, Crypt; with SHIFT, Double, Dark Tail, Output.

## CPU

Offline, on one desktop core (Xeon 2.3 GHz), a 10 s render costs 1.2 to 2.0% of real time per program and 2.6% with
every section at maximum. Expect several times that on the Live III's fast cores; it has not been benchmarked on a
device. Sections that are off (mix at 0, no throw, no tail left) are skipped.

## Check on the device (not done yet)

- Every page loads and shows its art; captions on the switch segments are readable; Q-Link columns line up.
- EYE: the eyes, tears, flames, wisp, static and meters move with a live voice, stop with silence, and **Eye** off stops them.
  Watch for pad or audio hiccups while EYE is open. The ladders fill from the bottom.
- Each page picture changes as its knobs turn (DRIVE follows the last drive knob touched), and lands on the right frame
  at both ends of each knob.
- Leave EYE open with a voice for a few minutes: an omen should appear every minute or two.
- Page changes stay quick (skin memory, see above).
- The worker's value reports must not mark the project as changed or record automation (the readouts are flagged
  non-automatable).
- Throw from a Q-Link: the echo/crypt tail keeps ringing after release.
- Save and reload a project; uninstall.

## Building the skin

The skin is generated: `ui.json` (layout) -> the SDK's `gen_ui.py` -> `tools/make_skin.py` (restyle, EYE page, art)
-> `skins/`, which the build copies verbatim. After changing parameters or `ui.json`:

```sh
bash tools/build.sh "plugins/Katabasis"                  # refreshes build/params.json
python3 plugins/Katabasis/tools/make_skin.py --preview    # rewrites skins/ and docs/preview/
bash tools/build.sh "plugins/Katabasis"                  # builds with the new skin
```

Colours live in `PALETTE` at the top of `make_skin.py`.

## Credits and licence

MIT, like the rest of this repository. All DSP is written for this plugin (textbook structures: TPT filters,
Hadamard feedback delay networks, Schroeder allpass diffusers, a two-tap crossfading pitch shifter), using the
MPC Plugin SDK's framework (MIT). The art is drawn from code in `tools/make_skin.py`, including an original pixel
font. Colours and motifs follow Velvet Static; none of its code or bitmaps (GPL-3.0) are used.
