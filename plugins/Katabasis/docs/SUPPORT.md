# Katabasis support guide (0.3.0; 0.4.0 to 0.5.1 changes in section 0)

What Katabasis is made of, where each piece came from, how the code fits together, and what to check when
something goes wrong. Written 2026-12-12 against the combined 0.3.0 code (PRs 1 to 5: the 0.1.0 plugin, the
rebuilt engine, AUTO PAN, the MAW engine and the EYE automatable fix). Builds with 0 errors, 0 warnings and
host_sim `Result: PASS (20 passed, 0 warnings, 0 failures)`. Nothing past 0.1.0 has been checked on a Live III yet.

Katabasis is a stereo-in, stereo-out **vocal performance effect** (VST2 for MPC OS 3.10.1+, uid `VXKB`,
catalog id `katabasis`, manufacturer VOXTECH, author Vox, MIT).

---

## 0. What changed in 0.5.1 (2026-12-13, polish and performance)

- **No buffer clears in `process()`.** `kb::Life` (end of `kb_dsp.h`) runs Echo, Crypt, Maw and the hall through
  Run -> Drain (input closed, loop gains low: `setDrain(true)`) -> Flush (after `quietSamples()` > 50 ms below
  -100 dB: `clearSmall()`, then `flush(n)` = `Line::zeroAdvance` a block at a time) -> Sleep. Back to Run never
  resets. `Katabasis::reset()` (prepare) is the only place big buffers are cleared.
- Loop gains glide: `Fdn16` (gLoT_/gHiT_, 0.002 a sample) and `Maw` (gLineT_, 0.0005 a sample). A gain step on a
  ringing tank comes out one line length later as a click.
- Fades instead of switches: Abyss (`abyssSm_`, shifter wiped once silent), Maw Tone (fades out, swaps LP/HP, fades
  in), Grit, Fall/Rise shifter, Echo feedback and input, Haunt depth (per sample), engine crossfade on a sine law.
- Drive: a stage that is off skips the 4x path (10 ms crossfade, `osAmt_`); `alignDry()` keeps a 256-sample history
  so the dry filters wake warm. Fuzz curves: FuzzA x/sqrt(1+x^2), FuzzB biased algebraic sigmoid (b = 0.12), both with
  square-root antiderivatives.
- `Fdn16`: even lines modulated (cubic), odd lines fixed (linear). `kb_pan.h` uses `sinPoly`.
- Tests: `tools/soundcheck/pops.py <binary>` (about 20 switch scenarios); `harness.cpp` takes `KB_BLOCK=<n>`.

## 0a. What changed in 0.5.0 (2026-12-13)

- **Fuzz replaces Wire** (params 12-14 keep their ids `wire_*`, display names now Fuzz / Fuzz Tone / Fuzz Lvl; 88
  is Fuzz On). `shapes::FuzzA` (u/(1+|u|), F = |x| - log1p|x|) -> 5 kHz SVF low-pass -> `shapes::FuzzB` (tanh(x+0.12)
  - tanh 0.12, F = ln cosh(x+0.12) - x tanh 0.12), each with first-order ADAA; 150 Hz high-pass before, soft gate
  (0.35..1) and Tone low-pass 1.2..9.5 kHz after; gain 1 + 90 d^2; make-up from `FuzzChain`. Presets that used Wire
  were re-voiced and re-levelled (all 31 within ~1.3 dB of dry offline).
- **EYE augments**: params 90-95, written by the worker (`updateAugments()`), from per-block values the audio thread
  stores: Drive = voice envelope x Drive Mix x the largest enabled stage drive; Ghosts / Echo / Crypt = followers on
  their actual return signals; Haunt = voice x depth (mode on); Pan = voice x depth plus `pan_.position()`. -54..-6 dB
  maps to 8 frames (Pan: 5 places x 4 strengths). Frame counts live in `kb_views.h` (`kAugFrames`, `kAugPanFrames`) and
  must match `AUG_FRAMES` in make_skin.py (checked).

## 0b. What changed in 0.4.0 (UI round 5, 2026-12-13)

- **Summoned / Unsummoned**: params 81-86 (Drive On, Ghosts On, Echo On, Crypt On, Haunt On, Pan On, bool, default
  on). Drive: Drive Mix target 0. Ghosts: the doubler/chorus targets 0. Echo and Crypt: send and return scaled by a
  smoothed gain (`sm_.echoOn`, `sm_.cryptOn`); once faded the section stops and starts clean when summoned again.
  Haunt: depth eased per block (`hauntOnSm_`). Pan: depth 0 (AutoPan smooths it). All ~15-20 ms, no clicks
  (checked offline: the sharpest edge within 30 ms of a switch is no sharper than the steady sound).
- **Drive stage switches**: params 87-89 (Velvet On, Rust On, Wire On). `DriveSettings::on[s]` fades only the stage
  weight and keeps its curve: zeroing the drive instead jumped Wire's fold shape and clicked.
- **Crypt behind the Maw**: `hall_`, a second `kb::Crypt` fed by the Maw's output at Dark Tail x 0.6, mixed back at
  0.7, using the same Crypt settings. So Dark Tail, Decay, Abyss, Size, Damping and Crypt Mod shape the Maw too.
- **Engine default is Maw** (was Crypt). Programs 1-17 set Engine = Crypt explicitly, so they sound as before.
- **Pages**: the MAW tab is gone; CRYPT holds Dense, Regen, Maw Time, Maw Sync / Maw Tone, Node, Time Move, Abyss /
  Maw LFO, LFO Rate, Dark Tail, Decay / Crypt (mix), plus Engine and Freeze buttons. Size, Predelay, Damping, Crypt Mod
  and Crypt Width are no longer on a page. View Crypt (63) is still computed but no picture uses it.
