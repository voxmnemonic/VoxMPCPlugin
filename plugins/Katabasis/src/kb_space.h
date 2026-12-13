// Katabasis: the time-based effects. Doubler, Chorus, Echo, Crypt (kb_crypt.h,
// the reverb with the Dark Tail), Haunt (stereo motion of the wet returns) and
// the Eye analyser.
// Everything allocates in prepare() only; process paths are allocation and lock free.
// Every modulated delay read is cubic (Catmull-Rom) interpolated, so moving taps
// keep their top end and don't add the grainy noise of linear reads.
#pragma once
#include "kb_dsp.h"
#include "kb_drive.h"
#include "kb_crypt.h"
#include <cmath>

namespace kb {

using mpc::dsp::fastSin01;   // sin(2*pi*phase), phase in [0,1)

// ---------------------------------------------------------------------------
// Doubler: two "second takes", one each side. Each is a micro pitch-shifted,
// slightly late copy whose timing, pitch and level wander slowly and
// independently (like a singer who can't sing it the same way twice), with its
// own slightly different tone. Not a chorus: nothing cycles.
// ---------------------------------------------------------------------------
class Doubler
{
public:
    void prepare(double sr)
    {
        sr_ = (float)sr;
        for (int v = 0; v < 2; ++v)
        {
            voice_[v].prepare((int)(sr * 0.12) + 16);
            voice_[v].window = 0.03f * sr_;
            timeDrift_[v].seed(0x51A7u + 17u * v);  timeDrift_[v].setRate(0.35f + 0.2f * v, sr_);
            pitchDrift_[v].seed(0x9177u + 31u * v); pitchDrift_[v].setRate(0.6f + 0.25f * v, sr_);
            levelDrift_[v].seed(0x1E4Eu + 7u * v);  levelDrift_[v].setRate(0.4f, sr_);
            hp_[v].set(110.0f, sr_);
            lp_[v].set(v == 0 ? 9500.0f : 7800.0f, sr_);
        }
        reset();
    }
    void reset() { for (int v = 0; v < 2; ++v) { voice_[v].reset(); hp_[v].reset(); lp_[v].reset(); } }
    void setup(float detuneCents, float timeMs)
    {
        cents_ = clamp(detuneCents, 0.0f, 40.0f);
        const float half = 0.5f * voice_[0].window;
        base_[0] = std::max(0.0015f * sr_, timeMs * 0.001f * sr_ - half);
        base_[1] = std::max(0.0015f * sr_, timeMs * 0.00137f * sr_ - half);   // a different lag per side
    }
    void process(float mono, float& outL, float& outR)
    {
        float o[2];
        for (int v = 0; v < 2; ++v)
        {
            const float c = (v == 0 ? 1.0f : -1.0f) * cents_ * (1.0f + 0.35f * pitchDrift_[v].next());
            const float x = c * (0.693147f / 1200.0f);
            voice_[v].ratio = 1.0f + x + 0.5f * x * x;                         // 2^(c/1200)
            voice_[v].base = base_[v] + 0.0015f * sr_ * (1.0f + timeDrift_[v].next());
            const float level = 1.0f + 0.12f * levelDrift_[v].next();
            o[v] = lp_[v].lp(hp_[v].hp(voice_[v].process(mono))) * level;
        }
        outL = o[0]; outR = o[1];
    }
private:
    PitchShifter voice_[2];
    Drift timeDrift_[2], pitchDrift_[2], levelDrift_[2];
    OnePole hp_[2], lp_[2];
    float sr_ = 44100.0f, cents_ = 12.0f, base_[2] = {800.0f, 1000.0f};
};

// ---------------------------------------------------------------------------
// Chorus: three modulated taps, left, centre and right. Each tap's sweep is a
// sine with a little random drift in it, and the wet path is band-limited
// (120 Hz .. 9 kHz) like a bucket-brigade chorus: lush, never metallic.
// ---------------------------------------------------------------------------
class Chorus
{
public:
    void prepare(double sr)
    {
        sr_ = (float)sr; line_.prepare((int)(sr * 0.06) + 16);
        for (int k = 0; k < 3; ++k) { drift_[k].seed(0xC40u + 101u * k); drift_[k].setRate(0.7f + 0.3f * k, sr_); }
        hp_.set(120.0f, sr_);
        for (int c = 0; c < 2; ++c) lp_[c].set(9000.0f, sr_);
        reset();
    }
    void reset() { line_.reset(); phase_ = 0.0f; hp_.reset(); lp_[0].reset(); lp_[1].reset(); }
    void setup(float rateHz, float depth, float width)
    {
        inc_ = rateHz / sr_;
        depth_ = clamp(depth, 0.0f, 1.0f) * 0.0055f * sr_;
        base_ = 0.011f * sr_;
        panGains(-width, g_[0][0], g_[0][1]);
        g_[1][0] = g_[1][1] = 0.7071f;
        panGains(width, g_[2][0], g_[2][1]);
    }
    void process(float mono, float& outL, float& outR)
    {
        line_.write(hp_.hp(mono));
        phase_ = wrap01(phase_ + inc_);
        float l = 0.0f, r = 0.0f;
        for (int k = 0; k < 3; ++k)
        {
            const float m = 0.5f + 0.5f * (0.85f * fastSin01(wrap01(phase_ + k * 0.3333f)) + 0.15f * drift_[k].next());
            const float y = line_.hermite(base_ + depth_ * m + k * 0.0017f * sr_);
            l += y * g_[k][0]; r += y * g_[k][1];
        }
        outL = lp_[0].lp(l) * 0.6f; outR = lp_[1].lp(r) * 0.6f;
    }
private:
    Line line_;
    Drift drift_[3];
    OnePole hp_, lp_[2];
    float sr_ = 44100.0f, phase_ = 0.0f, inc_ = 0.0f, depth_ = 0.0f, base_ = 0.0f, g_[3][2] = {};
};

// ---------------------------------------------------------------------------
// Echo: stereo tape-style delay with four field modes. Each repeat passes the
// tone filters, a soft tape ceiling and a short allpass that smears transients a
// little more every time round, so repeats age and blur like tape instead of
// staying digitally sharp. Time changes glide like a tape speed change.
// ---------------------------------------------------------------------------
struct EchoSettings { float timeSamples = 16000.0f; float feedback = 0.35f; float tone = 0.5f; float wobble = 0.1f; int mode = 1; };

class Echo
{
public:
    void prepare(double sr)
    {
        sr_ = (float)sr;
        maxDelay_ = (int)(sr * 4.2);
        for (int c = 0; c < 2; ++c) { line_[c].prepare(maxDelay_ + 16); ap_[c].prepare((int)(sr * 0.01) + 8); }
        apLen_[0] = (int)(0.0037f * sr_); apLen_[1] = (int)(0.0043f * sr_);
        rng_.reseed(0xEC40u);
        flutter_.seed(0xF1u); flutter_.setRate(5.5f, sr_);
        duckStep_ = 1.0f / (0.005f * sr_);
        reset();
    }
    void reset()
    {
        for (int c = 0; c < 2; ++c) { line_[c].reset(); ap_[c].reset(); lp_[c].reset(); hp_[c].reset(); }
        curTime_ = -1.0f; lfo_ = 0.0f; wobNoise_ = 0.0f; wobTarget_ = 0.0f; since_ = 0; pan_ = 0.0f; panTarget_ = 0.0f; rise_ = 0;
        mode_ = set_.mode; duck_ = 1.0f; quiet_ = 0; fbSm_ = fb_; inSm_ = inT_;
    }
    // Going idle without a reset on the audio thread (see Crypt): drain = no input,
    // no feedback; once quiet, flush() wipes the 4 s lines a block at a time.
    void setDrain(bool d) { if (d != drain_) { drain_ = d; setup(set_); } }
    int quietSamples() const { return quiet_; }
    void clearSmall() { for (int c = 0; c < 2; ++c) { lp_[c].reset(); hp_[c].reset(); } quiet_ = 0; }
    void flush(int n) { for (int c = 0; c < 2; ++c) { line_[c].zeroAdvance(n); ap_[c].zeroAdvance(n); } }
    int flushLength() const { return line_[0].size(); }

