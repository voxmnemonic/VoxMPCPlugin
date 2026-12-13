# Katabasis

A vocal performance effect for the Akai MPC (Live III and other MPC OS 3.10.1+ standalones), by Vox (VOXTECH).
Three layers of drive that feed each other or run in parallel, a doubler, a chorus, an echo, a reverb whose
tail sinks darker and lower as it decays, a stereo motion engine for throwing the voice around a room on stage, and an auto pan that swings the whole
signal between the speakers.
The look follows Vox's [Velvet Static](https://github.com/voxmnemonic/velvet-static): oxblood curtains, bone pixel type,
scanlines, fire and blue tear light.

![pages](docs/preview/all-pages.png)

**Status: 0.3.0 (adds the MAW reverb engine; 0.2.0 added AUTO PAN). 0.1.0 loads on Vox's MPC Live III (2026-12-11); sound, pages and EYE not yet checked there; 0.2.0 and 0.3.0 not yet on the device.** Builds clean (0 errors, 0 warnings) and passes the SDK's host simulator.
The sound was checked offline with a synthetic voice and test signals (aliasing, reverb decay and echo density, 60 s
stability runs, clicks when switching things); see "Sound engine" below for the numbers.
See "Check on the device" below for what is still to check. For maintainers, [docs/SUPPORT.md](docs/SUPPORT.md)
explains every DSP block, where it came from, the code map and troubleshooting.

## Signal flow

```
input trim -> low cut -> DRIVE: Velvet / Rust / Wire (4x oversampled + ADAA; Series | Parallel | Split; Drive Mix)
                         = the voice
   voice --> GHOSTS: Doubler (two wandering "second takes", L and R) + Chorus (three taps, L C R, BBD-style band)
   voice --> ECHO  (send/return; Straight | Ping-Pong | Scatter | Rise; dark tape loop that blurs each repeat; ducks)
   voice --> CRYPT (8x4 diffuser -> 16-line body FDN -> 16-line Dark Tail FDN; Abyss octave descent; Freeze)
             or, with Engine = Maw: MAW (8-line tail generator: Dense, Regen past 100%, Node, Tone, LFO)
   HAUNT moves the four wet returns around the field; the dry voice stays centred for the PA.
   THROW opens the Echo and/or Crypt send fully while it is on; what it threw keeps ringing after release.
   voice + returns -> Mix (against the raw input, phase-aligned) -> AUTO PAN -> Output -> soft ceiling at 0 dBFS
   AUTO PAN swings everything, dry voice included, left and right with an LFO.
```

- **Velvet**: warm biased sigmoid saturation (even harmonics, a softer knee than tanh), tone from dark to open.
- **Rust**: asymmetric fuzz with a built-in gate, so it is silent between phrases.
- **Wire**: a radio/megaphone band (500 to 2800 Hz centre) into a wavefolder blended with a rectified fold.
- **Dark Tail**: feeds the room into a second, longer, darker and slower network. More Dark Tail means a longer,
  lower, murkier tail while the early reflections stay clear. **Abyss** adds an octave-down shadow of the voice
  to that tail only, and lets the tail fall through the octave shifter again, so it keeps descending until it
  drops out of hearing.
- **Haunt** modes: Orbit (the returns circle the room), Swarm (they jump to random places), Breathe (width follows
  how loud you sing) and Flicker (the wet sound stutters between sides). Spread sets how independently the four
  returns move.
- **Maw** (MAW page; Engine = Maw swaps it in for the Crypt on the same return, with a ~40 ms crossfade). A tail
  generator rather than a room: eight delay lines tuned from one **Maw Time** (5 ms to 2 s, or **Maw Sync** to the
  tempo). **Dense** goes from a plain echo (every line the same length, no mixing) to a thick smear (lines spread
  apart, mixed by an orthogonal rotation network, input diffused). **Regen** is the feedback per pass: up to 50% the
  tail decays, 50 to 75% it holds (practically endless; LFO movement slowly wears its top), above 75% the loop gain goes
  past unity and the tail swells into the **Node** and blooms by itself. **Node** is what stops it: Clean (a
  transparent tank limiter), Grit (saturation in every line), Fall (an octave-down copy of the tail fed back into it,
  each pass lower), Rise (the same, an octave up). **Maw Tone** filters inside the loop: left darkens every pass,
  right thins it. **Maw LFO**: centre off, left a random wander, right a sine, on every line (rate: **LFO Rate**).
  **Time Move** is what a Time change does: Blend crossfades to the new length (no pitch), Glide bends the pitch like
  tape, Jump swoops there in ~25 ms. Crypt (mix), Predelay, Crypt Width, Freeze and Throw work the same for both
  engines; Size, Decay, Damping, Dark Tail, Abyss and Crypt Mod only shape the Crypt. The MAW page repeats Crypt
  (mix) and Freeze so the engine can be played from one page. Inspired by how hardware "tail generator" reverbs
  behave (their public manuals); it is our own algorithm and contains no one else's code.
