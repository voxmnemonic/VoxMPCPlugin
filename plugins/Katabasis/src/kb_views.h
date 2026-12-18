// Katabasis: the per-page pictures and the EYE page's omens.
//
// Most page pictures are strips bound straight to their knob. Where a picture
// needs two knobs at once, a read-only "view" parameter picks the frame of a
// picture strip in the skin (tools/make_skin.py draws the frames; the frame
// counts below must match it). The worker thread calls Views::update() 10
// times a second; a view only changes when the knobs it reflects move.
//
// eye_omen plays a short, rare animation on the EYE page (a moth, eyes in the
// dark, a second figure, a whisper, a hand, a bird) every minute or two while
// audio runs and the Eye is on. Frame 0 = nothing.
//
// No audio-thread code here; nothing in this file touches the sound.
#pragma once
#include <cmath>
#include <cstdint>

namespace kb {

// Frame layout shared with tools/make_skin.py (VIEW_FRAMES / OMENS there).
// 0.5.3: fewer frames (the MPC keeps every skin picture unpacked in RAM; see make_skin.py "skin diet").
constexpr int kEyeFrames = 16;                    // EYE readouts (meters, wings, wisp, tears, eyes, flames)
constexpr int kDriveLevels = 6;                   // DRIVE: 3 stages x 6 drive levels
constexpr int kDriveFrames = 3 * kDriveLevels;
constexpr int kGhostDouble = 8;                   // GHOSTS faces: 8 Double x 2 Detune steps
constexpr int kGhostDetune = 2;
constexpr int kGhostFrames = kGhostDouble * kGhostDetune;
constexpr int kEchoFb = 3;                        // ECHO figures: 4 modes x 3 feedback steps
constexpr int kEchoFrames = 4 * kEchoFb;
constexpr int kCryptPre = 4;                      // CRYPT tail graph: 4 predelay x 8 decay steps
constexpr int kCryptDecay = 8;
constexpr int kCryptFrames = kCryptPre * kCryptDecay;
constexpr int kHauntDepth = 3;                    // HAUNT: 5 modes x 3 depth steps
constexpr int kHauntFrames = 5 * kHauntDepth;
// 0.5.0 EYE augments (one strip per effect; Pan = 5 places x 4 strengths).
constexpr int kAugFrames = 8;
constexpr int kAugPanFrames = 20;
constexpr int kOmenFrames = 33;
constexpr int kOmenTicksPerFrame = 3;             // 300 ms a frame at the worker's 100 ms tick (0.5.2: 133 ms)

// Omen events: first frame and length (frames 1..32).
struct Omen { int first, length; };
constexpr Omen kOmens[6] = {{1, 6}, {7, 4}, {11, 5}, {16, 6}, {22, 5}, {27, 6}};

// Plain values the views read (filled by the plugin from its parameters).
struct ViewInputs
{
    float drive[3];        // 0..1 Velvet, Rust, Fuzz
    float dbl, detune;     // 0..1 of their ranges
    int   echoMode;        // 0..3
    float feedback;        // 0..1 of its range
    float predelay, decay; // 0..1 of their ranges (decay: the knob's own log scale)
    int   hauntMode;       // 0..4
    float hauntDepth;      // 0..1
};

class Views
{
public:
    // Normalised values (frame / (frames - 1)) for the five page views.
    void update(const ViewInputs& in, float out[5])
    {
        // DRIVE follows the stage that moved last.
        for (int s = 0; s < 3; ++s)
        {
            if (prevDrive_[s] >= 0.0f && std::fabs(in.drive[s] - prevDrive_[s]) > 1e-4f) lastStage_ = s;
            prevDrive_[s] = in.drive[s];
        }
        const int dq = q(in.drive[lastStage_], kDriveLevels);
        out[0] = norm(lastStage_ * kDriveLevels + dq, kDriveFrames);
        out[1] = norm(q(in.dbl, kGhostDouble) * kGhostDetune + q(in.detune, kGhostDetune), kGhostFrames);
        out[2] = norm(clampi(in.echoMode, 0, 3) * kEchoFb + q(in.feedback, kEchoFb), kEchoFrames);
        out[3] = norm(q(in.predelay, kCryptPre) * kCryptDecay + q(in.decay, kCryptDecay), kCryptFrames);
        out[4] = norm(clampi(in.hauntMode, 0, 4) * kHauntDepth + q(in.hauntDepth, kHauntDepth), kHauntFrames);
    }

    // Called every worker tick (100 ms). Returns the omen frame (0 = none).
    int omen(bool active)
    {
        if (!active) { event_ = -1; return 0; }
        if (event_ < 0)
        {
            if (wait_ <= 0) wait_ = nextWait();
            if (--wait_ > 0) return 0;
            event_ = (int)(rand() % 6u);
            if (event_ == lastEvent_) event_ = (event_ + 1) % 6;   // never the same twice running
            lastEvent_ = event_;
            step_ = 0;
        }
        const Omen& o = kOmens[event_];
        const int frame = o.first + step_ / kOmenTicksPerFrame;
        if (++step_ >= o.length * kOmenTicksPerFrame) { event_ = -1; wait_ = nextWait(); }
        return frame;
    }

private:
    static int clampi(int v, int lo, int hi) { return v < lo ? lo : (v > hi ? hi : v); }
    static int q(float v, int steps) { return clampi((int)std::lround(v * (float)(steps - 1)), 0, steps - 1); }
    // A hair above the exact frame, so a host that floors value * (frames - 1) can't land one short.
    static float norm(int frame, int frames) { const float v = ((float)frame + 0.001f) / (float)(frames - 1); return v > 1.0f ? 1.0f : v; }
public:
    static float omenValue(int frame) { return norm(frame, kOmenFrames); }
private:
    uint32_t rand() { s_ ^= s_ << 13; s_ ^= s_ >> 17; s_ ^= s_ << 5; return s_; }
    int nextWait() { return 450 + (int)(rand() % 750u); }   // ~45 to ~120 s at 100 ms a tick

    float prevDrive_[3] = {-1.0f, -1.0f, -1.0f};
    int lastStage_ = 0;
    int event_ = -1, lastEvent_ = -1, step_ = 0, wait_ = 0;
    uint32_t s_ = 0x0BADF00Du;
};

} // namespace kb
