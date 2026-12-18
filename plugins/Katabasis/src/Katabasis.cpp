// Katabasis - a vocal performance effect for the MPC, by Vox (VOXTECH).
//
// Signal flow (stereo in, stereo out):
//
//   input trim -> low cut -> DRIVE (Velvet / Rust / Fuzz, 4x oversampled + ADAA,
//   Series | Parallel | Split, Drive Mix) = "the voice"
//        |-> GHOSTS: Doubler (two detuned late copies L/R) + Chorus (3 taps)
//        |-> ECHO   (send/return, Straight | Ping-Pong | Scatter | Rise, dark tape loop, duck)
//        |-> CRYPT  (diffuser -> 16-line body FDN -> 16-line Dark Tail FDN, Abyss octave-down shadow, Freeze)
//                   or, with Engine = Maw, the MAW tail generator (kb_maw.h): Dense, Regen past
//                   unity, Time/Sync, in-tank Tone, Node (Clean/Grit/Fall/Rise), LFO, Time Move.
//                   Switching engines crossfades over ~40 ms.
//   HAUNT moves the four wet returns around the field; the dry voice stays centred.
//   THROW opens the echo and/or crypt send fully while it is on; the tail it
//   threw keeps ringing at that level after release.
//   voice + returns -> global Mix against the raw input -> AUTO PAN -> Output -> soft ceiling.
//   AUTO PAN swings everything (dry voice included) left/right with an LFO,
//   free in Hz or locked to the tempo (kb_pan.h).
//
// The EYE page is driven by read-only parameters (48..59; page views 60..64, omen 65) that a worker thread
// updates 10 times a second from levels the audio thread measures.
//
// 0.5.3: Katabasis sleeps when nothing passes through it. After 5 s of silence in and out (every tail,
// echo and Maw loop below -100 dB), process() just writes silence and costs next to nothing; the
// first block with sound wakes it with no delay and no click (nothing was cleared). A freshly loaded
// instance starts asleep, so a Katabasis on a silent or unused track costs almost no CPU. The worker
// thread reports far less to the host (MPC answers each report synchronously) and nothing while it sleeps.
//
// Parameter order is PERMANENT once released: append only (see CLAUDE.md).

#include "mpc_plugin.h"
#include "dsp/tempo.h"
#include "dsp/biquad.h"
#include "kb_drive.h"
#include "kb_space.h"
#include "kb_views.h"
#include "kb_pan.h"
#include "kb_maw.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <thread>
#if defined(__linux__)
#include <pthread.h>
#include <sched.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <cstdio>
#endif

namespace {

enum P
{
    kOutput = 0, kMix, kInput, kLowCut, kRoute, kDriveMix,
    kVelDrive, kVelTone, kVelLevel, kRustDrive, kRustTone, kRustLevel, kFuzzDrive, kFuzzTone, kFuzzLevel,
    kDouble, kDetune, kDblTime, kDblWidth,
    kChrMix, kChrRate, kChrDepth, kChrWidth,
    kEchoMix, kEchoSync, kEchoTime, kFeedback, kEchoTone, kWobble, kDuck, kEchoMode,
    kCryptMix, kSize, kDecay, kPredelay, kDamping, kDarkTail, kAbyss, kCryptMod, kCryptWidth, kFreeze,
    kHauntMode, kHauntRate, kHauntDepth, kHauntSpread,
    kThrow, kThrowDest, kEye,
    // Read-only visualizer values (written by the plugin).
    kEyeInL, kEyeInR, kEyeOutL, kEyeOutR, kEyePos, kEyeWidth, kEyeTail,
    kEyeBand1, kEyeBand2, kEyeBand3, kEyeBand4, kEyeBand5,
    // Read-only page pictures and EYE omens (kb_views.h).
    kViewDrive, kViewGhosts, kViewEcho, kViewCrypt, kViewHaunt, kEyeOmen,
    // 0.2.0: AUTO PAN (appended after the read-only block; order is permanent).
    kPanMode, kPanSync, kPanRate, kPanDepth, kPanPhase,
    // 0.3.0: MAW, the second CRYPT engine (appended; order is permanent).
    kEngine, kMawDense, kMawRegen, kMawTime, kMawSync, kMawTone, kMawNode, kMawLfo, kMawLfoRate, kMawMove,
    // 0.4.0: Summoned / Unsummoned (one per effect) and per-stage drive switches (appended; order is permanent).
    kDriveOn, kGhostsOn, kEchoOn, kCryptOn, kHauntOn, kPanOn, kVelOn, kRustOn, kFuzzOn,
    // 0.5.0: read-only EYE augments, one per effect: how much of it you hear right now (kb_views.h).
    kAugDrive, kAugGhosts, kAugEcho, kAugCrypt, kAugHaunt, kAugPan,
    kNumParams
};
constexpr int kFirstReadout = kEyeInL;
constexpr int kNumReadouts = kEyeBand5 - kFirstReadout + 1;
constexpr int kFirstView = kViewDrive;
constexpr int kNumViews = kEyeOmen - kFirstView + 1;   // 5 page views + the omen
constexpr int kNumAugs = kAugPan - kAugDrive + 1;

inline float dbToGain(float db) { return std::pow(10.0f, db * 0.05f); }

} // namespace

