# Katabasis: technical notes

The player's guide is [../README.md](../README.md). This page is for people who want to know how Katabasis works
inside: the signal flow, how each effect is built and measured, every parameter number, CPU figures, the on-device
test list and how the skin is generated. Maintainers should also read [SUPPORT.md](SUPPORT.md) (every DSP block, its
origin, the code map and troubleshooting).

## Signal flow

```
input trim -> low cut -> DRIVE: Velvet / Rust / Fuzz (4x oversampled + ADAA; Series | Parallel | Split; Drive Mix)
                         = the voice
   voice --> GHOSTS: Doubler (two wandering "second takes", L and R) + Chorus (three taps, L C R, BBD-style band)
   voice --> ECHO  (send/return; Straight | Ping-Pong | Scatter | Rise; dark tape loop that blurs each repeat; ducks)
   voice --> CRYPT (8x4 diffuser -> 16-line body FDN -> 16-line Dark Tail FDN; Abyss octave descent; Freeze)
             or, with Engine = Maw (the default since 0.4.0): MAW (8-line tail generator: Dense, Regen past
             100%, Node, Tone, LFO) -> a second Crypt behind it, fed by the Maw at the Dark Tail amount
   Each effect can be Summoned (on) or Unsummoned (bypassed); switching crossfades over ~15 ms.
   HAUNT moves the four wet returns around the field; the dry voice stays centred for the PA.
   THROW opens the Echo and/or Crypt send fully while it is on; what it threw keeps ringing after release.
   voice + returns -> Mix (against the raw input, phase-aligned) -> AUTO PAN -> Output -> soft ceiling at 0 dBFS
   AUTO PAN swings everything, dry voice included, left and right with an LFO.
```

- **Velvet**: warm biased sigmoid saturation (even harmonics, a softer knee than tanh), tone from dark to open.
- **Rust**: asymmetric fuzz with a built-in gate, so it is silent between phrases.
- **Fuzz** (0.5.0; replaced the Wire wavefolder): a two-stage silicon fuzz voiced for vocals. A 150 Hz high-pass
  first (no mud, no boom on plosives), a rounded soft clipper, a 5 kHz smoother, then a slightly biased tanh (a touch
  of even harmonics). Gain runs up to about 91x, so it goes from a light hair on the voice to a wall of fuzz; Fuzz
  Tone is a low-pass from 1.2 to 9.5 kHz. A soft gate (down to 35%, not to silence like Rust) keeps the hiss down
  between phrases while tails still sing. Offline its level stays within 0.4 dB from 20 to 100 and aliasing stays
  64 to 99 dB under the harmonics.
- **Dark Tail**: feeds the room into a second, longer, darker and slower network. More Dark Tail means a longer,
  lower, murkier tail while the early reflections stay clear. **Abyss** adds an octave-down shadow of the voice
  to that tail only, and lets the tail fall through the octave shifter again, so it keeps descending until it
  drops out of hearing.
- **Haunt** modes: Orbit (the returns circle the room), Swarm (they jump to random places), Breathe (width follows
  how loud you sing) and Flicker (the wet sound stutters between sides). Spread sets how independently the four
  returns move.
- **Maw** (CRYPT page; Engine = Maw, the default since 0.4.0, swaps it in for the Crypt on the same return, with a ~40 ms crossfade). A tail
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
  engines. Since 0.4.0 the Maw's output also falls into a dark crypt behind it (a second Crypt network): **Dark Tail**
  sets how much, and Decay, Abyss, Size, Damping and Crypt Mod shape it, so those knobs work with either engine. Inspired by how hardware "tail generator" reverbs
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
  down ~100 to 140 dB), and every curve is antiderivative-antialiased, so even Rust's hard fuzz and the Fuzz stay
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