- **Skin buttons** (`page_chips()` in `make_skin.py`): Button-only copies of gen_ui's toggle component (same actions,
  `buttonId` 1), with baked on/off images, no focus, placed last on each page: SUMMONED at the top right of every
  effect page, six switches on EYE, ON/OFF beside each drive knob, Engine/Freeze on CRYPT. A 2-frame `veil_<page>.png`
  strip on each On param darkens the page picture when unsummoned. Not yet tried on the device.
- **HAUNT** has three lines of explanation baked into the background and a caption per mode in the scene
  (`HAUNT_LEGEND`, `HAUNT_SAYS`; drawn at 2x2-pixel text with `fine_text()`).
- **Programs 21-30**: ten heavily distorted Maw voices (Furnace Mouth ... Hellmouth), within ~1 dB of dry offline.

## 1. The short version

- **Every line of DSP is original code written for this plugin**, under the repo's MIT licence. Nothing is copied
  from another plugin, library or product.
- The **techniques** are standard ones from published papers and articles (listed per block below, and in §3).
  Using a published technique is not copying code; none of them carry a licence that affects us.
- A few **small helpers come from the MPC Plugin SDK** (MIT, inMusic): the plugin/parameter/program framework, a
  biquad high-pass (the Low Cut), a fast sine and tanh, a xorshift random generator, and the tempo-division tables.
- **MAW is an original design**. Its control set (Dense, Regen past unity, a "node" in the loop, Time, Tone, LFO)
  was inspired by how a commercial hardware "tail generator" reverb behaves according to its public manual. That
  product's firmware is closed source, so nothing could be or was ported. The plugin code, skin and catalog never
  use that maker's or product's names (checked with grep, 2026-12-12).
- **The art** is drawn by code in `tools/make_skin.py`, including the pixel font. Colours and motifs follow Vox's
  Velvet Static project; none of its GPL code or bitmaps are used.

---

## 2. The sound engines, block by block

The order the signal meets them:

```
input trim -> Low Cut (SDK biquad HP) -> DRIVE (Velvet / Rust / Wire, 4x oversampled + ADAA) = "the voice"
   voice --> GHOSTS: Doubler (two wandering "second takes") + Chorus (three taps)          -> HAUNT moves them
   voice --> ECHO  send/return (tape-style delay, 4 modes, duck)                            -> HAUNT moves it
   voice + 30% of echo --> CRYPT send/return: Crypt reverb  OR  Maw tail generator (Engine) -> HAUNT moves it
   THROW forces the Echo and/or Crypt send open while held; the thrown tail rings on after release
   voice + returns -> global Mix against the (phase-aligned) dry input -> AUTO PAN -> Output -> soft ceiling
   EYE meters the input and the final output for the visualizer
```

### 2.1 Drive: Velvet, Rust, Fuzz (`src/kb_drive.h`)

**What it does.** Three distortion stages, each with Drive, Tone and Level. Route chooses how they connect:
Series (Velvet into Rust into Fuzz), Parallel (all three side by side, averaged) or Split (Velvet first, then Rust
and Fuzz in parallel). Drive Mix blends the distorted voice with the clean voice.

- **Velvet**: a warm "tube-like" saturation. The curve is `u / sqrt(1 + u^2)` (softer than tanh) with a bias added,
  so it bends the top and bottom of the wave differently. That adds even harmonics. A DC blocker removes the offset
  the bias leaves, and the Tone knob sweeps a low-pass from 1.5 kHz to 16 kHz.
- **Rust**: a fuzz. A 220 Hz high-pass thins the input, then an asymmetric cubic clipper (a low ceiling on the
  positive half, a high one on the negative half, like a starved transistor). It has its own gate that follows the
  input level, so it is silent between phrases. Tone is a low-pass from 900 Hz to 9 kHz.
- **Fuzz** (0.5.0, replaced the Wire wavefolder): a two-stage silicon fuzz for vocals, see section 0.

**Why it sounds clean when pushed.** Distortion creates harmonics above half the sample rate, which fold back as
harsh, unrelated tones ("aliasing"). Two defences, both stacked:

1. **4x oversampling**: the voice is upsampled to 4x the sample rate, distorted there, then filtered and brought back
   down. The filters are polyphase IIR halfbands (two chains of allpass filters), two stages of 2x each. The
   coefficients were designed offline for this plugin (stage A: 12 coefficients, ~-140 dB stopband; stage B: 4
   coefficients, ~-100 dB), in `kb_dsp.h` (`Halfband`, `Oversampler4x`).
2. **Antiderivative antialiasing (ADAA)**: instead of evaluating the curve `f(x)` at each sample, it evaluates the
   difference of its integral `F(x)` between samples, which acts like a gentle built-in low-pass on the distortion.
   Each shape supplies `f` and `F` (`shapes::Velvet/Rust/FuzzA/FuzzB`), run in double precision (`Adaa1`).

Other details: each stage's output level is auto-compensated (`makeup()` measures the curve's RMS for a sine and
scales back to the input RMS), so Drive changes tone, not loudness. A Route change dips the drive to dry for 8 ms,
switches, and comes back, so it never clicks. The global Mix's dry path runs through the same oversampling filters
(`alignDry()`), so dry and wet line up to the sample and never comb.

**Where it came from.** Original code. Techniques: TPT (zero-delay-feedback) filters from Vadim Zavalishin,
*The Art of VA Filter Design*; ADAA from Parker, Zavalishin & Le Bivic, "Reducing the aliasing of nonlinear
waveshaping using continuous-time convolution", DAFx 2016; the two-allpass-chain halfband structure from
Valenzuela & Constantinides (the same structure Laurent de Soras' HIIR library uses; HIIR's code is not used).
The three shaper curves are textbook functions combined for this plugin.