- **Auto Pan** (PAN page): an LFO pans the whole output, dry voice and every return, unlike Haunt, which only moves
  the wet returns. Shapes: Sine, Triangle, Square (with a ~4 ms ramp so it doesn't click) and Random (a smooth glide
  to a new place every cycle). Pan Sync locks the rate to the MPC tempo (1/64 to 2 bars); while the sequence plays,
  the sweep follows the song position, so it lands on the same beat every pass. Free runs at Pan Rate (0.05 to 10 Hz).
  Pan Depth sets how far it swings; Pan Phase sets where in the cycle it starts (0 = hard left, 180 = hard right).
  The pan law keeps a mono voice at constant power, and folds the far channel into the near one so a stereo reverb
  moves with the voice instead of half of it disappearing.

## Sound engine

How each part is built, and what was measured (offline at 44.1 kHz against the 0.1.0 engine, with `tools/soundcheck/run.sh`):

- **Drive**: all three stages run at 4x the sample rate through polyphase IIR halfband filters (images and aliases
  down ~100 to 140 dB), and every curve is antiderivative-antialiased, so even Rust's hard fuzz and Wire's folder stay
  free of the inharmonic "fizz" cheap distortion has. Aliased energy relative to the wanted harmonics, sine at full
  drive: Velvet -67 to -92 dB (was -23 to -80), Rust -52 to -87 dB (was -19 to -54), Wire -72 to -85 dB (was -24 to
  -30), all three in series -64 to -74 dB (was -18 to -29). Each stage holds its level as you turn it up (it changes
  tone, not loudness). Route changes dip the drive for 8 ms instead of jumping.
- **Doubler**: two "second takes" whose pitch (around the Detune), timing (around Dbl Time) and level wander slowly
  and independently, each with a slightly different tone. Pitch shifting uses three overlapping Hann windows with
  cubic reads, so there is no level pumping.
- **Chorus**: three taps with sine sweeps carrying a little random drift, band-limited 120 Hz to 9 kHz like a
  bucket-brigade chorus.
- **Echo**: cubic-interpolated tape delay with wow (Wobble) plus a little flutter; every repeat passes the tone filters,
  a soft tape ceiling and a short allpass that blurs it a bit more, so repeats age like tape. Mode changes dip the
  returns for 5 ms.
- **Crypt**: predelay, a 120 Hz high pass and a soft 10 kHz top, an 8-channel 4-step diffuser, a 16-line body network
  and a 16-line Dark Tail network (both with modulated cubic reads and shelving absorption, so Decay is the real decay
  time at every Size). Echo density is full within 10 ms (the old design was grainy for the first ~100 ms). With Dark
  Tail at 100 the tail's spectral centre falls from ~3.2 kHz (first half second) to ~390 Hz (2 to 3 s): it sinks.
  Freeze holds the sound without growing (it darkens very slowly). 60 s runs with every feedback at maximum
  (Abyss 100, Decay 20, Echo feedback 95) decay away with no runaway, NaN or clipping.
- **Throw** opens its returns over ~10 ms, and the doubler and chorus keep their delay lines filled, so switching any
  of them on no longer clicks.
- **Mix**: the dry signal runs through the same oversampling filters as the voice, so partial Mix never combs.

### Maw checks (offline, `tools/soundcheck/maw.py`)

- Engine = Crypt (the default) is sample-identical to 0.2.0.
- 60 s runs after a noise burst, Regen 100, every Node at Dense 0/60/100, Time 5 ms and 2 s, Tone and LFO at both ends:
  no NaN, peaks under 1.0, level settles and holds (-12 to -20 dB RMS). Regen 40 decays away; Regen 60 holds,
  losing about 6 dB a minute to LFO movement; Freeze holds within 1 dB over a minute.
- Impulse, Time 300 ms, Regen 40: Dense 0 gives clean repeats every 300 ms, 2 dB apart; Dense 50 and up fill
  80 to 90% of the tail (a smear, not repeats).