class Katabasis : public mpc::Plugin
{
public:
    Katabasis() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        addParam(floatParam("output", "Output", -24.0f, 6.0f, 0.0f, "dB", 1));
        addParam(floatParam("mix", "Mix", 0.0f, 100.0f, 100.0f, "%", 0));
        addParam(floatParam("input", "Input", -12.0f, 24.0f, 0.0f, "dB", 1));
        addParam(logParam("lowcut", "Low Cut", 20.0f, 600.0f, 80.0f, "Hz", 0));
        addParam(choiceParam("drv_route", "Route", {"Series", "Parallel", "Split"}, 0));
        addParam(floatParam("drv_mix", "Drive Mix", 0.0f, 100.0f, 50.0f, "%", 0));
        addParam(floatParam("vel_drive", "Velvet", 0.0f, 100.0f, 30.0f, "%", 0));
        addParam(floatParam("vel_tone", "Velvet Tone", 0.0f, 100.0f, 50.0f, "%", 0));
        addParam(floatParam("vel_level", "Velvet Lvl", -24.0f, 6.0f, 0.0f, "dB", 1));
        addParam(floatParam("rust_drive", "Rust", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(floatParam("rust_tone", "Rust Tone", 0.0f, 100.0f, 50.0f, "%", 0));
        addParam(floatParam("rust_level", "Rust Lvl", -24.0f, 6.0f, 0.0f, "dB", 1));
        addParam(floatParam("wire_drive", "Fuzz", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(floatParam("wire_tone", "Fuzz Tone", 0.0f, 100.0f, 50.0f, "%", 0));
        addParam(floatParam("wire_level", "Fuzz Lvl", -24.0f, 6.0f, 0.0f, "dB", 1));
        addParam(floatParam("dbl_amount", "Double", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(floatParam("dbl_detune", "Detune", 0.0f, 30.0f, 12.0f, "ct", 0));
        addParam(floatParam("dbl_time", "Dbl Time", 5.0f, 40.0f, 18.0f, "ms", 0));
        addParam(floatParam("dbl_width", "Dbl Width", 0.0f, 100.0f, 100.0f, "%", 0));
        addParam(floatParam("chr_mix", "Chorus", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(logParam("chr_rate", "Chr Rate", 0.05f, 5.0f, 0.4f, "Hz", 2));
        addParam(floatParam("chr_depth", "Chr Depth", 0.0f, 100.0f, 40.0f, "%", 0));
        addParam(floatParam("chr_width", "Chr Width", 0.0f, 100.0f, 100.0f, "%", 0));
        addParam(floatParam("echo_mix", "Echo", 0.0f, 100.0f, 0.0f, "%", 0));
        {
            std::vector<std::string> sync = {"Free"};
            for (const std::string& d : dsp::divisionNames()) sync.push_back(d);
            addParam(choiceParam("echo_sync", "Echo Sync", sync, 1 + 9));   // 1/8D
        }
        addParam(logParam("echo_time", "Echo Time", 20.0f, 2000.0f, 375.0f, "ms", 0));
        addParam(floatParam("echo_fb", "Feedback", 0.0f, 95.0f, 35.0f, "%", 0));
        addParam(floatParam("echo_tone", "Echo Tone", 0.0f, 100.0f, 50.0f, "%", 0));
        addParam(floatParam("echo_wobble", "Wobble", 0.0f, 100.0f, 10.0f, "%", 0));
        addParam(floatParam("echo_duck", "Duck", 0.0f, 100.0f, 30.0f, "%", 0));
        addParam(choiceParam("echo_mode", "Echo Mode", {"Straight", "Ping-Pong", "Scatter", "Rise"}, 1));
        addParam(floatParam("crypt_mix", "Crypt", 0.0f, 100.0f, 20.0f, "%", 0));
        addParam(floatParam("crypt_size", "Size", 0.0f, 100.0f, 60.0f, "%", 0));
        addParam(logParam("crypt_decay", "Decay", 0.3f, 20.0f, 3.5f, "s", 1));
        addParam(floatParam("crypt_predelay", "Predelay", 0.0f, 250.0f, 30.0f, "ms", 0));
        addParam(floatParam("crypt_damp", "Damping", 0.0f, 100.0f, 40.0f, "%", 0));
        addParam(floatParam("crypt_dark", "Dark Tail", 0.0f, 100.0f, 30.0f, "%", 0));
        addParam(floatParam("crypt_abyss", "Abyss", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(floatParam("crypt_mod", "Crypt Mod", 0.0f, 100.0f, 30.0f, "%", 0));
        addParam(floatParam("crypt_width", "Crypt Width", 0.0f, 100.0f, 100.0f, "%", 0));
        addParam(boolParam("crypt_freeze", "Freeze", false));
        addParam(choiceParam("haunt_mode", "Haunt", {"Off", "Orbit", "Swarm", "Breathe", "Flicker"}, 0));
        addParam(logParam("haunt_rate", "Haunt Rate", 0.02f, 8.0f, 0.2f, "Hz", 2));
        addParam(floatParam("haunt_depth", "Haunt Depth", 0.0f, 100.0f, 50.0f, "%", 0));
        addParam(floatParam("haunt_spread", "Spread", 0.0f, 100.0f, 70.0f, "%", 0));
        addParam(boolParam("throw", "Throw", false));
        addParam(choiceParam("throw_dest", "Throw To", {"Echo", "Crypt", "Both"}, 2));
        addParam(boolParam("eye", "Eye", true));
        static const char* const ro[kNumReadouts][2] = {
            {"eye_in_l", "Eye In L"}, {"eye_in_r", "Eye In R"}, {"eye_out_l", "Eye Out L"}, {"eye_out_r", "Eye Out R"},
            {"eye_pos", "Eye Pos"}, {"eye_width", "Eye Width"}, {"eye_tail", "Eye Tail"},
            {"eye_b1", "Eye Band 1"}, {"eye_b2", "Eye Band 2"}, {"eye_b3", "Eye Band 3"}, {"eye_b4", "Eye Band 4"}, {"eye_b5", "Eye Band 5"}};
        for (int i = 0; i < kNumReadouts; ++i)
        {
            Param p = floatParam(ro[i][0], ro[i][1], 0.0f, 1.0f, i == kEyePos - kFirstReadout ? 0.5f : 0.0f, "", 2);
            // Left automatable (the default): the EYE did not move on the Live III with these
            // flagged non-automatable (2026-12-12). The proven live readouts (Open MPC's
            // uiprobe meter) are automatable params, and MPC may drop audioMasterAutomate
            // for a parameter it was told can't be automated.
            addParam(p);
        }

        static const char* const vw[kNumViews][2] = {
            {"view_drive", "View Drive"}, {"view_ghosts", "View Ghosts"}, {"view_echo", "View Echo"},
            {"view_crypt", "View Crypt"}, {"view_haunt", "View Haunt"}, {"eye_omen", "Eye Omen"}};
        for (int i = 0; i < kNumViews; ++i)
        {
            Param p = floatParam(vw[i][0], vw[i][1], 0.0f, 1.0f, 0.0f, "", 2);
            // Automatable for the same reason as the EYE readouts: the worker moves them.
            addParam(p);
        }

        addParam(choiceParam("pan_mode", "Auto Pan", {"Off", "Sine", "Triangle", "Square", "Random"}, 0));
        {
            std::vector<std::string> sync = {"Free"};
            for (const std::string& d : dsp::divisionNames()) sync.push_back(d);
            addParam(choiceParam("pan_sync", "Pan Sync", sync, 0));
        }
        addParam(logParam("pan_rate", "Pan Rate", 0.05f, 10.0f, 0.5f, "Hz", 2));
        addParam(floatParam("pan_depth", "Pan Depth", 0.0f, 100.0f, 100.0f, "%", 0));
        addParam(floatParam("pan_phase", "Pan Phase", 0.0f, 360.0f, 0.0f, "deg", 0));

        // 0.4.0: Maw is the default engine (the merged CRYPT page puts it first); the
        // classic presets ask for the Crypt engine by name.
        addParam(choiceParam("crypt_engine", "Engine", {"Crypt", "Maw"}, 1));
        addParam(floatParam("maw_dense", "Dense", 0.0f, 100.0f, 60.0f, "%", 0));
        addParam(floatParam("maw_regen", "Regen", 0.0f, 100.0f, 40.0f, "%", 0));
        addParam(logParam("maw_time", "Maw Time", 5.0f, 2000.0f, 220.0f, "ms", 0));
        {
            std::vector<std::string> sync = {"Free"};
            for (const std::string& d : dsp::divisionNames()) sync.push_back(d);
            addParam(choiceParam("maw_sync", "Maw Sync", sync, 0));
        }
        addParam(floatParam("maw_tone", "Maw Tone", -100.0f, 100.0f, 0.0f, "%", 0));
        addParam(choiceParam("maw_node", "Node", {"Clean", "Grit", "Fall", "Rise"}, 0));
        addParam(floatParam("maw_lfo", "Maw LFO", -100.0f, 100.0f, 20.0f, "%", 0));
        addParam(logParam("maw_lfo_rate", "LFO Rate", 0.02f, 10.0f, 0.3f, "Hz", 2));
        addParam(choiceParam("maw_move", "Time Move", {"Blend", "Glide", "Jump"}, 0));

        // 0.4.0: each effect can be Summoned (on) or Unsummoned (bypassed, with a ~15 ms
        // crossfade), and each drive stage switched on/off without losing its knob setting.
        addParam(boolParam("drive_on", "Drive On", true));
        addParam(boolParam("ghosts_on", "Ghosts On", true));
        addParam(boolParam("echo_on", "Echo On", true));
        addParam(boolParam("crypt_on", "Crypt On", true));
        addParam(boolParam("haunt_on", "Haunt On", true));
        addParam(boolParam("pan_on", "Pan On", true));
        addParam(boolParam("vel_on", "Velvet On", true));
        addParam(boolParam("rust_on", "Rust On", true));
        addParam(boolParam("wire_on", "Fuzz On", true));

        static const char* const ag[kNumAugs][2] = {
            {"aug_drive", "Eye Drive"}, {"aug_ghosts", "Eye Ghosts"}, {"aug_echo", "Eye Echo"},
            {"aug_crypt", "Eye Crypt"}, {"aug_haunt", "Eye Haunt"}, {"aug_pan", "Eye Pan"}};
        for (int i = 0; i < kNumAugs; ++i)
            addParam(floatParam(ag[i][0], ag[i][1], 0.0f, 1.0f, 0.0f, "", 2));   // automatable, like the readouts

        addPrograms();
        for (int i = 0; i < kNumReadouts; ++i) { meter_[i].store(0.0f); told_[i] = -1; }
        for (int i = 0; i < kNumViews; ++i) toldView_[i] = -1;
        for (int i = 0; i < kNumAugs; ++i) { aug_[i].store(0.0f); toldAug_[i] = -1; }
        panPos_.store(0.0f);
        // The visualizer worker starts in prepare(), not here: a host that only
        // opens the plugin to read its name (a plugin scan) never gets a thread.
    }

    ~Katabasis() override
    {
        running_.store(false);
        if (worker_.joinable()) worker_.join();
    }

    void prepare(double sampleRate, int maxBlockSize) override
    {
        (void)maxBlockSize;
        if (!worker_.joinable()) worker_ = std::thread([this] { workerLoop(); });
        // 0.5.3: the host prepares again after every suspend/resume and block-size change (and the
        // SDK may do it lazily on the audio thread). The lines (~12 MB) only depend on the sample
        // rate, so an unchanged rate keeps them: a clear, but no reallocation.
        if (preparedSr_ == sampleRate) { hardReset(); return; }
        preparedSr_ = sampleRate;
        sr_ = (float)sampleRate;
        drive_.prepare(sampleRate);
        doubler_.prepare(sampleRate);
        chorus_.prepare(sampleRate);
        echo_.prepare(sampleRate);
        crypt_.prepare(sampleRate);
        hall_.prepare(sampleRate);
        maw_.prepare(sampleRate);
        haunt_.prepare(sampleRate);
        pan_.prepare(sampleRate);
        eye_.prepare(sampleRate);
        envAtk_ = 1.0f - std::exp(-1.0f / (0.003f * sr_));
        envRel_ = 1.0f - std::exp(-1.0f / (0.25f * sr_));
        limAtk_ = 1.0f - std::exp(-1.0f / (0.0005f * sr_));   // 0.5 ms attack
        limRel_ = 1.0f - std::exp(-1.0f / (0.12f * sr_));     // 120 ms release
        hardReset();
    }

    // 0.5.2: the SDK calls reset() on the AUDIO thread right after a program change or a
    // state load (mpc_plugin.h). A full reset there clears ~10 MB of delay lines in one block
    // (several times a normal block's CPU) and cuts every tail dead: a pop and possibly a
    // dropout each time a preset is picked. On the audio thread we now keep running: the new
    // settings glide in exactly like knob and switch moves (which are click-free), and unused
    // returns drain and wipe themselves a block at a time (kb::Life). The full clear still runs
    // on resume/prepare, which the host does on its UI thread while no audio is processed.
    void reset() override
    {
        if (audioThread_.load(std::memory_order_relaxed) == std::this_thread::get_id()) return;
        hardReset();
    }

    void hardReset()
    {
        drive_.reset(); doubler_.reset(); chorus_.reset(); echo_.reset(); crypt_.reset(); hall_.reset(); maw_.reset(); haunt_.reset(); pan_.reset(); eye_.reset();
        for (auto& b : lowCut_) b.reset();
        env_ = 0.0f; onsetArmed_ = true; lim_ = 1.0f;
        echoHold_ = cryptHold_ = 0.0f;
        sm_ = Targets(); readTargets(sm_); sm_.snapped = true;
        echoOn_ = cryptOn_ = false;
        engSm_ = getInt(kEngine) == 1 ? 1.0f : 0.0f;
        hallSm_ = 0.0f;
        lifeEcho_.slept(); lifeCrypt_.slept(); lifeMaw_.slept(); lifeHall_.slept();
        crypt_.setDrain(false); hall_.setDrain(false); maw_.setDrain(false); echo_.setDrain(false);
        augEnv_[0] = augEnv_[1] = augEnv_[2] = 0.0f;
        hauntOnSm_ = getBool(kHauntOn) ? 1.0f : 0.0f;
        // Every line is clean now: sleep until sound arrives.
        asleep_ = true; quietRun_ = 0;
    }

    void process(mpc::ProcessContext& ctx) override
    {
        const int n = ctx.numFrames;
        if (ctx.numOutputs < 2 || ctx.outputs == nullptr) return;
        audioThread_.store(std::this_thread::get_id(), std::memory_order_relaxed);

        // ----- sleep while silent (0.5.3) ------------------------------------------
        const float* in0 = ctx.inputs && ctx.numInputs > 0 ? ctx.inputs[0] : nullptr;
        const float* in1 = ctx.inputs && ctx.numInputs > 1 ? ctx.inputs[1] : nullptr;
        float inPeak = 0.0f;
        for (int i = 0; i < n; ++i)
        {
            const float a = in0 ? std::fabs(in0[i]) : 0.0f, b = in1 ? std::fabs(in1[i]) : 0.0f;
            inPeak = std::max(inPeak, std::max(a, b));
        }
        if (asleep_)
        {
            if (!(inPeak > kSilence))
            {
                // Silence in, and every tail already below -100 dB: silence out, nothing else.
                for (int c = 0; c < 2; ++c)
                    if (ctx.outputs[c]) std::memset(ctx.outputs[c], 0, sizeof(float) * (size_t)n);
                return;
            }
            asleep_ = false; quietRun_ = 0;   // sound: wake up (all state was kept, so no click)
        }
        processing_.fetch_add(1, std::memory_order_relaxed);

        // ----- per-block settings ------------------------------------------------
        Targets t; readTargets(t);
        const auto bq = mpc::dsp::BiquadCoeffs::highpass(sr_, get(kLowCut), 0.7071f);
        lowCut_[0].setCoeffs(bq); lowCut_[1].setCoeffs(bq);

        kb::DriveSettings ds;
        // Unsummoned drive = Drive Mix 0; a stage switched off fades its weight to 0 and
        // keeps its curve. The drive smooths both (~15 ms), so neither clicks.
        ds.route = getInt(kRoute); ds.mix = getBool(kDriveOn) ? get(kDriveMix) * 0.01f : 0.0f;
        const int dIdx[3] = {kVelDrive, kRustDrive, kFuzzDrive};
        const int onIdx[3] = {kVelOn, kRustOn, kFuzzOn};
        for (int s = 0; s < 3; ++s)
        {
            ds.drive[s] = get(dIdx[s]) * 0.01f;
            ds.on[s] = getBool(onIdx[s]);
            ds.tone[s] = get(dIdx[s] + 1) * 0.01f;
            ds.level[s] = dbToGain(get(dIdx[s] + 2));
        }
        drive_.setup(ds);
        doubler_.setup(get(kDetune), get(kDblTime));
        chorus_.setup(get(kChrRate), get(kChrDepth) * 0.01f, get(kChrWidth) * 0.01f);

        kb::EchoSettings es;
        const int sync = getInt(kEchoSync);
        es.timeSamples = sync == 0 ? get(kEchoTime) * 0.001f * sr_
                                   : mpc::dsp::beatsToSamples(mpc::dsp::divisionBeats(sync - 1), ctx.transport.bpm, sr_);
        es.feedback = get(kFeedback) * 0.01f; es.tone = get(kEchoTone) * 0.01f;
        es.wobble = get(kWobble) * 0.01f; es.mode = getInt(kEchoMode);
        echo_.setup(es);

        kb::CryptSettings cs;
        cs.size = get(kSize) * 0.01f; cs.decay = get(kDecay); cs.predelayMs = get(kPredelay);
        cs.damp = get(kDamping) * 0.01f; cs.dark = get(kDarkTail) * 0.01f; cs.abyss = get(kAbyss) * 0.01f;
        cs.mod = get(kCryptMod) * 0.01f; cs.width = get(kCryptWidth) * 0.01f; cs.freeze = getBool(kFreeze);
        crypt_.setup(cs);
        kb::MawSettings ms;
        {
            const int msync = getInt(kMawSync);
            ms.timeMs = msync == 0 ? get(kMawTime)
                                   : 1000.0f * mpc::dsp::beatsToSamples(mpc::dsp::divisionBeats(msync - 1), ctx.transport.bpm, sr_) / sr_;
            ms.dense = get(kMawDense) * 0.01f; ms.regen = get(kMawRegen) * 0.01f; ms.tone = get(kMawTone) * 0.01f;
            ms.node = getInt(kMawNode); ms.lfo = get(kMawLfo) * 0.01f; ms.lfoRate = get(kMawLfoRate); ms.move = getInt(kMawMove);
            ms.predelayMs = cs.predelayMs; ms.width = cs.width; ms.freeze = cs.freeze;
        }
        maw_.setup(ms);
        const float engT = getInt(kEngine) == 1 ? 1.0f : 0.0f;
        // Haunt's depth is read per block: ease the Summoned switch over ~20 ms of blocks.
        {
            const float target = getBool(kHauntOn) ? 1.0f : 0.0f;
            const float a = std::min(1.0f, (float)n / (0.02f * sr_));
            hauntOnSm_ += a * (target - hauntOnSm_);
            if (std::fabs(target - hauntOnSm_) < 1e-3f) hauntOnSm_ = target;
        }
        haunt_.setup(getInt(kHauntMode), get(kHauntRate), get(kHauntDepth) * 0.01f * hauntOnSm_, get(kHauntSpread) * 0.01f);

        {   // AUTO PAN
            const int psync = getInt(kPanSync);
            const float phOff = get(kPanPhase) / 360.0f;
            float hz = get(kPanRate);
            if (psync > 0)
            {
                const float beats = mpc::dsp::divisionBeats(psync - 1);
                hz = (float)(ctx.transport.bpm / 60.0) / std::max(beats, 1e-3f);
            }
            // Unsummoned = depth 0 (AutoPan smooths its depth over ~15 ms).
            pan_.setup(getInt(kPanMode), hz, getBool(kPanOn) ? get(kPanDepth) * 0.01f : 0.0f, phOff);
            if (psync > 0 && ctx.transport.playing && ctx.transport.ppqValid)
            {
                const double cyc = ctx.transport.ppqPos / (double)mpc::dsp::divisionBeats(psync - 1);
                pan_.lockTo(cyc - std::floor(cyc));
            }
        }

        const bool throwing = getBool(kThrow);
        const int dest = getInt(kThrowDest);
        const bool echoSummoned = getBool(kEchoOn), cryptSummoned = getBool(kCryptOn);
        const bool throwE = throwing && dest != 1 && echoSummoned, throwC = throwing && dest != 0 && cryptSummoned;
        const float echoRel = std::exp(std::log(0.001f) / (4.0f * sr_));
        const float ringSec = engT > 0.5f ? maw_.ringSeconds() : 1.5f * cs.decay;
        const float cryptRel = std::exp(std::log(0.001f) / (std::max(1.0f, ringSec) * sr_));
        const float duck = get(kDuck) * 0.01f;
        const bool eyeOn = getBool(kEye);
        const float k = 0.0015f;   // ~15 ms smoothing at 44.1 kHz

        // Wake the echo/crypt from a clean state when they come back into use. Unsummoned,
        // a return fades out (sm_.echoOn / sm_.cryptOn) and then stops; summoned again it starts clean.
        const bool echoNeeded = (echoSummoned || sm_.echoOn > 1e-4f) &&
            (t.echoMix > 1e-4f || throwE || echoHold_ > 1e-4f || sm_.echoMix > 1e-4f);
        const bool cryptNeeded = (cryptSummoned || sm_.cryptOn > 1e-4f) &&
            (t.cryptMix > 1e-4f || throwC || cryptHold_ > 1e-4f || sm_.cryptMix > 1e-4f || cs.freeze);
        if (!echoNeeded) echoHold_ = 0.0f;
        if (!cryptNeeded) cryptHold_ = 0.0f;
        if (cryptNeeded && !cryptOn_) engSm_ = engT;   // the return was silent: start on the chosen engine
        echoOn_ = echoNeeded; cryptOn_ = cryptNeeded;
        // 0.5.1: nothing is reset (cleared) here any more. Clearing the Echo, Crypt, Maw
        // and Hall lines when they came back cost ~10 MB of memory writes in one audio
        // block, which the MPC heard as a pop. Each now drains, flushes a block at a time
        // and sleeps when unused (Life in kb_dsp.h), and comes back with clean lines.
        const bool wantCrypt = cryptOn_ && (engT < 0.5f || engSm_ < 0.999f);
        const bool wantMaw = cryptOn_ && (engT > 0.5f || engSm_ > 0.001f);
        // The Maw's answers fall into a dark crypt behind it: a second Crypt fed by the
        // Maw's output, sent by Dark Tail (Size, Decay, Damping, Abyss shape it as usual).
        const float hallT = cs.dark * 0.6f;
        const bool wantHall = wantMaw && (hallT > 1e-4f || hallSm_ > 1e-4f);
        hall_.setup(cs);
        lifeEcho_.plan(echo_, echoOn_, n, sr_, 4);
        lifeCrypt_.plan(crypt_, wantCrypt, n, sr_);
        lifeMaw_.plan(maw_, wantMaw, n, sr_, 2);
        lifeHall_.plan(hall_, wantHall, n, sr_);
        const bool runEcho = lifeEcho_.processing(), runCrypt = lifeCrypt_.processing();
        const bool runMaw = lifeMaw_.processing(), runHall = lifeHall_.processing();
        const bool dryNeeded = !(t.mix >= 0.99999f && sm_.mix >= 0.99999f);
        const float engK = 1.0f / (0.04f * sr_);
        float outPeak = 0.0f;

        for (int i = 0; i < n; ++i)
        {
            const float inL = ctx.inputs && ctx.numInputs > 0 && ctx.inputs[0] ? ctx.inputs[0][i] : 0.0f;
            const float inR = ctx.inputs && ctx.numInputs > 1 && ctx.inputs[1] ? ctx.inputs[1][i] : inL;

            sm_.in += k * (t.in - sm_.in); sm_.out += k * (t.out - sm_.out); sm_.mix += k * (t.mix - sm_.mix);
            sm_.dbl += k * (t.dbl - sm_.dbl); sm_.dblW += k * (t.dblW - sm_.dblW); sm_.chr += k * (t.chr - sm_.chr);
            sm_.echoMix += k * (t.echoMix - sm_.echoMix); sm_.cryptMix += k * (t.cryptMix - sm_.cryptMix);
            sm_.echoOn += k * (t.echoOn - sm_.echoOn); sm_.cryptOn += k * (t.cryptOn - sm_.cryptOn);

            // Voice: trim, low cut, drive.
            float vl = lowCut_[0].process(inL * sm_.in), vr = lowCut_[1].process(inR * sm_.in);
            drive_.process(vl, vr);
            const float vm = 0.5f * (vl + vr);
            const float a = std::fabs(vm);
            env_ += (a > env_ ? envAtk_ : envRel_) * (a - env_);
            if (onsetArmed_ && env_ > 0.06f) { echo_.onset(); onsetArmed_ = false; }
            else if (env_ < 0.015f) onsetArmed_ = true;
            haunt_.tick(env_);

            float outL = vl, outR = vr;

            {   // Ghosts: doubler + chorus (they always run; see below)
                float dl = 0.0f, dr = 0.0f, cl = 0.0f, cr = 0.0f;
                // Both always run while the ghosts are in use, so their delay lines
                // are full when one fades in (no click from a stale or empty buffer).
                doubler_.process(vm, dl, dr);
                chorus_.process(vm, cl, cr);
                if (sm_.dbl > 1e-4f)
                {
                    const float m = 0.5f * (dl + dr), s = 0.5f * (dl - dr) * sm_.dblW;
                    dl = m + s; dr = m - s;
                    haunt_.move(0, dl, dr);
                }
                if (sm_.chr > 1e-4f) haunt_.move(1, cl, cr);
                const float gl = dl * sm_.dbl * 0.8f + cl * sm_.chr, gr = dr * sm_.dbl * 0.8f + cr * sm_.chr;
                outL += gl; outR += gr;
                follow(augEnv_[0], 0.5f * (std::fabs(gl) + std::fabs(gr)));
            }

            float el = 0.0f, er = 0.0f;
            if (runEcho)
            {
                // Throw opens the return over ~10 ms (no step), then holds it while the thrown tail rings.
                echoHold_ = throwE ? echoHold_ + 0.0025f * (0.85f - echoHold_) : echoHold_ * echoRel;
                const float ret = std::max(sm_.echoMix, echoHold_) * sm_.echoOn;
                const float send = !echoSummoned ? 0.0f : throwE ? 1.0f : (ret > 1e-4f ? sm_.echoMix * sm_.echoOn / ret : 0.0f);
                sendE_ += 0.003f * (send - sendE_);
                echo_.process(vl * sendE_, vr * sendE_, el, er);
                const float duckGain = 1.0f - duck * 0.85f * mpc::clamp(env_ * 5.0f, 0.0f, 1.0f);
                el *= ret * duckGain; er *= ret * duckGain;
                haunt_.move(2, el, er);
                outL += el; outR += er;
                follow(augEnv_[1], 0.5f * (std::fabs(el) + std::fabs(er)));
            }
            if (cryptOn_ || runCrypt || runMaw || runHall)
            {
                cryptHold_ = throwC ? cryptHold_ + 0.0025f * (0.8f - cryptHold_) : cryptHold_ * cryptRel;
                const float ret = std::max(sm_.cryptMix, cryptHold_) * sm_.cryptOn;
                const float send = !cryptSummoned ? 0.0f : throwC ? 1.0f : (ret > 1e-4f ? sm_.cryptMix * sm_.cryptOn / ret : 0.0f);
                sendC_ += 0.003f * (send - sendC_);
                if (engSm_ < engT) engSm_ = std::min(engT, engSm_ + engK);
                else if (engSm_ > engT) engSm_ = std::max(engT, engSm_ - engK);
                const float cinL = (vl + el * 0.3f) * sendC_, cinR = (vr + er * 0.3f) * sendC_;
                float rl = 0.0f, rr = 0.0f;
                // Engine crossfade (~40 ms): each engine's input fades with it, so a
                // returning engine starts from silence, not from a step.
                const bool xfading = engSm_ > 0.0f && engSm_ < 1.0f;
                // Equal power (the engines are uncorrelated) on a sine/cosine law: unlike
                // sqrt() it has a finite slope at 0, so the last step of the fade is silent.
                const float gC = xfading ? kb::sinPoly(1.5707963f * (1.0f - engSm_)) : (engSm_ <= 0.0f ? 1.0f : 0.0f);
                const float gM = xfading ? kb::sinPoly(1.5707963f * engSm_) : (engSm_ >= 1.0f ? 1.0f : 0.0f);
                if (runCrypt)
                {
                    const float in = 1.0f - engSm_;
                    float a, b; crypt_.process(cinL * in, cinR * in, a, b);
                    rl += a * gC; rr += b * gC;
                }
                if (runMaw || runHall)
                {
                    float a = 0.0f, b = 0.0f;
                    if (runMaw) maw_.process(cinL * engSm_, cinR * engSm_, a, b);
                    if (runHall)
                    {
                        hallSm_ += k * ((wantHall ? hallT : 0.0f) - hallSm_);
                        float ha, hb; hall_.process(a * hallSm_, b * hallSm_, ha, hb);
                        a += 0.7f * ha; b += 0.7f * hb;
                    }
                    rl += a * gM; rr += b * gM;
                }
                rl *= ret; rr *= ret;
                haunt_.move(3, rl, rr);
                outL += rl; outR += rr;
                follow(augEnv_[2], 0.5f * (std::fabs(rl) + std::fabs(rr)));
            }

            // Global Mix against the raw input, run through the drive's own (linear)
            // oversampling filters so dry and wet line up and never comb.
            float dryL = inL, dryR = inR;
            drive_.alignDry(dryL, dryR, dryNeeded);
            outL = (dryL + (outL - dryL) * sm_.mix) * sm_.out;
            outR = (dryR + (outR - dryR) * sm_.mix) * sm_.out;
            pan_.process(outL, outR);
            // 0.5.2: a stereo-linked peak limiter rides the gain down smoothly before the
            // ceiling, so loud peaks are no longer squared off sample by sample (the
            // static knee aliased into a crackle on hot vocals and big returns).
            {
                const float pk = std::max(std::fabs(outL), std::fabs(outR));
                const float want = pk > kLimThresh ? kLimThresh / pk : 1.0f;
                lim_ += (want < lim_ ? limAtk_ : limRel_) * (want - lim_);
                outL *= lim_; outR *= lim_;
            }
            outL = ceiling(outL); outR = ceiling(outR);
            if (eyeOn) eye_.process(inL, inR, outL, outR);
            ctx.outputs[0][i] = outL;
            ctx.outputs[1][i] = outR;
            outPeak = std::max(outPeak, std::max(std::fabs(outL), std::fabs(outR)));
        }

        // Fall asleep after kSleepSeconds of silence in and out. That is longer than the
        // longest loop (the echo's 4.2 s line), so a slow echo between repeats never counts as
        // silent. Throw and Freeze keep it awake (a frozen tail may be quiet but is wanted).
        if (inPeak <= kSilence && outPeak <= kSilence && !throwing && !cs.freeze)
        {
            quietRun_ += n;
            if (quietRun_ >= (int)(kSleepSeconds * sr_)) asleep_ = true;   // the worker rests the EYE
        }
        else quietRun_ = 0;

        // Publish the visualizer levels for the worker (plain relaxed atomics).
        if (eyeOn)
        {
            // EYE augments: what each effect adds right now. Drive, Haunt and Pan follow the
            // voice scaled by how much of the effect is dialled in; the returns follow their own output.
            const float lv = env_;
            float drv = 0.0f;
            if (getBool(kDriveOn))
            {
                const int dI[3] = {kVelDrive, kRustDrive, kFuzzDrive}, oI[3] = {kVelOn, kRustOn, kFuzzOn};
                for (int s = 0; s < 3; ++s)
                    if (getBool(oI[s])) drv = std::max(drv, get(dI[s]) * 0.01f);
                drv *= get(kDriveMix) * 0.01f;
            }
            const float hnt = getInt(kHauntMode) == 0 ? 0.0f : get(kHauntDepth) * 0.01f * hauntOnSm_;
            const float pn = (getInt(kPanMode) == 0 || !getBool(kPanOn)) ? 0.0f : get(kPanDepth) * 0.01f;
            aug_[0].store(lv * drv, std::memory_order_relaxed);
            aug_[1].store(augEnv_[0], std::memory_order_relaxed);
            aug_[2].store(echoOn_ ? augEnv_[1] : 0.0f, std::memory_order_relaxed);
            aug_[3].store(cryptOn_ ? augEnv_[2] : 0.0f, std::memory_order_relaxed);
            aug_[4].store(lv * hnt, std::memory_order_relaxed);
            aug_[5].store(lv * pn, std::memory_order_relaxed);
            panPos_.store(pan_.position(), std::memory_order_relaxed);
            for (int c = 0; c < 4; ++c) meter_[c].store(eye_.level(c), std::memory_order_relaxed);
            meter_[kEyePos - kFirstReadout].store(0.5f + 0.5f * mpc::clamp(0.6f * eye_.position() + 0.6f * haunt_.position(), -1.0f, 1.0f), std::memory_order_relaxed);
            meter_[kEyeWidth - kFirstReadout].store(mpc::clamp(eye_.width() * 2.5f, 0.0f, 1.0f), std::memory_order_relaxed);
            meter_[kEyeTail - kFirstReadout].store(cryptOn_ ? (engSm_ > 0.5f ? maw_.tailLevel() : crypt_.tailLevel()) : 0.0f, std::memory_order_relaxed);
            for (int b = 0; b < 5; ++b) meter_[kEyeBand1 - kFirstReadout + b].store(eye_.level(4 + b), std::memory_order_relaxed);
        }
    }

private:
    struct Targets
    {
        float in = 1, out = 1, mix = 1, dbl = 0, dblW = 1, chr = 0, echoMix = 0, cryptMix = 0, echoOn = 1, cryptOn = 1;
        bool snapped = false;
    };
    void readTargets(Targets& t) const
    {
        t.in = dbToGain(get(kInput)); t.out = dbToGain(get(kOutput)); t.mix = get(kMix) * 0.01f;
        const float ghosts = getBool(kGhostsOn) ? 1.0f : 0.0f;
        t.dbl = get(kDouble) * 0.01f * ghosts; t.dblW = get(kDblWidth) * 0.01f; t.chr = get(kChrMix) * 0.01f * ghosts;
        t.echoMix = get(kEchoMix) * 0.01f; t.cryptMix = get(kCryptMix) * 0.01f;
        t.echoOn = getBool(kEchoOn) ? 1.0f : 0.0f; t.cryptOn = getBool(kCryptOn) ? 1.0f : 0.0f;
    }

    // Transparent below -2 dBFS, then a soft knee to a hard 0 dBFS ceiling: protects a PA.
    static float ceiling(float x)
    {
        const float a = std::fabs(x);
        if (a <= 0.8f) return x;
        const float y = 0.8f + 0.2f * mpc::dsp::fastTanh((a - 0.8f) * 5.0f);
        return x < 0.0f ? -y : y;
    }

    // A user parameter moved (any thread): the worker refreshes the page pictures on its next tick.
    void parameterChanged(int index, float plainValue) override
    {
        (void)plainValue;
        if (!isReadout(index)) userEdits_.fetch_add(1, std::memory_order_relaxed);
    }
    static bool isReadout(int i) { return (i >= kFirstReadout && i <= kEyeOmen) || (i >= kAugDrive && i <= kAugPan); }

    // 0.5.3: the worker is a plain, normal-priority thread, whatever thread created it. The SDK can
    // run prepare() lazily on the audio thread, and a thread made there would inherit MPC's real-time
    // priority and its pin to the audio cores. (Not low priority either: its host calls can hold MPC
    // locks, so it must not be the thread that gets preempted. Open MPC's wrapper does the same.)
    static void makeNormalThread()
    {
#if defined(__linux__)
        sched_param sp{}; sp.sched_priority = 0;
        pthread_setschedparam(pthread_self(), SCHED_OTHER, &sp);
        setpriority(PRIO_PROCESS, (id_t)syscall(SYS_gettid), 0);
        const long ncpu = sysconf(_SC_NPROCESSORS_CONF);
        if (ncpu > 0 && ncpu <= CPU_SETSIZE)
        {
            cpu_set_t all; CPU_ZERO(&all);
            for (long i = 0; i < ncpu; ++i) CPU_SET((int)i, &all);
            sched_setaffinity(0, sizeof all, &all);
        }
#endif
    }

    // Worker: reports the visualizer values to the host 10 times a second, only while audio
    // runs through an awake Katabasis and only when a value moved by a visible step.
    //
    // 0.5.3: MPC handles every report (audioMasterAutomate) synchronously and can make it wait on
    // its UI thread; Open MPC measured a plugin whose meters reported all the time stalling MPC's
    // audio workers on a Live III. 0.5.2 sent up to ~300 a second with sound playing (24 values at
    // 15 Hz). Now: 10 Hz, half the steps, and at most kReportsPerTick readouts a tick (the biggest
    // moves first; the rest follow on the next ticks), so at most ~40 a second, and none at all while
    // Katabasis sleeps, the host is not processing it, or the Eye is off.
    static constexpr int kTickMs = 100;
    static constexpr int kReportsPerTick = 4;
    void workerLoop()
    {
        makeNormalThread();
        uint32_t lastSeen = 0, lastEdits = ~0u;
        bool wasActive = true;
        while (running_.load())
        {
            std::this_thread::sleep_for(std::chrono::milliseconds(kTickMs));
            const uint32_t seen = processing_.load(std::memory_order_relaxed);
            const bool active = seen != lastSeen;
            lastSeen = seen;
            const uint32_t edits = userEdits_.load(std::memory_order_relaxed);
            const bool edited = edits != lastEdits;
            lastEdits = edits;
            bool pending = false;
            // Idle, nothing moved and nothing left to send: the readouts already rest.
            if (!active && !wasActive && !edited && !restPending_) continue;
            wasActive = active;
            const bool on = active && getBool(kEye);
            int budget = kReportsPerTick;
            pending |= updateReadouts(on, budget);
            pending |= updateAugments(on, budget);
            updateViews(on);
            restPending_ = pending;
        }
    }

    // Readouts in kb::kEyeFrames visible steps (the skin's strips have that many frames).
    // Returns true if some change had to wait for the next tick.
    bool updateReadouts(bool on, int& budget)
    {
        constexpr float kSteps = (float)(kb::kEyeFrames - 1);
        int want[kNumReadouts], order[kNumReadouts], n = 0;
        for (int i = 0; i < kNumReadouts; ++i)
        {
            const int p = kFirstReadout + i;
            const float v = on ? display(p, meter_[i].load(std::memory_order_relaxed)) : (p == kEyePos ? 0.5f : 0.0f);
            want[i] = (int)std::lround(mpc::clamp(v, 0.0f, 1.0f) * kSteps);
            if (want[i] != told_[i]) order[n++] = i;
        }
        // Biggest moves first.
        std::sort(order, order + n, [&](int a, int b) { return std::abs(want[a] - told_[a]) > std::abs(want[b] - told_[b]); });
        int sent = 0;
        for (; sent < n && budget > 0; ++sent, --budget)
        {
            const int i = order[sent], p = kFirstReadout + i;
            told_[i] = want[i];
            setNormalised(p, (float)want[i] / kSteps);
            notifyHostParameterChanged(p);
        }
        return sent < n;
    }

    // EYE augments: 8 steps each (Pan: 5 places x 4 strengths), sent only on change, within the budget.
    bool updateAugments(bool on, int& budget)
    {
        bool waiting = false;
        for (int i = 0; i < kNumAugs; ++i)
        {
            const float raw = on ? aug_[i].load(std::memory_order_relaxed) : 0.0f;
            const float db = 20.0f * std::log10(raw + 1e-6f);
            const float lv = mpc::clamp((db + 54.0f) / 48.0f, 0.0f, 1.0f);   // -54 .. -6 dB
            int frame, frames;
            if (i == kNumAugs - 1)
            {
                const int strength = lv < 0.05f ? 0 : 1 + std::min(2, (int)(lv * 3.0f));
                const float pos = on ? panPos_.load(std::memory_order_relaxed) : 0.0f;
                const int place = std::min(4, std::max(0, (int)std::lround((pos + 1.0f) * 2.0f)));
                frame = place * 4 + strength; frames = kb::kAugPanFrames;
            }
            else
            {
                frame = std::min(kb::kAugFrames - 1, (int)(lv * kb::kAugFrames));
                frames = kb::kAugFrames;
            }
            if (frame == toldAug_[i]) continue;
            if (budget <= 0) { waiting = true; continue; }
            --budget;
            toldAug_[i] = frame;
            setNormalised(kAugDrive + i, std::min(1.0f, (frame + 0.001f) / (float)(frames - 1)));
            notifyHostParameterChanged(kAugDrive + i);
        }
        return waiting;
    }
    // Page pictures follow the knobs whether or not audio runs; omens need audio and the Eye.
    void updateViews(bool omensOn)
    {
        kb::ViewInputs in;
        in.drive[0] = getBool(kVelOn) ? get(kVelDrive) * 0.01f : 0.0f;
        in.drive[1] = getBool(kRustOn) ? get(kRustDrive) * 0.01f : 0.0f;
        in.drive[2] = getBool(kFuzzOn) ? get(kFuzzDrive) * 0.01f : 0.0f;
        in.dbl = get(kDouble) * 0.01f; in.detune = get(kDetune) / 30.0f;
        in.echoMode = getInt(kEchoMode); in.feedback = get(kFeedback) / 95.0f;
        in.predelay = get(kPredelay) / 250.0f; in.decay = getNormalised(kDecay);
        in.hauntMode = getInt(kHauntMode); in.hauntDepth = get(kHauntDepth) * 0.01f;
        float v[kNumViews];
        views_.update(in, v);
        v[kNumViews - 1] = kb::Views::omenValue(views_.omen(omensOn));
        for (int i = 0; i < kNumViews; ++i)
        {
            const int key = (int)std::lround(v[i] * 1000.0f);
            if (key == toldView_[i]) continue;
            toldView_[i] = key;
            setNormalised(kFirstView + i, v[i]);
            notifyHostParameterChanged(kFirstView + i);
        }
    }

    void follow(float& e, float a) const { e += (a > e ? envAtk_ : envRel_) * (a - e); }

    static float display(int p, float raw)
    {
        if (p == kEyePos || p == kEyeWidth) return raw;
        if (p == kEyeTail) return mpc::clamp((20.0f * std::log10(raw + 1e-6f) + 66.0f) / 54.0f, 0.0f, 1.0f);
        const float floorDb = p >= kEyeBand1 ? -60.0f : -60.0f;
        return mpc::clamp((20.0f * std::log10(raw + 1e-6f) - floorDb) / -floorDb, 0.0f, 1.0f);
    }

    void addPrograms()
    {
        auto base = [this] {
            std::vector<float> v((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) v[(size_t)i] = param(i).def;
            return v;
        };
        struct Set { int p; float v; };
        auto make = [&](const char* name, std::initializer_list<Set> sets) {
            std::vector<float> v = base();
            for (const Set& s : sets) v[(size_t)s.p] = s.v;
            addProgram(name, v);
        };
        make("Velvet Ghost", {});   // 0.4.0 defaults: the Maw engine
        // Programs 1-17 were voiced on the Crypt engine (the default before 0.4.0) and ask for it.
        make("Descent", {{kEngine, 0}, {kVelDrive, 40}, {kDouble, 35}, {kChrMix, 20}, {kEchoMix, 25}, {kCryptMix, 35},
                         {kDecay, 7.0f}, {kDarkTail, 70}, {kAbyss, 35}, {kHauntMode, 1}, {kHauntRate, 0.08f}});
        make("Radio Seance", {{kEngine, 0}, {kRoute, 0}, {kLowCut, 300}, {kVelDrive, 20}, {kFuzzDrive, 45}, {kFuzzTone, 35}, {kDriveMix, 80},
                              {kEchoMix, 30}, {kEchoMode, 2}, {kEchoTone, 30}, {kCryptMix, 15}, {kHauntMode, 2}, {kHauntRate, 1.5f}});
        make("Choir Of One", {{kEngine, 0}, {kVelDrive, 15}, {kDouble, 70}, {kDetune, 16}, {kChrMix, 45}, {kChrDepth, 55},
                              {kCryptMix, 35}, {kSize, 80}, {kDecay, 5.0f}, {kHauntMode, 3}, {kHauntDepth, 70}});
        make("Stage Throw", {{kEngine, 0}, {kVelDrive, 25}, {kDouble, 20}, {kEchoMix, 0}, {kEchoSync, 1 + 7}, {kFeedback, 45},
                             {kCryptMix, 12}, {kThrowDest, 2}, {kHauntMode, 1}, {kHauntRate, 0.25f}});
        make("Broken Megaphone", {{kEngine, 0}, {kRoute, 2}, {kVelDrive, 50}, {kRustDrive, 55}, {kFuzzDrive, 55}, {kDriveMix, 100},
                                  {kLowCut, 250}, {kRustLevel, 2}, {kFuzzLevel, -1}, {kEchoMix, 20}, {kEchoMode, 0}, {kCryptMix, 10}});
        make("Abyss Hymn", {{kEngine, 0}, {kVelDrive, 10}, {kDouble, 40}, {kCryptMix, 55}, {kSize, 100}, {kDecay, 14.0f},
                            {kDarkTail, 100}, {kAbyss, 70}, {kDamping, 60}, {kHauntMode, 1}, {kHauntRate, 0.04f}});
        make("Clean Voice", {{kEngine, 0}, {kVelDrive, 0}, {kDriveMix, 0}, {kCryptMix, 0}});
        // Metal (sync values: 0 = Free, then 1 + the division index: 1/16 = 5, 1/8 = 8, 1/8D = 10, 1/4 = 11, 1/4D = 13, 1/2 = 14).
        make("Black Throat", {{kEngine, 0}, {kOutput, -3.0f}, {kLowCut, 180}, {kRoute, 0}, {kVelDrive, 35}, {kRustDrive, 70}, {kRustTone, 60}, {kFuzzDrive, 40}, {kFuzzTone, 50},
                              {kDriveMix, 100}, {kDouble, 50}, {kDetune, 18}, {kDblTime, 22}, {kEchoMix, 15}, {kEchoSync, 8},
                              {kFeedback, 30}, {kEchoTone, 40}, {kCryptMix, 25}, {kSize, 80}, {kDecay, 4.5f}, {kDarkTail, 55}});
        make("Death Growl", {{kEngine, 0}, {kLowCut, 70}, {kRoute, 1}, {kVelDrive, 70}, {kVelTone, 35}, {kRustDrive, 45}, {kRustTone, 30},
                             {kDriveMix, 90}, {kDouble, 40}, {kDetune, 8}, {kDblTime, 26}, {kEchoMix, 0}, {kCryptMix, 18},
                             {kSize, 55}, {kDecay, 2.2f}, {kAbyss, 35}, {kDarkTail, 40}, {kThrowDest, 1}});
        make("Hellfire Screams", {{kEngine, 0}, {kLowCut, 150}, {kRoute, 2}, {kVelDrive, 40}, {kRustDrive, 50}, {kFuzzDrive, 55}, {kFuzzTone, 55},
                                  {kDriveMix, 100}, {kDouble, 80}, {kDetune, 14}, {kDblWidth, 100}, {kChrMix, 15},
                                  {kEchoMix, 0}, {kEchoSync, 11}, {kFeedback, 50}, {kThrowDest, 0}, {kCryptMix, 18}, {kSize, 70}});
        make("Doom Sermon", {{kEngine, 0}, {kLowCut, 90}, {kVelDrive, 45}, {kVelTone, 40}, {kDriveMix, 80}, {kDouble, 30}, {kDetune, 10},
                             {kEchoMix, 25}, {kEchoSync, 13}, {kFeedback, 42}, {kEchoTone, 35}, {kWobble, 25},
                             {kCryptMix, 40}, {kSize, 90}, {kDecay, 8.0f}, {kDarkTail, 70}, {kDamping, 55}});
        // Industrial
        make("Machine Prayer", {{kOutput, -1.5f}, {kEngine, 0}, {kLowCut, 300}, {kRoute, 0}, {kRustDrive, 40}, {kFuzzDrive, 70}, {kFuzzTone, 60}, {kDriveMix, 100},
                                {kEchoMix, 30}, {kEchoMode, 2}, {kEchoSync, 5}, {kFeedback, 50}, {kEchoTone, 60},
                                {kCryptMix, 10}, {kSize, 20}, {kDecay, 1.0f}, {kHauntMode, 4}, {kHauntRate, 4.0f}, {kHauntDepth, 60}});
        make("Rust Belt PA", {{kEngine, 0}, {kLowCut, 420}, {kRoute, 2}, {kVelDrive, 30}, {kRustDrive, 75}, {kRustTone, 70}, {kFuzzDrive, 40},
                              {kDriveMix, 100}, {kEchoMix, 20}, {kEchoMode, 0}, {kEchoSync, 8}, {kFeedback, 25},
                              {kCryptMix, 12}, {kSize, 25}, {kDecay, 0.9f}, {kDamping, 70}});
        make("Static Liturgy", {{kEngine, 0}, {kLowCut, 200}, {kFuzzDrive, 75}, {kFuzzTone, 45}, {kDriveMix, 60}, {kDouble, 25},
                                {kChrMix, 30}, {kChrRate, 2.5f}, {kChrDepth, 70}, {kEchoMix, 25}, {kEchoMode, 1}, {kEchoSync, 7},
                                {kFeedback, 45}, {kWobble, 40}, {kCryptMix, 15}, {kHauntMode, 2}, {kHauntRate, 1.5f}, {kHauntDepth, 70}});
        // Ambient, reverb-heavy
        make("Drowned Cathedral", {{kEngine, 0}, {kOutput, -5.5f}, {kVelDrive, 10}, {kDouble, 50}, {kDetune, 14}, {kChrMix, 35}, {kEchoMix, 25}, {kEchoMode, 1},
                                   {kEchoSync, 13}, {kFeedback, 55}, {kEchoTone, 30}, {kCryptMix, 65}, {kSize, 100}, {kDecay, 16.0f},
                                   {kPredelay, 60}, {kDamping, 55}, {kDarkTail, 80}, {kCryptMod, 60}, {kHauntMode, 3},
                                   {kHauntRate, 0.08f}, {kHauntDepth, 60}});
        make("Below The Choir", {{kEngine, 0}, {kOutput, -3.0f}, {kVelDrive, 8}, {kDouble, 60}, {kChrMix, 40}, {kChrDepth, 55}, {kEchoMix, 15}, {kEchoMode, 3},
                                 {kEchoSync, 11}, {kFeedback, 40}, {kCryptMix, 60}, {kSize, 90}, {kDecay, 12.0f},
                                 {kDarkTail, 100}, {kAbyss, 80}, {kDamping, 50}});
        make("Endless Night", {{kEngine, 0}, {kOutput, -5.0f}, {kVelDrive, 5}, {kDouble, 20}, {kEchoMix, 30}, {kEchoSync, 14}, {kFeedback, 70}, {kEchoTone, 25},
                               {kWobble, 30}, {kCryptMix, 70}, {kSize, 100}, {kDecay, 20.0f}, {kDarkTail, 90}, {kCryptMod, 50},
                               {kHauntMode, 1}, {kHauntRate, 0.05f}, {kHauntDepth, 80}});
        // 0.3.0: the Maw engine.
        make("Hungry Dark", {{kVelDrive, 20}, {kDouble, 20}, {kCryptMix, 45}, {kEngine, 1}, {kMawDense, 85}, {kMawRegen, 62},
                             {kMawTime, 320}, {kMawTone, -45}, {kMawLfo, -35}, {kMawLfoRate, 0.2f}, {kHauntMode, 1}, {kHauntRate, 0.05f}});
        make("Gutter Bloom", {{kRoute, 1}, {kRustDrive, 45}, {kDriveMix, 70}, {kCryptMix, 35}, {kEngine, 1}, {kMawDense, 65},
                              {kMawRegen, 82}, {kMawTime, 140}, {kMawTone, 25}, {kMawNode, 1}, {kMawLfo, 25}, {kMawLfoRate, 0.6f}});
        make("Falling Choir", {{kDouble, 45}, {kChrMix, 25}, {kCryptMix, 50}, {kEngine, 1}, {kMawDense, 95}, {kMawRegen, 57},
                               {kMawTime, 450}, {kMawTone, -55}, {kMawNode, 2}, {kMawLfo, 40}, {kMawLfoRate, 0.15f}, {kPredelay, 60}});
        // 0.4.0: ten heavily distorted voices, all on the Maw engine (programs 21-30).
        make("Furnace Mouth", {{kOutput, -2.0f}, {kLowCut, 150}, {kRoute, 0}, {kVelDrive, 80}, {kRustDrive, 70}, {kFuzzDrive, 50}, {kDriveMix, 100},
                               {kDouble, 30}, {kCryptMix, 25}, {kMawDense, 70}, {kMawRegen, 50}, {kMawTime, 180}, {kMawNode, 1}, {kDarkTail, 40}});
        make("Bone Saw", {{kOutput, -1.0f}, {kLowCut, 300}, {kRoute, 2}, {kVelDrive, 40}, {kRustDrive, 90}, {kRustTone, 75}, {kFuzzDrive, 75}, {kFuzzTone, 60},
                          {kDriveMix, 100}, {kEchoMix, 20}, {kEchoSync, 5}, {kFeedback, 40}, {kEchoMode, 0}, {kCryptMix, 12},
                          {kHauntMode, 4}, {kHauntRate, 6.0f}, {kHauntDepth, 50}});
        make("Throat Of Nails", {{kLowCut, 100}, {kRoute, 1}, {kVelDrive, 90}, {kVelTone, 30}, {kRustDrive, 85}, {kDriveMix, 100},
                                 {kDouble, 60}, {kDetune, 20}, {kCryptMix, 20}, {kMawDense, 90}, {kMawRegen, 45}, {kMawTime, 90}, {kMawNode, 1}});
        make("Siren Of Rust", {{kOutput, -1.5f}, {kLowCut, 400}, {kRoute, 0}, {kRustDrive, 60}, {kFuzzDrive, 90}, {kFuzzTone, 50}, {kDriveMix, 100}, {kEchoMix, 30},
                               {kEchoMode, 1}, {kEchoSync, 8}, {kFeedback, 55}, {kWobble, 35}, {kCryptMix, 15}});
        make("Grave Choir Fuzz", {{kOutput, -1.5f}, {kVelDrive, 70}, {kFuzzDrive, 60}, {kFuzzTone, 45}, {kRustDrive, 75}, {kDriveMix, 100}, {kDouble, 85}, {kDetune, 22}, {kChrMix, 30},
                                  {kCryptMix, 40}, {kMawDense, 95}, {kMawRegen, 55}, {kMawTime, 400}, {kMawTone, -40}, {kMawNode, 2}, {kDarkTail, 60}});
        make("Meat Hook PA", {{kOutput, -0.5f}, {kLowCut, 450}, {kRoute, 2}, {kVelDrive, 60}, {kRustDrive, 80}, {kFuzzDrive, 80}, {kFuzzTone, 55}, {kDriveMix, 100},
                              {kEchoMix, 15}, {kEchoMode, 0}, {kEchoSync, 8}, {kFeedback, 30}, {kCryptMix, 10}, {kDarkTail, 10}});
        make("Sermon In Static", {{kOutput, -2.5f}, {kLowCut, 200}, {kRoute, 0}, {kVelDrive, 75}, {kRustDrive, 50}, {kFuzzDrive, 85}, {kFuzzTone, 40},
                                  {kDriveMix, 100}, {kChrMix, 40}, {kChrRate, 3.0f}, {kChrDepth, 80}, {kEchoMix, 25}, {kEchoMode, 2},
                                  {kCryptMix, 20}, {kMawNode, 3}, {kHauntMode, 2}, {kHauntRate, 2.0f}, {kHauntDepth, 60}});
        make("Blackened Wail", {{kOutput, -1.0f}, {kRoute, 1}, {kVelDrive, 85}, {kRustDrive, 60}, {kFuzzDrive, 55}, {kDriveMix, 95}, {kDouble, 50},
                                {kEchoMix, 30}, {kEchoSync, 13}, {kFeedback, 50}, {kEchoTone, 30}, {kCryptMix, 45}, {kMawDense, 80},
                                {kMawRegen, 65}, {kMawTime, 500}, {kMawTone, -60}, {kMawLfo, -40}, {kDarkTail, 80}});
        make("Iron Lung", {{kLowCut, 200}, {kRoute, 0}, {kVelDrive, 50}, {kRustDrive, 100}, {kRustTone, 40}, {kDriveMix, 100},
                           {kCryptMix, 20}, {kMawRegen, 70}, {kMawSync, 5}, {kMawMove, 2}, {kMawNode, 1},
                           {kHauntMode, 3}, {kHauntDepth, 80}});
        make("Hellmouth", {{kOutput, -1.5f}, {kRoute, 0}, {kVelDrive, 90}, {kRustDrive, 90}, {kFuzzDrive, 70}, {kDriveMix, 100}, {kDouble, 40},
                           {kEchoMix, 20}, {kEchoSync, 10}, {kFeedback, 60}, {kCryptMix, 40}, {kMawDense, 100}, {kMawRegen, 75},
                           {kMawNode, 1}, {kAbyss, 50}, {kPanMode, 1}, {kPanSync, 14}, {kPanDepth, 60}});
    }

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo info;
        info.name         = "Katabasis";
        info.vendor       = "VOXTECH";   // must match plugin.json "manufacturer"
        info.uniqueId     = MPC_FOURCC('V', 'X', 'K', 'B');   // must match plugin.json "uid"
        info.version      = 503;         // 0.5.3
        info.isInstrument = false;
        info.numInputs    = 2;
        info.numOutputs   = 2;
        info.tailSamples  = 44100 * 20;  // frozen/long crypt tails
        return info;
    }

    float sr_ = 44100.0f;
    double preparedSr_ = 0.0;   // the rate the delay lines were allocated for
    mpc::dsp::Biquad lowCut_[2];
    kb::Drive drive_;
    kb::Doubler doubler_;
    kb::Chorus chorus_;
    kb::Echo echo_;
    kb::Crypt crypt_;
    kb::Crypt hall_;   // the crypt behind the Maw (0.4.0)
    kb::Maw maw_;
    kb::Haunt haunt_;
    kb::AutoPan pan_;
    kb::Eye eye_;
    Targets sm_;
    float env_ = 0.0f, envAtk_ = 0.1f, envRel_ = 0.001f;
    static constexpr float kLimThresh = 0.79f;   // just under the ceiling's knee (-2 dBFS)
    float lim_ = 1.0f, limAtk_ = 0.1f, limRel_ = 0.0003f;
    bool onsetArmed_ = true, echoOn_ = false, cryptOn_ = false;
    kb::Life lifeEcho_, lifeCrypt_, lifeMaw_, lifeHall_;
    float engSm_ = 0.0f, hallSm_ = 0.0f, hauntOnSm_ = 1.0f;
    float echoHold_ = 0.0f, cryptHold_ = 0.0f, sendE_ = 0.0f, sendC_ = 0.0f;
    // Sleep while silent (0.5.3). -100 dBFS, the level the effects already treat as "quiet".
    static constexpr float kSilence = 1.0e-5f;
    static constexpr float kSleepSeconds = 5.0f;
    bool asleep_ = true;
    int quietRun_ = 0;

    std::atomic<float> meter_[kNumReadouts];
    int told_[kNumReadouts];
    int toldView_[kNumViews];
    std::atomic<float> aug_[kNumAugs];
    std::atomic<float> panPos_;
    int toldAug_[kNumAugs];
    float augEnv_[3] = {0, 0, 0};   // ghosts, echo, crypt return followers (audio thread)
    kb::Views views_;
    std::atomic<uint32_t> processing_{0};   // counts awake process() blocks (the worker's "audio is running")
    std::atomic<uint32_t> userEdits_{0};    // counts user parameter changes (page pictures)
    bool restPending_ = false;              // worker only: readouts still waiting for their turn
    std::atomic<std::thread::id> audioThread_{};   // the thread process() last ran on (see reset())
    std::atomic<bool> running_{true};
    std::thread worker_;
};

MPC_PLUGIN_ENTRY(Katabasis)