### 2.2 Doubler (`src/kb_space.h`, class `Doubler`; pitch shifter in `kb_crypt.h`)

**What it does.** Makes two "second takes" of the voice, one on each side, as if the singer double-tracked it.
Each take is a slightly late (Dbl Time, 5 to 40 ms), slightly detuned (Detune, 0 to 30 cents, opposite directions
on each side) copy. Their timing, pitch and level wander slowly and independently (a smooth random "drift"), so they
never cycle like a chorus. Each has a slightly different tone (110 Hz high-pass, 9.5 kHz or 7.8 kHz low-pass).
Double sets the level; Dbl Width narrows them towards the centre.

**How the pitch shift works.** A delay line read by three taps whose delay ramps steadily (reading faster or
slower than real time changes the pitch). Each tap is faded in and out by a Hann window, and three windows spaced a
third apart sum to a constant, so there is no level pumping. Reads use cubic (Catmull-Rom) interpolation so the
top end stays.

**Where it came from.** Original code. Delay-line pitch shifting with overlapping windows is a decades-old standard
technique (no single source). The drift generator (`Drift` in `kb_dsp.h`, smoothstep between random targets) is ours.

### 2.3 Chorus (`src/kb_space.h`, class `Chorus`)

**What it does.** Three modulated delay taps, placed left, centre and right (Chr Width spreads the outer two).
Each tap's delay sweeps around 11 ms by up to ~5.5 ms (Chr Depth) at Chr Rate, with the three sweeps a third of a
cycle apart and a little random drift mixed into each. The wet path is band-limited to 120 Hz .. 9 kHz, like a
bucket-brigade (BBD) analog chorus, so it is lush rather than metallic.

**Where it came from.** Original code; the multi-tap modulated delay is the standard chorus design.

### 2.4 Echo / tape echo (`src/kb_space.h`, class `Echo`)

**What it does.** A stereo delay up to ~4 s, free in ms (Echo Time) or synced to tempo (Echo Sync), with Feedback
up to 95%. Inside the feedback loop every repeat passes:
a tone low-pass (Echo Tone, 1.2 kHz to 12 kHz) and a 110 Hz high-pass, a short allpass "smear" (Schroeder allpass,
g = 0.35) that blurs transients more on every pass, and a soft tape-like ceiling (tanh). So repeats age and darken
like tape instead of staying digitally sharp.
**Wobble** adds wow (a slow sine plus slow noise on the delay time) and a little flutter (~5.5 Hz drift).
Changing the time glides, like a tape speed change. **Duck** turns the echo down while you sing and lets it come
up in the gaps.

Modes: **Straight** (L stays L, R stays R), **Ping-Pong** (enters left, bounces side to side), **Scatter** (each
repeat lands at a random place) and **Rise** (repeats alternate sides and spread wider each time; a new phrase
restarts the spread). A mode change dips the returns for ~5 ms so it never clicks.

**Where it came from.** Original code. Tape-delay modelling ideas (filtered, saturated loop, wow and flutter) are
common practice; the Schroeder allpass is from M. R. Schroeder's 1960s reverberation papers.

### 2.5 CRYPT reverb (`src/kb_crypt.h`)

**What it does.** A stereo algorithmic reverb built in four parts:

1. **Predelay** (0 to 250 ms) and a pre-EQ (120 Hz high-pass, soft 10 kHz top), so the reverb never gets muddy.
2. **Diffuser**: the stereo input is spread over 8 channels and passed through 4 steps of (short delays of
   different lengths, shuffle the channels and flip some polarities, mix with an 8x8 Hadamard matrix). This
   turns each syllable into a smooth, dense cloud in about 60 ms, with no flutter or "boing".
3. **Body**: a 16-line **feedback delay network (FDN)**: 16 delay lines (31 to 97 ms, scaled by Size) whose
   outputs are mixed by a 16x16 Hadamard matrix and fed back. Each line has a shelving absorption filter set from
   its own length, so **Decay is the true decay time** at any Size, and the top end dies faster above a corner that
   **Damping** lowers (9 kHz down to 1.35 kHz). **Crypt Mod** slowly moves the line lengths (cubic reads) for a lush
   shimmer without chorus wobble.
4. **Dark Tail**: a second, longer 16-line FDN (113 to 263 ms) fed from the body. It decays up to 2.5x slower and
   much darker (its corner drops towards 300 Hz), so the late sound sinks rather than hisses. The **Dark Tail** knob
   sets how much the body feeds it and how loud it is. **Abyss** feeds an octave-down copy of the voice (the same
   pitch shifter as the doubler) into the tail, and also lets the tail's own sound fall back through the shifter, so
   each pass drops another octave until it falls out of hearing.

A little of the diffuser output goes straight out as early reflections. **Crypt Width** narrows the output.
**Freeze** mutes the input, makes the loops lossless, stops the body feeding the tail and stops the modulation
(a moving read in a lossless loop slowly adds energy), so the sound holds without growing.

**Where it came from.** Original code. Techniques: FDNs with per-line absorption filters from J.-M. Jot and A.
Chaigne, "Digital delay networks for designing artificial reverberators", AES 1991 (FDNs themselves go back to
Stautner & Puckette 1982); the multichannel diffuser structure from Geraint Luff's article "Let's Write a Reverb"
(Signalsmith Audio, 2021). The article explains the idea; its code is not used. The two-network Dark Tail and the
Abyss octave descent are our own design.

### 2.6 MAW reverb mode (`src/kb_maw.h`, Engine = Maw)

**What it does.** A second engine for the same CRYPT return. Where the Crypt imitates a room, the Maw is a feedback
machine you play.