    void setup(const EchoSettings& s)
    {
        set_ = s;
        target_ = clamp(s.timeSamples, 8.0f, (float)maxDelay_ - 8.0f);
        if (curTime_ < 0.0f) curTime_ = target_;
        for (int c = 0; c < 2; ++c) { lp_[c].set(1200.0f * std::pow(10.0f, s.tone), sr_); hp_[c].set(110.0f, sr_); }
        fb_ = drain_ ? 0.0f : clamp(s.feedback, 0.0f, 0.95f);
        inT_ = drain_ ? 0.0f : 1.0f;
        wobDepth_ = clamp(s.wobble, 0.0f, 1.0f) * 0.0028f * sr_;
        flutDepth_ = clamp(s.wobble, 0.0f, 1.0f) * 0.00012f * sr_;
    }
    // A new phrase (an onset at the input) restarts the Rise mode's spread.
    void onset() { rise_ = 0; }

    void process(float inL, float inR, float& outL, float& outR)
    {
        curTime_ += 0.00025f * (target_ - curTime_);   // glide like tape when the time moves
        fbSm_ += 0.002f * (fb_ - fbSm_);
        inSm_ += 0.002f * (inT_ - inSm_);
        inL *= inSm_; inR *= inSm_;
        lfo_ = wrap01(lfo_ + 0.6f / sr_);
        if ((++wobCount_ & 1023) == 0) wobTarget_ = rng_.nextBipolar();
        wobNoise_ += 0.0005f * (wobTarget_ - wobNoise_);
        const float d = curTime_ + wobDepth_ * (0.6f * fastSin01(lfo_) + 0.4f * wobNoise_ + 1.0f) + flutDepth_ * (1.0f + flutter_.next());

        const float rl = line_[0].hermite(d), rr = line_[1].hermite(d);
        const float mono = 0.5f * (inL + inR);

        // A Mode change dips the returns for ~10 ms around the switch.
        if (mode_ != set_.mode) { duck_ -= duckStep_; if (duck_ <= 0.0f) { duck_ = 0.0f; mode_ = set_.mode; } }
        else if (duck_ < 1.0f) duck_ = std::min(1.0f, duck_ + duckStep_);

        switch (mode_)
        {
            case 0:   // Straight: stereo in, stereo out
                line_[0].write(inL + shape(0, rl) * fbSm_); line_[1].write(inR + shape(1, rr) * fbSm_);
                outL = rl; outR = rr; break;
            case 1:   // Ping-Pong: voice enters left, repeats cross sides
            {
                const float fl = shape(0, rl), fr = shape(1, rr);
                line_[0].write(mono + fr * fbSm_); line_[1].write(fl * fbSm_);
                outL = rl; outR = rr; break;
            }
            default:  // Scatter / Rise: one line, each repeat placed somewhere new
            {
                line_[0].write(mono + shape(0, rl) * fbSm_); line_[1].write(0.0f);
                if (++since_ >= (int)d)
                {
                    since_ = 0;
                    if (mode_ == 2) panTarget_ = rng_.nextBipolar();
                    else { ++rise_; panTarget_ = ((rise_ & 1) ? 1.0f : -1.0f) * std::min(1.0f, rise_ * 0.22f); }
                }
                pan_ += 0.004f * (panTarget_ - pan_);
                float gl, gr; panGains(pan_, gl, gr);
                outL = rl * gl * 1.41f; outR = rl * gr * 1.41f; break;
            }
        }
        outL *= duck_; outR *= duck_;
        quiet_ = (std::fabs(outL) + std::fabs(outR) < 2e-5f) ? quiet_ + 1 : 0;   // -100 dB
    }
private:
    float shape(int c, float x)
    {
        float y = hp_[c].hp(lp_[c].lp(x));
        // Allpass smear (Schroeder, g = 0.35).
        const float dl = ap_[c].tap(apLen_[c]);
        const float w = y + 0.35f * dl;
        ap_[c].write(w);
        y = dl - 0.35f * w;
        return mpc::dsp::fastTanh(y * 1.2f) * 0.8333f;   // tape-ish ceiling in the loop
    }
    Line line_[2], ap_[2];
    int apLen_[2] = {160, 190};
    OnePole lp_[2], hp_[2];
    mpc::dsp::Xorshift32 rng_;
    Drift flutter_;
    EchoSettings set_;
    float sr_ = 44100.0f, target_ = 16000.0f, curTime_ = -1.0f, fb_ = 0.3f, wobDepth_ = 0.0f, flutDepth_ = 0.0f;
    float lfo_ = 0.0f, wobNoise_ = 0.0f, wobTarget_ = 0.0f, pan_ = 0.0f, panTarget_ = 0.0f;
    float duck_ = 1.0f, duckStep_ = 0.004f, fbSm_ = 0.0f, inT_ = 1.0f, inSm_ = 1.0f;
    bool drain_ = false;
    int quiet_ = 0;
    int maxDelay_ = 1, since_ = 0, rise_ = 0, mode_ = 1;
    unsigned wobCount_ = 0;
};

// ---------------------------------------------------------------------------
// Haunt: moves the four wet returns (doubler, chorus, echo, crypt) around the
// field; the dry voice is never touched.
// ---------------------------------------------------------------------------
class Haunt
{
public:
    enum { kOff, kOrbit, kSwarm, kBreathe, kFlicker };
    void prepare(double sr) { sr_ = (float)sr; rng_.reseed(0x4A11u); reset(); }
    void reset() { phase_ = 0.0f; count_ = 0; env_ = 0.0f; for (int k = 0; k < 4; ++k) { pan_[k] = target_[k] = unit_[k] = 0.0f; } width_ = 1.0f; depthSm_ = depth_; }
    void setup(int mode, float rateHz, float depth, float spread)
    {
        mode_ = mode; rate_ = rateHz; depth_ = clamp(depth, 0.0f, 1.0f); spread_ = clamp(spread, 0.0f, 1.0f);
        const float period = sr_ / std::max(0.02f, rateHz);
        eventLen_ = (int)(mode == kFlicker ? period * 0.25f : period);
        slew_ = mode == kFlicker ? 0.006f : mode == kSwarm ? std::min(0.002f, 8.0f / period) : 0.01f;
    }
    // env: the voice's level (0..~1); call once per frame before move().
    void tick(float voiceEnv)
    {
        env_ = voiceEnv;
        // Depth (and the Summoned switch, which arrives as depth) glides per sample: no
        // block-sized steps in the pan positions.
        depthSm_ += 0.0015f * (depth_ - depthSm_);
        switch (mode_)
        {
            case kOrbit:
                phase_ = wrap01(phase_ + rate_ / sr_);
                for (int k = 0; k < 4; ++k) target_[k] = depthSm_ * fastSin01(wrap01(phase_ + k * 0.25f * spread_));
                for (int k = 0; k < 4; ++k) pan_[k] += 0.004f * (target_[k] - pan_[k]);   // eases in from wherever it was
                width_ = 1.0f;
                break;
            case kSwarm:
            case kFlicker:
                if (--count_ <= 0)
                {
                    count_ = std::max(64, eventLen_);
                    const float shared = rng_.nextBipolar();
                    for (int k = 0; k < 4; ++k)
                    {
                        const float own = rng_.nextBipolar();
                        float t = shared * (1.0f - spread_) + own * spread_;
                        if (mode_ == kFlicker) t = t >= 0.0f ? 1.0f : -1.0f;
                        unit_[k] = t;
                    }
                }
                for (int k = 0; k < 4; ++k) pan_[k] += slew_ * (unit_[k] * depthSm_ - pan_[k]);
                width_ = 1.0f;
                break;
            case kBreathe:
            {
                const float e = clamp(env_ * 4.0f, 0.0f, 1.0f);
                const float w = (1.0f - depthSm_) + depthSm_ * (0.2f + 1.6f * e) * (0.5f + spread_);
                width_ += 0.0015f * (w - width_);
                for (int k = 0; k < 4; ++k) pan_[k] *= 0.999f;
                break;
            }
            default:
                for (int k = 0; k < 4; ++k) pan_[k] *= 0.999f;
                width_ += 0.002f * (1.0f - width_);
                break;
        }
    }
    // Move one stereo return k (0 doubler, 1 chorus, 2 echo, 3 crypt) in place.
    void move(int k, float& l, float& r) const
    {
        const float m = 0.5f * (l + r);
        const float s = 0.5f * (l - r) * width_;
        l = m + s; r = m - s;
        const float p = pan_[k];
        const float a = std::fabs(p);
        if (a < 1e-4f) return;
        float gl, gr; panGains(p, gl, gr);
        l = l * (1.0f - a) + m * gl * 1.4142f * a;
        r = r * (1.0f - a) + m * gr * 1.4142f * a;
    }
    float position() const { return 0.25f * (pan_[0] + pan_[1] + pan_[2] + pan_[3]); }
private:
    mpc::dsp::Xorshift32 rng_;
    float sr_ = 44100.0f, rate_ = 0.2f, depth_ = 0.5f, spread_ = 0.7f, phase_ = 0.0f, slew_ = 0.01f, env_ = 0.0f, width_ = 1.0f;
    float pan_[4] = {}, target_[4] = {}, unit_[4] = {}, depthSm_ = 0.5f;
    int mode_ = kOff, count_ = 0, eventLen_ = 1000;
};

// ---------------------------------------------------------------------------
// Eye: cheap meters for the visualizer, written by the audio thread into plain
// floats that a worker thread reads and reports to the host.
// ---------------------------------------------------------------------------
class Eye
{
public:
    void prepare(double sr)
    {
        sr_ = (float)sr;
        static const float hz[5] = {160.0f, 420.0f, 1100.0f, 2800.0f, 7000.0f};
        for (int b = 0; b < 5; ++b) band_[b].set(hz[b], 1.2f, sr_);
        rel_ = 1.0f - std::exp(-1.0f / (0.18f * sr_));
        reset();
    }
    void reset() { for (auto& b : band_) b.reset(); for (float& v : env_) v = 0.0f; }
    // Levels: 0 inL, 1 inR, 2 outL, 3 outR, 4.. 8 bands; plus a position and width estimate.
    void process(float inL, float inR, float outL, float outR)
    {
        follow(0, std::fabs(inL)); follow(1, std::fabs(inR));
        follow(2, std::fabs(outL)); follow(3, std::fabs(outR));
        const float mono = 0.5f * (inL + inR);
        for (int b = 0; b < 5; ++b) { float lp, bp, hp; band_[b].tick(mono, lp, bp, hp); follow(4 + b, std::fabs(bp)); }
        const float m = 0.5f * (outL + outR), s = 0.5f * (outL - outR);
        eL_ += rel_ * (outL * outL - eL_); eR_ += rel_ * (outR * outR - eR_);
        eM_ += rel_ * (m * m - eM_); eS_ += rel_ * (s * s - eS_);
    }
    float level(int i) const { return env_[i]; }
    float position() const { const float t = eL_ + eR_; return t > 1e-9f ? (eR_ - eL_) / t : 0.0f; }   // -1 left .. 1 right
    float width() const { const float t = eM_ + eS_; return t > 1e-9f ? eS_ / t : 0.0f; }               // 0 mono .. ~0.5+ wide
private:
    void follow(int i, float a) { env_[i] += (a > env_[i] ? 0.05f : rel_) * (a - env_[i]); }
    Svf band_[5];
    float sr_ = 44100.0f, rel_ = 0.0001f, env_[9] = {};
    float eL_ = 0.0f, eR_ = 0.0f, eM_ = 0.0f, eS_ = 0.0f;
};

} // namespace kb