- Clicks: switching Engine either way, Node changes and Blend/Glide Time changes are no sharper than the voice itself;
  Jump makes a deliberate fast swoop (3x the voice's sharpest edge).

## Pages

| Tab | Controls |
|---|---|
| EYE | The visualizer and its omens; Input, Mix, Output, Throw (a row under the scene) |
| DRIVE | Velvet, Rust, Wire (drive, tone, level each); Route, Drive Mix, Low Cut |
| GHOSTS | Doubler (amount, detune, time, width); Chorus (mix, rate, depth, width) |
| ECHO | Echo mix, sync, time, feedback; tone, wobble, duck, mode |
| CRYPT | Crypt mix, size, decay, predelay; damping, Dark Tail, Abyss, modulation; width, Freeze |
| MAW | Engine, Dense, Regen, Node; Maw Time, Maw Sync, Maw Tone; Maw LFO, LFO Rate, Time Move; Crypt (mix), Freeze |
| HAUNT | Haunt mode, rate, depth, spread; Throw, Throw To; Eye on/off |
| PAN | Auto Pan shape, Pan Sync, Pan Rate, Pan Depth; Pan Phase |

Every page lays its controls out in columns of four, one Q-Link column each.

### Page pictures

Each effect page has a small picture that redraws as you turn its knobs:

| Page | Picture | Follows |
|---|---|---|
| DRIVE | A transfer curve and the waveform it makes, in the stage's colour (Velvet red, Rust orange, Wire blue, which throws sparks when pushed); beside it the route as a wiring diagram | the drive knob you touched last (12 steps each); Route |
| GHOSTS | The hooded figures with small blue eyes. As Double rises more of them appear, their heads tip back and a fanged mouth tears open under each chin, wider and wider, drooling at the top ("ONE MOUTH" ... "THEY ARE ALL SINGING"). Detune makes them worse: eyes that burn, bloody teeth, small bloody tongues ("THEY ARE HUNGRY"). Blue breath drifts over them with Chorus | Double (10 steps) x Detune (4 steps); Chorus |
| ECHO | A velvet hallway with a checker floor. Each repeat is a figure further down the hall, placed by the mode (single file, wall to wall, scattered, rising), with a count ("6 RETURNS"). The hall darkens as Echo goes down, the light on the floor turns from dying red to cold white with Echo Tone, the bulb swings with Wobble, a wall clock's pendulum lengthens with Echo Time (a brass plate shows the division when synced), and a figure at the front hushes you as Duck rises | Echo Mode x Feedback; Echo, Echo Tone, Wobble, Echo Time, Echo Sync, Duck |
| CRYPT | "REVERB": a stone chamber, from a cell to a cathedral with Size, with rings of sound rising from the singer (more with Decay); velvet drapes soak it up with Damping, darkness and pale hands climb with Dark Tail, the floor opens with Abyss, a censer swings with Crypt Mod, two candles move apart with Crypt Width, frost and "FROZEN" with Freeze, and the chamber fades with less Crypt. Beside it, a "REVERB TAIL" envelope: the voice, the predelay gap, early reflections, the decay | every CRYPT knob; the envelope is Predelay x Decay |
| PAN | A pendulum blade over a pit (compact). Pan Depth sets the arc between two candles, Pan Phase where the blade hangs, Auto Pan the shape scratched into the pit floor, Pan Rate the tally marks on the wall; a brass plate shows the division when synced | every PAN knob |
| MAW | A mouth in a plate of flesh (compact). Dense adds rings of teeth down the throat, Regen lights a coal that spills over the lips past 75%, Maw Time deepens the throat spiral, Maw Tone bruises or pales the lips, Node adds sparks (Grit), drips (Fall) or rising motes (Rise), Maw LFO a ragged or rippling ring, Freeze frost; with Engine on Crypt it is stitched shut ("ASLEEP") | every MAW knob |
| HAUNT | A figure and its wisps: still, orbiting, swarming, breathing or flickering; candles mark the Spread, a "RATE" trace speeds up with Haunt Rate, blue fire bursts out while Throw is on, a picture shows where Throw sends the voice, and an eye opens or is sewn shut with Eye | Haunt x Haunt Depth; Spread, Haunt Rate, Throw, Throw To, Eye |

Most layers are picture strips bound straight to their knob; the combined ones use read-only parameters 60-64
(`src/kb_views.h` picks the frame). They follow the knobs with or without audio and only redraw when a knob crosses a step.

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

Skin memory: the images total about 1 MB on disk and about 230 MB once decoded (4 bytes a pixel), most of it the page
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
| 19 | Chorus (mix) | 36-39 | Dark Tail, Abyss, Crypt Mod, Crypt Width | 66 | Auto Pan (Off, Sine, Triangle, Square, Random) |
| | | | | 67 | Pan Sync (Free, 1/64..2/1) |
| | | | | 68 | Pan Rate (0.05..10 Hz) |
| | | | | 69 | Pan Depth |
| | | | | 70 | Pan Phase (0..360 deg) |
| | | | | 71 | Engine (Crypt, Maw) |
| | | | | 72-73 | Dense, Regen |
| | | | | 74 | Maw Time (5..2000 ms, Free) |
| | | | | 75 | Maw Sync (Free, 1/64..2/1) |
| | | | | 76 | Maw Tone (-100 low-pass..+100 high-pass) |
| | | | | 77 | Node (Clean, Grit, Fall, Rise) |
| | | | | 78 | Maw LFO (-100 random..+100 sine) |
| | | | | 79 | LFO Rate (0.02..10 Hz) |
| | | | | 80 | Time Move (Blend, Glide, Jump) |

Programs: Velvet Ghost (default), Descent, Radio Seance, Choir Of One, Stage Throw, Broken Megaphone, Abyss Hymn, Clean Voice,
then (added in the UI round 3, voiced on the rebuilt engine):
- Metal: **Black Throat** (black-metal rasp: Rust and Wire in series, wide doubles, short dark room), **Death Growl**
  (thick Velvet and Rust in parallel, tight doubles, a little Abyss under it; Throw goes to the Crypt),
  **Hellfire Screams** (all three stages split, wide doubles; Throw for a quarter-note echo), **Doom Sermon** (warm
  drive, dotted-quarter tape echo, a big dark hall).
- Industrial: **Machine Prayer** (folded Wire, scattered 1/16 echoes, Flicker), **Rust Belt PA** (megaphone band-pass,
  slap echo, small room), **Static Liturgy** (Wire fold with a fast chorus, ping-pong echo, Swarm).
- Ambient: **Drowned Cathedral** (16 s hall, ping-pong echo, Breathe), **Below The Choir** (Dark Tail and Abyss at the
  top, Rise echo), **Endless Night** (20 s tail with long half-note echoes, slow Orbit; hit Freeze on a held note).

Offline with a synthetic voice every program stays within about 2 dB of the dry level, peaks below -2 dBFS and uses
5 to 7% of a Xeon core. They were voiced by measurement, not by ear: tweak and re-save on the MPC.
Then for the Maw (0.3.0, programs 18-20): Hungry Dark, Gutter Bloom, Falling Choir.

MPC Sample (Knob FX): knobs Drive (Velvet), Echo, Crypt; with SHIFT, Double, Dark Tail, Output.

## CPU

Offline, on one desktop core (Xeon 2.3 GHz): about 4.5% of real time with the default program and 7.2% with every
section at maximum (the 0.1.0 engine was 1.1% and 2.4%). The extra goes to 4x oversampling, two 16-line reverb
networks and cubic interpolation everywhere. Expect very roughly 2x that on the Live III's fast (A76) cores and more on
its slow ones; not yet benchmarked on a device (`tools/bench.sh`). Echo and Crypt are skipped while off (mix at 0, no
throw, no tail left); the drive and the ghosts always run so nothing clicks when they come in.
The Maw is cheaper than the Crypt: 2.0 to 2.9% of that core with everything on (only the engine in use runs, both
for the 40 ms of a switch).

## Check on the device (not done yet)

- Every page loads and shows its art; captions on the switch segments are readable; Q-Link columns line up.
- EYE: the eyes, tears, flames, wisp, static and meters move with a live voice, stop with silence, and **Eye** off stops them.
  Watch for pad or audio hiccups while EYE is open. The ladders fill from the bottom.
- Each page picture changes as its knobs turn (DRIVE follows the last drive knob touched), and lands on the right frame
  at both ends of each knob.
- Leave EYE open with a voice for a few minutes: an omen should appear every minute or two.
- Page changes stay quick (skin memory, see above).
- The worker's value reports must not mark the project as changed or record automation (the readouts are automatable
  since PR 5 so the MPC redraws them; check they don't dirty the project).
- Throw from a Q-Link: the echo/crypt tail keeps ringing after release.
- MAW: switch Engine while singing (no click); Regen 100 with each Node stays loud but bounded; Freeze holds;
  turn Maw Time in Blend, Glide and Jump; the MAW page's 4-way Node switch captions are readable.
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