- **Tank**: 8 delay lines all tuned from one **Maw Time** (5 ms to 2 s, or **Maw Sync** to the tempo).
  **Dense** does two things at once: it spreads the line lengths apart (each line shrinks by its own fixed,
  non-harmonic fraction) and it turns up a mixing network between the lines (a 3-stage butterfly of plane
  rotations: angle 0 means each line only hears itself, 45 degrees mixes every line into every other). It also turns
  up 4 input allpasses per side. So Dense 0 is a plain repeating echo and Dense 100 is a thick smear. Every rotation
  is orthogonal, so the mixing never adds or removes energy; only Regen sets the loop gain.
- **Regen**: feedback per pass. 0 to 50% decays; 50 to 75% holds at exactly unity (an endless tail); above 75% the
  gain goes past unity (up to 1.4) and the tail swells by itself into the Node. Each line gets the gain for its own
  length, so short and long lines die together.
- **Node**, what keeps Regen above 100% bounded: **Clean** (a peak limiter over the whole tank, transparent until
  needed), **Grit** (tanh saturation in every line, more with Regen), **Fall** (Clean plus an octave-down copy of the
  tank fed back in, so each pass falls an octave), **Rise** (the same, an octave up). The limiter runs for every node.
- **Maw Tone**: a filter inside the loop. Left of centre is a low-pass (each pass darker), right is a high-pass
  (each pass thinner); the centre is off.
- **Maw LFO** / **LFO Rate**: centre off, left a smooth random wander, right a sine, on every line's length.
- **Time Move**, what a Time change does: **Blend** crossfades to the new length over 60 ms (no pitch change),
  **Glide** slews slowly (a tape-like pitch bend, ~0.45 s), **Jump** swoops there in ~25 ms.
- Shared with the Crypt: Crypt (mix), Predelay, Crypt Width, Freeze, Throw. Size, Decay, Damping, Dark Tail, Abyss and
  Crypt Mod only shape the Crypt. Switching Engine crossfades over ~40 ms (equal power); only the engine in use runs.
- Throw: the Maw reports how long its tail rings (`ringSeconds()`) so the throw hold releases at the right speed.

**Where it came from.** Original algorithm and code, written from scratch for this plugin. The building blocks are
textbook: FDNs (Jot & Chaigne 1991; Stautner & Puckette 1982), Schroeder allpasses, orthogonal rotation
butterflies. The idea of a "tail generator" controlled by Dense / Regen past unity / a node in the loop was inspired
by Noise Engineering's published Desmodus Versio manual (a hardware module). That module's firmware is closed
source and its desktop version is a paid, closed plugin, so nothing could be ported and nothing was: no code, data,
coefficients or names from it are in Katabasis. Noise Engineering is not affiliated with this project. Keep their
names out of the plugin, the skin, the presets and the catalog listing.

### 2.7 Haunt (`src/kb_space.h`, class `Haunt`)

**What it does.** Moves the four wet returns (doubler, chorus, echo, crypt) around the stereo field. The dry voice
is never moved, so it stays centred in the PA. Haunt Rate sets the speed, Haunt Depth how far they move, and
Spread how independently the four returns move.

- **Orbit**: the returns circle the room (sine positions, spaced by Spread).
- **Swarm**: they jump to random places and glide there.
- **Breathe**: the width of the returns follows how loud you sing.
- **Flicker**: the wet sound stutters hard between sides.

Each return is panned with an equal-power law, blending its own stereo image towards a panned mono copy, so a
stereo tail moves as a whole.

**Where it came from.** Original code and design.

### 2.8 Auto Pan (`src/kb_pan.h`)

**What it does.** Unlike Haunt, Auto Pan swings **the whole output** (dry voice and every return) left and right.
Shapes: Sine, Triangle, Square (with a ~4 ms ramp so it doesn't click) and Random (a smooth glide to a new random
place every cycle, biased away from the centre). Pan Rate is free (0.05 to 10 Hz) or Pan Sync locks it to the MPC
tempo; while the sequence plays, the phase comes from the song position, so the sweep lands on the same beat every
time. Pan Depth sets how far; Pan Phase where in the cycle it starts (0 = hard left, 180 = hard right).

The pan law keeps a mono voice at constant power. Towards one side the far channel is folded into the near one
(instead of just turning it down), so a stereo reverb moves with the voice instead of half of it vanishing.

**Where it came from.** Original code and design.

### 2.9 Throw (`src/Katabasis.cpp`, `process()`)

**What it does.** While Throw is on, the Echo and/or Crypt send (Throw To: Echo, Crypt, Both) is forced fully open
and its return held at about 80 to 85%, even if that effect's mix is at 0. It opens over ~10 ms (no step). After you
let go, the input stops feeding the thrown effect but its tail keeps ringing, and the hold fades with the tail
(about 4 s for the echo; 1.5x Decay for the Crypt; the Maw's own ring time for the Maw). Made for a Q-Link or pad
on stage: throw the last word of a line into the room.

**Where it came from.** Original code.

### 2.10 EYE metering (`src/kb_space.h`, class `Eye`; worker in `Katabasis.cpp`)

**What it measures** (audio thread, cheap): envelope followers on input L/R and output L/R (fast attack, ~180 ms
release); a five-band spectrum of the input (state-variable band-passes at 160, 420, 1100, 2800 and 7000 Hz); the
output's stereo position (right energy minus left, mixed with Haunt's current position) and width (side energy over
total); and the reverb tail level (from whichever engine is running).

**How it reaches the screen.** MPC gives plugins no drawing surface. So each moving part of the EYE page is a
32-frame picture strip in the skin, tied to a hidden read-only parameter (48 to 59). The audio thread stores the
levels in atomics; a worker thread wakes every 66 ms (~15 Hz), converts each to a 0..1 display value (dB scales),
quantises it to 32 steps, and only when a step changes calls `setNormalised()` + `notifyHostParameterChanged()`. It
stops when audio stops (it watches a counter the audio thread bumps) and when **Eye** is off.