**0.5.4 skin diet (2026-12-21).** The 0.5.3 build has not been on the device yet; Vox described the same whole-MPC
crackle again (still there after Katabasis came off every track, gone once it was deleted). The skin is the one suspect
that outlives the instances: each skin load adds its unpacked pictures to the filmstrip RAM disk until a power-off.
`STRIP_SCALE = 2` in make_skin.py: every FilmStrip image layer is stored at half width and height (every other row and
column of the 4x pixel art, its scanline row kept) and the MPC stretches it to the layer's bounds (SDK ui-reference
6.6: "A FilmStrip frame is stretched to the entry's bounds"). Bounds, frame counts and `TUI.json` are unchanged.
Unpacked per load: 132 -> 58 MB in all (FilmStrip image layers ~91 -> ~23 MB; the page backgrounds, 22.5 MB, are
`Regular` images, drawn unscaled, so they stay; the knob and fader strips, ~13 MB, are the UI kit's). An offline
stretch back (nearest and bilinear) of a Ghosts frame is indistinguishable from the 0.5.3 art at the device's size.
No code or parameter change (version 504). 0 errors, 0 warnings, host_sim PASS (20 passed, 0 warnings).
If 0.5.4 still crackles, the next test is a beta (own name + uid) with the EYE worker removed (no plugin->host reports
at all), to tell the two remaining mechanisms apart.

**0.5.3 whole-MPC crackle hunt (2026-12-18).** Vox: with Katabasis installed, all audio on the MPC crackled as soon
as anything played, even with Katabasis not switched on on any track; deleting it stopped it. CPU and RAM read under
20%. The `.so` itself does nothing at load (no static initialisers, only `VSTPluginMain` exported, the SDK restores
FPCR after each block), so the suspects are what a living instance does around the audio engine:
- **Reports to the host.** The EYE worker sent every visible change of 24 read-only values with `audioMasterAutomate`,
  ~110 a second with sound playing (measured in a real-time harness). MPC handles each one synchronously and can wait
  on its UI thread (Open MPC measured audio-worker stalls on a Live III from a plugin whose meters reported all the
  time). Now: 10 Hz tick (was 15), 16 steps per readout (was 32), at most 4 readouts a tick, biggest moves first:
  ~55 -> at most 40 a second with sound, and **none** while Katabasis sleeps, the host is not processing it, or the Eye is off.
- **Worker priority.** The SDK can run `prepare()` lazily on the audio thread; a `std::thread` created there inherits
  MPC's real-time scheduling and its pin to the audio cores. The worker now makes itself a normal SCHED_OTHER thread on
  all cores first thing (as Open MPC's wrapper does with `PTHREAD_EXPLICIT_SCHED`).
- **Sleep on silence.** Before, Katabasis cost the same on silence as on a voice (~4.5% of a 128-frame block on the
  Xeon for the default program, all of it the Maw + dark hall + drive running on zeros). Now, after 5 s of silence in
  and out (input and output below -100 dBFS, longer than the 4.2 s echo line, Throw and Freeze off) `process()` only
  writes zeros: 0.01% of a block. The first block with sound wakes it with no delay; nothing is cleared, so no click.
  A fresh instance starts asleep. Output before sleeping is bit-identical to 0.5.2 (max diff while silent 4.5e-6, below
  the -100 dB threshold); after waking the reverb's slow modulators carry on from where they stopped.
- **Re-prepare** (every resume and block-size change) no longer reallocates the ~12 MB of delay lines when the sample
  rate is unchanged; it only clears them.
- **Skin load.** The MPC unpacks every skin picture into a RAM disk at each skin load and frees it only at power-off
  (Open MPC, Live III). Fewer frames (Drive 3 x 6, Ghosts 8 Double x 2 Detune, Echo 4 x 3, Haunt 5 x 3, EYE readouts
  16, omens 33 at 300 ms a frame): 173 -> 132 MB unpacked per load, art unchanged. `STRIP_SCALE = 2` in make_skin.py
  would halve every strip (64 MB) if a device test shows the MPC's stretch keeps the pixel art sharp.
- Unchanged and re-measured: every click test in `tools/soundcheck` and every level equal to 0.5.2.

**0.5.2 crackle pass and SDK 1.2 (2026-12-16).** Vox still heard some crackle on the Live III. Offline hunt
(new `tools/soundcheck/knobs.py`: every knob turned min -> max -> min in 10 ms steps like a Q-Link; `pops.py` and
choice switches; per-block CPU over 5 runs; program changes through the harness's new `@t:P=n` events):
- **Picking a preset** made the SDK call `reset()` on the audio thread (it does that after every program change or
  state load), which cleared every delay line, ~8x a normal block's CPU (35-45% of a 128-frame block on the Xeon,
  more on the MPC), and cut all tails dead. On the audio thread `reset()` now does nothing: the new settings glide in
  like knob moves, unused returns drain and wipe themselves (`kb::Life`). The full clear runs from `prepare()`.
  Program-change block: 35-45% -> 8-10% of the block.
- **Loud peaks**: a stereo-linked peak limiter (0.5 ms attack, 120 ms release, -2 dBFS) now rides the gain before
  the soft ceiling, instead of the knee squaring off each peak. A 3.7 kHz sine pushed 6 dB over: aliasing -45 ->
  -59 dB, peak 0.99 -> 0.80; presets that touched 1.0 with a hot voice now peak at 0.94-0.96.
- **Maw LFO through its centre** (sine <-> random) jumped every read head: a -55 dBFS click. The shape now glides
  (-87 dBFS, the noise floor of the test).
- Everything else measured clean: no knob makes a click when turned, steady per-block CPU is flat (worst block
  ~1.5x the median; the big "worst block" numbers in single runs are the shared VM, gone in the min of 5 runs).
- The skin follows SDK 1.2's rules: every touch control at least 48 x 48 px (gen_ui's bigger segments; our chips
  get transparent tap padding; the SUMMONED chip moves to the free band on DRIVE and over the picture on CRYPT, where
  the header has no room), strips under 12 MB (GHOSTS 8 Double steps, ECHO 5 feedback steps, HAUNT 5 depth steps;
  transparent borders trimmed): skin 222 -> 173 MB decoded.

**0.5.1 polish (2026-12-13).** Vox heard pops when switching effects on, mostly the reverb. The likely cause: when
Echo, Crypt, Maw or the dark hall came back into use, `process()` cleared their delay lines, about 10 MB of memory
writes in one audio block, which can overrun the block on the MPC. Now nothing is cleared on the audio thread. An
effect that stops being heard drains (its input closes and its loops empty fast), then, once it has stayed below
-100 dB for 50 ms, wipes its lines a block at a time while idle, then sleeps (no CPU). Coming back it finds clean
lines and starts at once. Other fixes, measured as the loudest >7 kHz click within 60 ms of the change
(`tools/soundcheck/pops.py`, 220 Hz sine, 0.5.0 -> 0.5.1):
Crypt Freeze on/off -53 -> -111 dBFS; Maw Freeze -73 -> -111; Crypt re-summoned on the Maw engine -45 -> -112;
Haunt summon -63 -> -108; Engine switch -60 -> -90 (equal-power fade on a sine law; sqrt clicked at its end);
Mix leaving 100% -77 -> -86 (the dry filters wake warm). How it was done: the Crypt and Maw loop gains glide instead
of stepping, Abyss and the Maw's Tone, Grit and Fall/Rise fade in and out, Echo feedback and input are smoothed, and
Haunt depth glides per sample. Route changes still dip the drive for 8 ms (the measured change is the new tone, not a
click). Sound otherwise unchanged: levels within 0.1 dB of 0.5.0, decay times within 0.1 s, 60 s max-feedback runs
stable, Fuzz aliasing within 3 dB (its curves are now algebraic, cheaper than log/exp).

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
| EYE | The visualizer and its omens; Input, Mix, Output, Throw (a row under the scene); six on/off switches, one per effect (DRIVE, GHOSTS, ECHO on the left; CRYPT, HAUNT, PAN on the right) |
| DRIVE | Velvet, Rust, Fuzz (drive, tone, level each, and an ON/OFF switch beside each drive knob); Route, Drive Mix, Low Cut |
| GHOSTS | Doubler (amount, detune, time, width); Chorus (mix, rate, depth, width) |
| ECHO | Echo mix, sync, time, feedback; tone, wobble, duck, mode |
| CRYPT | Crypt and Maw on one page, Maw first. Q-Link columns: Dense, Regen, Maw Time, Maw Sync; Maw Tone, Node, Time Move, Abyss; Maw LFO, LFO Rate, Dark Tail, Decay; Crypt (mix). Engine (MAW / CRYPT) and Freeze are buttons over the picture. Size, Predelay, Damping, Crypt Mod and Crypt Width keep their values (presets set them) but are no longer on a page |
| HAUNT | Haunt mode, rate, depth, spread; Throw, Throw To; Eye on/off |
| PAN | Auto Pan shape, Pan Sync, Pan Rate, Pan Depth; Pan Phase |

Every page lays its controls out in columns of four, one Q-Link column each. Each effect page has a
**SUMMONED / UNSUMMONED** button at the top right (a lit or snuffed candle); unsummoned, the page picture goes dark.
The buttons are drawn as images (no live text) and take taps only, no Q-Link.

### Page pictures

Each effect page has a small picture that redraws as you turn its knobs:

| Page | Picture | Follows |
|---|---|---|
| DRIVE | A transfer curve and the waveform it makes, in the stage's colour (Velvet red, Rust orange, Fuzz blue, which throws sparks when pushed); beside it the route as a wiring diagram | the drive knob you touched last (12 steps each); Route |
| GHOSTS | The hooded figures with small blue eyes. As Double rises more of them appear, their heads tip back and a fanged mouth tears open under each chin, wider and wider, drooling at the top ("ONE MOUTH" ... "THEY ARE ALL SINGING"). Detune makes them worse: eyes that burn, bloody teeth, small bloody tongues ("THEY ARE HUNGRY"). Blue breath drifts over them with Chorus | Double (10 steps) x Detune (4 steps); Chorus |
| ECHO | A velvet hallway with a checker floor. Each repeat is a figure further down the hall, placed by the mode (single file, wall to wall, scattered, rising), with a count ("6 RETURNS"). The hall darkens as Echo goes down, the light on the floor turns from dying red to cold white with Echo Tone, the bulb swings with Wobble, a wall clock's pendulum lengthens with Echo Time (a brass plate shows the division when synced), and a figure at the front hushes you as Duck rises | Echo Mode x Feedback; Echo, Echo Tone, Wobble, Echo Time, Echo Sync, Duck |
| CRYPT | The Magic Maker (the EYE page's hooded figure, drawn small) stands at the edge of a mouth in the crypt floor. Dense adds rings of teeth down the throat (more repeats, thicker smear), Regen lights his eyes and a coal in the throat that spills over the lips past 75% (feedback past unity), Maw Time deepens the throat spiral, Maw Tone bruises or pales the lips, Node adds sparks (Grit), drips (Fall) or rising motes (Rise), Maw LFO a ragged or rippling ring, LFO Rate blurs his hands, Dark Tail spreads smoke from behind him with eyes in it, Decay lengthens his blue tears, Abyss opens eyes at the bottom of the throat, Freeze frosts the lips, less Crypt sinks it all into the dark; with Engine on CRYPT the mouth is stitched shut ("ASLEEP"); a brass plate shows the Maw Sync division | every CRYPT-page knob |
| PAN | A pendulum blade over a pit (compact). Pan Depth sets the arc between two candles, Pan Phase where the blade hangs, Auto Pan the shape scratched into the pit floor, Pan Rate the tally marks on the wall; a brass plate shows the division when synced | every PAN knob |
| HAUNT | Three lines say what it does ("IT TAKES THE GHOSTS, THE ECHOES AND THE CRYPT / AND WALKS THEM AROUND YOUR HEAD. / YOUR OWN VOICE STAYS WHERE YOU LEFT IT."), and the scene names the mode and its motion ("THEY CIRCLE YOUR HEAD.", "THEY DART FROM EAR TO EAR.", "THEY SWELL WHEN YOU SING.", "HERE. THEN THERE. NEVER BOTH."). A figure and its wisps: still, orbiting, swarming, breathing or flickering; candles mark the Spread, a "RATE" trace speeds up with Haunt Rate, blue fire bursts out while Throw is on, a picture shows where Throw sends the voice, and an eye opens or is sewn shut with Eye | Haunt x Haunt Depth; Spread, Haunt Rate, Throw, Throw To, Eye |

Most layers are picture strips bound straight to their knob; the combined ones use read-only parameters 60-64
(`src/kb_views.h` picks the frame). They follow the knobs with or without audio and only redraw when a knob crosses a step.

### Omens

Every 45 to 120 seconds, while audio runs and **Eye** is on, one short event plays on the EYE page (never the same
twice in a row, about 1.5 s each): a moth, red eyes opening in the dark, a pale second figure, a whisper ("DO NOT" ...
"LOOK BACK"), a hand rising from the fire, a blue bird crossing. They are frames of one read-only parameter (65).

### The EYE visualizer

**Effect marks (0.5.0).** Each effect leaves its own small mark on the EYE scene, and it grows with how much of that
effect you can hear right now (its level x how far it is turned up), so a dry voice leaves the scene as it was:
DRIVE makes cracks in the stairs glow, hotter and with sparks when pushed; GHOSTS brings two pale doubles out behind
the figure (their eyes catch the light at the top); ECHO sends rings out from its head, one more per step; CRYPT
lets cold mist climb the stairs as the tail grows; HAUNT circles its head with motes; PAN lights two candles on the
top step, the one on the side the voice swings to burning up. Each is an 8-frame strip (Pan 5 places x 4 strengths)
on read-only params 90-95, reported with the readouts at ~15 Hz.

A hooded figure stands on a stair that goes down into fire. Its eyes flare with the input level, blue tears run
longer as the reverb tail grows, five flame columns are the spectrum (160, 420, 1100, 2800, 7000 Hz), a blue wisp
drifts to where the sound sits in the stereo field, static spreads from the figure's sides with stereo width, and
40-rung ladders show input and output. The controls sit in one row under the scene.

How it works: the MPC gives plugins no drawing surface, so each moving part is a 32-frame picture strip tied to a
read-only parameter (48 to 59). The audio thread measures levels; a worker thread reports them to the MPC about
15 times a second, only while audio runs and only when a value moves a visible step. The ladders are picture strips
too: the first build used `Meter` widgets, which showed only their peak-hold marks on Vox's Live III. The flame strips
were seen moving on the device (2026-12-11).

Skin memory: the images total about 1.3 MB on disk and about 215 MB once decoded (4 bytes a pixel), most of it the page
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
| 12-14 | Fuzz, Fuzz Tone, Fuzz Lvl (were Wire; ids wire_*) | 28 | Wobble | 48-51 | Eye In L/R, Eye Out L/R (read-only) |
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
| | | | | 81-86 | Drive On, Ghosts On, Echo On, Crypt On, Haunt On, Pan On (Summoned; default on) |
| | | | | 87-89 | Velvet On, Rust On, Fuzz On (stage switches; default on) |
| | | | | 90-95 | Eye Drive, Eye Ghosts, Eye Echo, Eye Crypt, Eye Haunt, Eye Pan (read-only EYE augments) |

Engine's default changed from Crypt to Maw in 0.4.0 (no project made with a released version exists yet); programs
1-17 ask for the Crypt engine, the others use the Maw.

Programs: Velvet Ghost (default), Descent, Radio Seance, Choir Of One, Stage Throw, Broken Megaphone, Abyss Hymn, Clean Voice,
then (added in the UI round 3, voiced on the rebuilt engine):
- Metal: **Black Throat** (black-metal rasp: Rust and Fuzz in series, wide doubles, short dark room), **Death Growl**
  (thick Velvet and Rust in parallel, tight doubles, a little Abyss under it; Throw goes to the Crypt),
  **Hellfire Screams** (all three stages split, wide doubles; Throw for a quarter-note echo), **Doom Sermon** (warm
  drive, dotted-quarter tape echo, a big dark hall).
- Industrial: **Machine Prayer** (hot Fuzz, scattered 1/16 echoes, Flicker), **Rust Belt PA** (megaphone band-pass,
  slap echo, small room), **Static Liturgy** (Fuzz with a fast chorus, ping-pong echo, Swarm).
- Ambient: **Drowned Cathedral** (16 s hall, ping-pong echo, Breathe), **Below The Choir** (Dark Tail and Abyss at the
  top, Rise echo), **Endless Night** (20 s tail with long half-note echoes, slow Orbit; hit Freeze on a held note).

Offline with a synthetic voice every program stays within about 2 dB of the dry level, peaks below -2 dBFS and uses
5 to 7% of a Xeon core. They were voiced by measurement, not by ear: tweak and re-save on the MPC.
Then for the Maw (0.3.0, programs 18-20): Hungry Dark, Gutter Bloom, Falling Choir.
Then ten heavily distorted voices on the Maw (0.4.0, programs 21-30): **Furnace Mouth** (Velvet and Rust in series into
a gritty Maw), **Bone Saw** (split Rust and Fuzz, 1/16 slap, Flicker), **Throat Of Nails** (parallel Velvet and Rust,
wide doubles, a dense short Maw), **Siren Of Rust** (Fuzz near the top, ping-pong 1/8 tape), **Grave Choir Fuzz** (fuzz
choir of doubles into a falling Maw), **Meat Hook PA** (all three stages split through a megaphone band), **Sermon In
Static** (fast-chorused Fuzz, scattered echoes, Swarm, rising Maw), **Blackened Wail** (dotted-quarter echoes into a
long dark Maw with a deep crypt behind it), **Iron Lung** (Rust at 100 with a breathing Haunt and a synced Maw that
jumps), **Hellmouth** (everything pushed: Maw regen past unity with Grit, Abyss, a half-note auto pan). Offline they
land within about 1 dB of the dry level (six have their Output trimmed to get there), peaks below -2 dBFS, 8 to 12% of a
Xeon core.

MPC Sample (Knob FX): knobs Drive (Velvet), Echo, Crypt; with SHIFT, Double, Dark Tail, Output.

## CPU

0.5.1 (callgrind, instructions per second of audio on x86, 0.5.0 -> 0.5.1): nothing on 198 -> 128 M; three drives at
60 396 -> 286 M; Echo 222 -> 153 M; Crypt 581 -> 461 M; Maw 322 -> 251 M (700 -> 579 M with Dark Tail 100, which
adds the hall); default program 726 -> 650 M; everything at maximum 977 -> 814 M. Where it went: a drive stage that
is off skips its 4x oversampling, the Fuzz curves use square roots instead of log/exp, half of each reverb network
reads linearly, the reverb's smoothers only run while something moves, Auto Pan uses a polynomial sine, and unused
effects sleep after their tail instead of running silent. Very roughly 45% of a slow A55 core or 20% of a fast A76
core with everything on (estimated, not measured on the device).

Earlier figures (0.2.0 era): Offline, on one desktop core (Xeon 2.3 GHz): about 4.5% of real time with the default program and 7.2% with every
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
- CRYPT: switch Engine while singing (no click); Regen 100 with each Node stays loud but bounded; Freeze holds;
  turn Maw Time in Blend, Glide and Jump; the 4-way Node switch captions are readable.
- SUMMONED / UNSUMMONED and the EYE switches: one tap flips them (not two), the page and EYE buttons stay in step,
  no click when switching while singing, the page picture darkens when unsummoned. Tapping a button doesn't move a
  Q-Link assignment. The DRIVE ON/OFF buttons don't block taps on their knobs.
- 0.5.1: summon and unsummon each effect (Echo, Crypt on both engines, Haunt, Drive) while singing, Freeze on and
  off, Engine switches, Mix away from 100%: no pops. Leave Crypt off for a while and bring it back: it starts at once
  with no old tail. Push everything to maximum and record: no crackles or dropouts.
- 0.5.2: switch presets while singing with long tails (e.g. Drowned Cathedral -> Clean Voice -> Blackened Wail):
  no pop or dropout, the old tail fades. Sing loud into Choir Of One or Drowned Cathedral: no crackle on the peaks.
  Sweep Maw LFO through its centre: no click. Every button (segments, ON/OFF, SUMMONED, ENGINE, FREEZE, the EYE
  switches) is easy to hit; SUMMONED sits under the knobs on DRIVE and on the picture on CRYPT.
- 0.5.3: with Katabasis on a track and off/bypassed, on a silent track, and not in the project at all, play other
  tracks: no crackle. Sing into it after 10 s of silence: the first word is there at once, no click. The EYE still
  moves (in 16 steps) and an omen still shows now and then. Every page picture still follows its knobs.
- 0.5.4: power the MPC off and on first (empties the picture cache), then open the Katabasis screen 20+ times across
  tracks: no crackle, every picture sharp and in place (the half-size strips are stretched back by the MPC).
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