The same worker drives the page pictures that need two knobs at once (view params 60 to 64, `src/kb_views.h`) and the
rare EYE "omens" (param 65: a moth, eyes in the dark, a second figure, a whisper, a hand, a bird, every 45 to 120 s).

**Where it came from.** Original code. The "read-only parameter + worker thread + FilmStrip" route is the pattern
Open MPC (sd88me, MIT) proved on hardware; see `reference/open-mpc/SDK-PORTING.md`.

### 2.11 Glue: Low Cut, Mix, Output, ceiling

- **Low Cut** (20 to 600 Hz): the SDK's `mpc::dsp::Biquad` high-pass (Q 0.707) on the input.
- **Mix**: global wet/dry against the raw input, which is run through the drive's oversampling filters first so it
  lines up with the wet signal.
- **Output** (param 0, -24 to +6 dB). Param 0 is nudged by the host on every prepare, which is why it is master volume.
- **Ceiling**: transparent below -2 dBFS (0.8), then a soft tanh knee to a hard 0 dBFS limit. Protects a PA.
- Every knob that changes level is smoothed (~15 ms) so nothing zippers.

### 2.12 What came from the SDK

From `sdk/mpc-plugin-builder-sdk/framework/` (MIT, inMusic Brands): `mpc::Plugin` (the VST2 wrapper, parameter
registry, programs, `get()/getInt()/getBool()`, `setNormalised()`, `notifyHostParameterChanged()`), `floatParam /
logParam / choiceParam / boolParam`, `ProcessContext` and its transport (bpm, playing, ppq position), `dsp/biquad.h`
(Low Cut), `dsp/math.h` (`clamp`, `fastSin01`, `fastTanh`), `dsp/noise.h` (`Xorshift32` random numbers),
`dsp/tempo.h` (`divisionNames()`, `divisionBeats()`, `beatsToSamples()` for every Sync menu). The SDK's build
tools (`build.py`, `gen_ui.py`, `validate.py`, `host_sim`, `package.py`) make the binaries and the base skin.

---

## 3. Licences and provenance in one table

| Part | Source | Licence / status |
|---|---|---|
| All DSP (`src/*.h`, `src/Katabasis.cpp`) | Written for Katabasis | MIT (this repo) |
| Halfband coefficients | Designed offline for Katabasis | MIT (this repo) |
| Plugin framework + small DSP helpers | MPC Plugin SDK 1.1 (submodule, `c2a720c`) | MIT, inMusic Brands |
| TPT filters | Zavalishin, *The Art of VA Filter Design* (book) | technique only, no code |
| ADAA | Parker, Zavalishin, Le Bivic, DAFx 2016 (paper) | technique only, no code |
| Polyphase IIR halfband | Valenzuela & Constantinides (paper); HIIR uses the same structure | technique only, no code |
| FDN + absorption | Jot & Chaigne, AES 1991; Stautner & Puckette 1982 | technique only, no code |
| Diffuser | G. Luff, "Let's Write a Reverb", Signalsmith Audio 2021 (article) | technique only, no code |
| Schroeder allpass, windowed pitch shifting, multi-tap chorus | standard textbook techniques | technique only |
| MAW control concept | inspired by a published hardware module manual (see §2.6) | idea only; no code, data or names |
| Skin art, pixel font | Drawn by `tools/make_skin.py` | MIT (this repo) |
| Look and colours | Vox's Velvet Static (GPL-3.0) | palette and motifs only; no code or bitmaps used |
| Live-visualizer pattern, UI gotchas | Open MPC docs (sd88me), copies in `reference/open-mpc/` | MIT |

---

## 4. Code map

### 4.1 Files

```
plugins/Katabasis/
  plugin.json          name, VOXTECH, version 0.3.0, uid VXKB, effect, 2 in / 2 out, Knob FX mapping, .so names
  ui.json              page layout the SDK's gen_ui.py turns into a base skin (8 pages, columns of four = Q-Link columns)
  README.md            user-facing description, parameter table, offline measurements, device checklist
  src/
    Katabasis.cpp      the plugin: parameter list (order is permanent), presets, process() wiring, Throw, Mix,
                       ceiling, the visualizer worker thread, PluginInfo (name, vendor, uid, version 300)
    kb_dsp.h           building blocks: OnePole, Svf (TPT filters), Line (delay with cubic reads), Drift,
                       Halfband/Oversampler4x, Adaa1, Hadamard 8/16, equal-power panGains
    kb_drive.h         Drive: Velvet, Rust, Fuzz shapes, routing, make-up gain, alignDry()
    kb_crypt.h         PitchShifter (used by Doubler, Abyss, Maw), Fdn16, Crypt
    kb_space.h         Doubler, Chorus, Echo, Haunt, Eye
    kb_maw.h           Maw (the second CRYPT engine)
    kb_pan.h           AutoPan
    kb_views.h         page-picture and omen frame logic for the worker (no audio code)
  skins/               generated skin, copied verbatim by the build: TUI.json, Q-Links.json, ~95 PNGs (~1.4 MB on disk,
                       ~190 MB decoded in MPC memory)
  tools/
    make_skin.py       builds skins/ from ui.json + build/params.json: restyle, EYE scene, page pictures, omens
    soundcheck/        offline DSP tests: run.sh builds harness.cpp against the current and a reference revision;
                       alias.py, ir.py, stab.py, clicks.py, lvl.py, peaks.py, demo.py, maw.py (numpy + scipy)
  docs/preview/        page preview PNGs (written by make_skin.py --preview)
  docs/SUPPORT.md      this file
  build/               generated by the SDK build; never edit, gitignored
```

Repo-level: `tools/build.sh` (build + host_sim), `tools/openmpc-package.sh` (catalog zips + checks),
`.github/workflows/release.yml` (draft release), `CLAUDE.md` (working rules and device gotchas),
`reference/open-mpc/SDK-PORTING.md` (where the SDK docs are wrong on hardware).

### 4.2 How `process()` runs (per audio block)

1. Read every parameter once and set up each block (`drive_.setup()`, `echo_.setup()`, `crypt_.setup()`,
   `maw_.setup()`, `haunt_.setup()`, `pan_.setup()`...). Sync menus are converted to samples from the host bpm.
2. Decide what must run. Echo and the reverb engines are skipped while they are silent (mix 0, no Throw, no tail
   left, no Freeze) and reset to a clean state when they come back. Drive, doubler and chorus always run so nothing
   clicks when they fade in.
3. Per sample: trim, Low Cut, Drive -> voice envelope (onsets restart the Echo's Rise mode; feeds Haunt Breathe) ->
   doubler + chorus -> echo (send, duck) -> crypt and/or maw (send = voice + 30% echo, engine crossfade) -> Haunt moves
   each return -> Mix against aligned dry -> Auto Pan -> Output -> ceiling -> Eye meters -> out.
4. After the block, the Eye levels are stored in atomics for the worker.

Realtime rules kept: no allocation (all buffers are sized in `prepare()`), no locks, no logging or file I/O in
`process()`. The worker thread starts in `prepare()` (not the constructor, so a plugin scan never starts a thread)
and is joined in the destructor.

### 4.3 Parameters (ids and order are permanent: append only)

| # | id | Name | Range / choices (default) |
|---|---|---|---|
| 0 | output | Output | -24..+6 dB (0) |
| 1 | mix | Mix | 0..100% (100) |
| 2 | input | Input | -12..+24 dB (0) |
| 3 | lowcut | Low Cut | 20..600 Hz, log (80) |
| 4 | drv_route | Route | Series, Parallel, Split (Series) |
| 5 | drv_mix | Drive Mix | 0..100% (50) |
| 6 | vel_drive | Velvet | 0..100% (30) |
| 7 | vel_tone | Velvet Tone | 0..100% (50) |
| 8 | vel_level | Velvet Lvl | -24..+6 dB (0) |
| 9 | rust_drive | Rust | 0..100% (0) |
| 10 | rust_tone | Rust Tone | 0..100% (50) |
| 11 | rust_level | Rust Lvl | -24..+6 dB (0) |
| 12 | wire_drive | Fuzz | 0..100% (0) |
| 13 | wire_tone | Fuzz Tone | 0..100% (50) |
| 14 | wire_level | Fuzz Lvl | -24..+6 dB (0) |
| 15 | dbl_amount | Double | 0..100% (0) |
| 16 | dbl_detune | Detune | 0..30 ct (12) |
| 17 | dbl_time | Dbl Time | 5..40 ms (18) |
| 18 | dbl_width | Dbl Width | 0..100% (100) |
| 19 | chr_mix | Chorus | 0..100% (0) |
| 20 | chr_rate | Chr Rate | 0.05..5 Hz, log (0.4) |
| 21 | chr_depth | Chr Depth | 0..100% (40) |
| 22 | chr_width | Chr Width | 0..100% (100) |
| 23 | echo_mix | Echo | 0..100% (0) |
| 24 | echo_sync | Echo Sync | Free, then the SDK divisions 1/64..2/1 (1/8D) |
| 25 | echo_time | Echo Time | 20..2000 ms, log (375); used when Sync = Free |
| 26 | echo_fb | Feedback | 0..95% (35) |
| 27 | echo_tone | Echo Tone | 0..100% (50) |
| 28 | echo_wobble | Wobble | 0..100% (10) |
| 29 | echo_duck | Duck | 0..100% (30) |
| 30 | echo_mode | Echo Mode | Straight, Ping-Pong, Scatter, Rise (Ping-Pong) |
| 31 | crypt_mix | Crypt | 0..100% (20) (the reverb return, for either engine) |
| 32 | crypt_size | Size | 0..100% (60) |
| 33 | crypt_decay | Decay | 0.3..20 s, log (3.5) |
| 34 | crypt_predelay | Predelay | 0..250 ms (30) |
| 35 | crypt_damp | Damping | 0..100% (40) |
| 36 | crypt_dark | Dark Tail | 0..100% (30) |
| 37 | crypt_abyss | Abyss | 0..100% (0) |
| 38 | crypt_mod | Crypt Mod | 0..100% (30) |
| 39 | crypt_width | Crypt Width | 0..100% (100) |
| 40 | crypt_freeze | Freeze | off/on (off) |
| 41 | haunt_mode | Haunt | Off, Orbit, Swarm, Breathe, Flicker (Off) |
| 42 | haunt_rate | Haunt Rate | 0.02..8 Hz, log (0.2) |
| 43 | haunt_depth | Haunt Depth | 0..100% (50) |
| 44 | haunt_spread | Spread | 0..100% (70) |
| 45 | throw | Throw | off/on (off) |
| 46 | throw_dest | Throw To | Echo, Crypt, Both (Both) |
| 47 | eye | Eye | off/on (on) |
| 48-51 | eye_in_l, eye_in_r, eye_out_l, eye_out_r | Eye In L/R, Eye Out L/R | read-only 0..1, written by the worker |
| 52-54 | eye_pos, eye_width, eye_tail | Eye Pos, Eye Width, Eye Tail | read-only 0..1 |
| 55-59 | eye_b1 .. eye_b5 | Eye Band 1-5 | read-only 0..1 |
| 60-64 | view_drive, view_ghosts, view_echo, view_crypt, view_haunt | View ... | read-only 0..1, picture frame index |
| 65 | eye_omen | Eye Omen | read-only 0..1, omen frame |
| 66 | pan_mode | Auto Pan | Off, Sine, Triangle, Square, Random (Off) (0.2.0) |
| 67 | pan_sync | Pan Sync | Free, 1/64..2/1 (Free) |
| 68 | pan_rate | Pan Rate | 0.05..10 Hz, log (0.5) |
| 69 | pan_depth | Pan Depth | 0..100% (100) |
| 70 | pan_phase | Pan Phase | 0..360 deg (0) |
| 71 | crypt_engine | Engine | Crypt, Maw (Crypt) (0.3.0) |
| 72 | maw_dense | Dense | 0..100% (60) |
| 73 | maw_regen | Regen | 0..100% (40) |
| 74 | maw_time | Maw Time | 5..2000 ms, log (220); used when Maw Sync = Free |
| 75 | maw_sync | Maw Sync | Free, 1/64..2/1 (Free) |
| 76 | maw_tone | Maw Tone | -100 (low-pass)..+100 (high-pass) (0 = off) |
| 77 | maw_node | Node | Clean, Grit, Fall, Rise (Clean) |
| 78 | maw_lfo | Maw LFO | -100 (random)..+100 (sine) (20) |
| 79 | maw_lfo_rate | LFO Rate | 0.02..10 Hz, log (0.3) |
| 80 | maw_move | Time Move | Blend, Glide, Jump (Blend) |
| 81-86 | drive_on, ghosts_on, echo_on, crypt_on, haunt_on, pan_on | Drive On ... Pan On | bool (on): Summoned |
| 87-89 | vel_on, rust_on, wire_on | Velvet On, Rust On, Fuzz On | bool (on): drive stage switches |
| 90-95 | aug_drive ... aug_pan | Eye Drive ... Eye Pan | 0..1 read-only: EYE augments (0.5.0) |

Engine (71) defaults to Maw since 0.4.0. All 96 are automatable (since PR 5; see troubleshooting). The read-only ones (48-65) are only ever written by the
plugin. The numbers in the `enum P` at the top of `Katabasis.cpp` must match this order; new parameters go at the end.

### 4.4 Skin, TUI and view params

- `ui.json` lists the 7 pages (EYE, DRIVE, GHOSTS, ECHO, CRYPT, HAUNT, PAN; MAW merged into CRYPT in 0.4.0) and their controls in columns of
  four; each column maps to a Q-Link column.
- The SDK's `gen_ui.py` turns it into a base `TUI.json` + `Q-Links.json`; `tools/make_skin.py` then restyles every
  page (velvet curtains, pixel knobs, switch segments with captions baked into the art because labels on top of
  buttons swallow taps), builds the EYE scene, and draws the page pictures and omens. Output goes to `skins/`, which
  the build copies verbatim into `Plugin Skins/`.
- Picture layers are `Image` FilmStrips. Most bind straight to a user knob (`Parameter <n>`), so a scene answers
  every knob without huge frame counts. Where a picture needs two knobs at once, a view param (60-64) picks the frame,
  computed by `kb_views.h` in the worker: DRIVE 3 stages x 12 levels, GHOSTS shimmer 4 x 4, ECHO 4 modes x 6 feedback
  steps, CRYPT tail graph 4 predelay x 8 decay, HAUNT 5 modes x 6 depth steps, omens 64 frames.
  **The frame counts in `kb_views.h` must match `VIEW_FRAMES` / `OMENS` in `make_skin.py`** (checked when it runs).
- A view value for an N-frame strip is sent as `(frame + 0.001) / (N - 1)`, so the right frame survives the host
  rounding either way.
- Limits: no image taller than 16,384 px (the tallest are 11,430 px knob strips); only Titillium Web, Roboto and Nexa
  render as live text, so all other text is baked into PNGs; file names must be exFAT-safe.
- To change the skin: `bash tools/build.sh "plugins/Katabasis"` (refreshes `build/params.json`), then
  `python3 plugins/Katabasis/tools/make_skin.py --preview`, then build again. Colours live in `PALETTE`.

### 4.5 Presets (programs)

Built in `addPrograms()` in `Katabasis.cpp`: each starts from every parameter's default and sets a few.

| # | Name | Idea |
|---|---|---|
| 0 | Velvet Ghost | the defaults: light Velvet, a little Crypt |
| 1 | Descent | Velvet, doubles, echo, long dark Crypt with Abyss, slow Orbit |
| 2 | Radio Seance | dark Fuzz over a 300 Hz low cut, scattered echo, Swarm |
| 3 | Choir Of One | heavy doubles and chorus, bigger room, Breathe |
| 4 | Stage Throw | dry-ish voice; Throw sends to echo and Crypt |
| 5 | Broken Megaphone | all three drives split, high low cut |
| 6 | Abyss Hymn | 14 s Crypt, full Dark Tail, Abyss 70 |
| 7 | Clean Voice | no drive, no reverb |
| 8-11 | Black Throat, Death Growl, Hellfire Screams, Doom Sermon | metal |
| 12-14 | Machine Prayer, Rust Belt PA, Static Liturgy | industrial |
| 15-17 | Drowned Cathedral, Below The Choir, Endless Night | ambient, reverb-heavy |
| 18-20 | Hungry Dark, Gutter Bloom, Falling Choir | MAW engine (0.3.0) |
| 21-30 | Furnace Mouth, Bone Saw, Throat Of Nails, Siren Of Rust, Grave Choir Fuzz, Meat Hook PA, Sermon In Static, Blackened Wail, Iron Lung, Hellmouth | heavy distortion on the Maw (0.4.0) |

Presets 8-20 were voiced by measurement offline (within ~2 dB of the dry level, peaks under -2 dBFS), not by ear on
the MPC: tweak and re-save there. Program order is not part of a saved project's identity, but keep it stable anyway.

### 4.6 Build and test

```sh
git submodule update --init                  # fresh clone (build.sh does it if missing)
bash tools/build.sh "plugins/Katabasis"      # native + arm32 + arm64, validate, host_sim test
```

- First build in a fresh container ~2 min (pip-installs `ziglang`), rebuilds ~10 s.
- Done means: `0 errors, 0 warnings` and `Result: PASS` from host_sim (20 checks).
- host_sim runs faster than real time, so it can't show the ~15 Hz worker; use a harness that sleeps between blocks
  for that (how PR 5 checked the EYE feed).
- Offline sound checks: `bash plugins/Katabasis/tools/soundcheck/run.sh [ref]` (needs g++, numpy, scipy) for
  aliasing, reverb decay, stability, clicks, levels and demo WAVs; `python3 plugins/Katabasis/tools/soundcheck/maw.py`
  for the Maw.
- CPU (offline, one Xeon 2.3 GHz core): ~4.5% default program, ~7.2% everything at max; the Maw 2.0 to 2.9%. Expect
  roughly 2x on the Live III's fast cores. Not benchmarked on a device yet (`tools/bench.sh`).

### 4.7 Packaging and install

- Build output: `plugins/Katabasis/build/VOXTECH - VST - Katabasis/` (`plugin.json`, `version.xml`,
  `Plugin Skins/`, `VST/katabasis-arm32.so`, `VST/katabasis-arm64.so`).
- Quick share zip: `python3 ~/mpc-sdk/tools/package.py "plugins/Katabasis"`.
- Install on the Live III: copy the `VOXTECH - VST - Katabasis` folder into `VST2 Plugins/` at the root of a USB stick
  or SD card (or the "MPC User" drive in Controller Mode). Replacing a version: delete the old folder first, restart
  the MPC (skins are cached), then remove and re-add the plugin on the track.
- Release through Open MPC: follow "Distributing through Open MPC" in `CLAUDE.md`
  (`bash tools/openmpc-package.sh "plugins/Katabasis" 0.3.0 katabasis voxmnemonic/voxmpcplugin MIT`, both catalog
  checks `OK (0 warnings)`, draft release from CI, Vox tests on the device, then publish).

---

## 5. Troubleshooting

**The EYE (or the DRIVE/GHOSTS/ECHO/CRYPT/HAUNT pictures) doesn't move on the MPC.**
The automatable gotcha (PR 5, 2026-12-12). The worker reports its hidden values with `notifyHostParameterChanged`.
In the engine-v2 build those params were registered `automatable = false`, and on Vox's Live III the EYE stayed
still, although a real-time harness showed the plugin side updating them. Open MPC's proven live meters are
automatable params, so the likely cause is that MPC ignores updates for params it was told can't be automated. Fix:
every param the plugin moves by itself (48-65) is now automatable. Side effect: they show in MPC's automation lists;
don't record automation on them. If it still doesn't move: check **Eye** is on (HAUNT page), audio is actually
playing through the plugin (the worker stops when `process()` isn't being called), and restart the MPC so the new
skin loads. Rule for the future: never register a worker-written param as non-automatable. (Still to confirm on the
device with the combined 0.3.0 build.)

**The edit screen shows no tabs, or a page is blank.** `TUI.json` failed to parse. Run
`python3 ~/mpc-sdk/tools/validate.py plugins/Katabasis`, then rerun `make_skin.py` and rebuild.

**The old look is still there after an update.** Skins are cached: restart the MPC, then remove and re-add the
plugin on the track.

**A saved project loads with knobs in the wrong places.** Someone changed the parameter order, an id, or the uid.
These are permanent: only append new params at the end of `enum P` and of the `addParam` calls.

**A Sync knob doesn't follow the tempo.** The host reports no tempo, so the SDK falls back to 120 bpm. Auto Pan only
locks its phase to the song while the transport is playing.

**The Maw gets loud and won't die away.** That is Regen above 50% doing its job (50-75% holds forever, above 75%
grows into the Node). Lower Regen, or set Crypt to 0. The tank limiter keeps it bounded under 0 dBFS.

**Freeze slowly changes colour.** Expected: the frozen Crypt darkens very slowly; the frozen Maw holds within ~1 dB a
minute.

**Clipping or a squashed sound at high levels.** The output ceiling starts at -2 dBFS. Lower Output or Input; the
drive stages already hold their own level.

**Audio or pad hiccups with the EYE open.** Screen redraws cost the MPC's screen thread. Turn **Eye** off on the HAUNT
page to stop all EYE updates and omens.

**A pick-list (menu) opens empty.** Native `MenuOverlay`/`ComboBox` lists are empty for external plugins on MPC. Katabasis
uses drawn switch segments; keep it that way.

**`git status` shows every PNG changed after `make_skin.py`.** It rewrites PNGs with identical pixels but different
bytes. Restore the ones you didn't mean to change (`git checkout -- <files>`) before committing.

**A new feature clicks when it switches on.** Effects that start from an idle delay line click; keep their lines running
(like the doubler and chorus) or give them a `kb::Life` drain/flush/sleep cycle (like Echo and Crypt). Never clear a
big buffer inside `process()`: a few MB of memset in one block is an audible pop on the MPC. A gain that multiplies a
feedback loop must glide, not step.

**Aliasing returned after editing a shaper.** Its antiderivative `F` must be continuous everywhere (check `F(0)` of
piecewise or periodic curves), and a 2x->4x halfband stage must be one filter run over the whole 2x stream.

### Stale notes found while writing this

- `README.md` "Check on the device" said the readouts are flagged non-automatable; fixed in this PR.
- `CLAUDE.md` described the proven visualizer route as `automatable = false`; fixed in this PR to match PR 5.
- The header comment of `Katabasis.cpp` said "2x oversampled" and "8-line" FDNs; it is 4x and 16 lines. Fixed (comment only).
