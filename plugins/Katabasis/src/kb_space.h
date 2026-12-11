// Katabasis: the time-based effects. Doubler, Chorus, Echo, Crypt (reverb with the
// Dark Tail), Haunt (stereo motion of the wet returns) and the Eye analyser.
// Everything allocates in prepare() only; process paths are allocation and lock free.
#pragma once
#include "mpc_plugin.h"
#include "dsp/math.h"
#include "dsp/delay_line.h"
#include "dsp/noise.h"
#include "kb_drive.h"
#include <cmath>

namespace kb {

using mpc::clamp;
using mpc::dsp::DelayLine;
using mpc::dsp::fastSin01;   // sin(2*pi*phase), phase in [0,1)

inline float wrap01(float p) { return p - std::floor(p); }
// Equal-power pan gains from a position in [-1,1], using the fast sine.
inline void panGains(float p, float& gl, float& gr)
{
    const float t = (clamp(p, -1.0f, 1.0f) + 1.0f) * 0.125f;   // 0..0.25 of a cycle
    gl = fastSin01(t + 0.25f);   // cos
    gr = fastSin01(t);           // sin
}

// ---------------------------------------------------------------------------
// Two-tap crossfading delay pitch shifter (doubler voices, Abyss octave-down).
// ---------------------------------------------------------------------------
struct PitchShifter
{
    DelayLine buf;
    float phase = 0.0f, window = 2000.0f, ratio = 1.0f, base = 64.0f;
    void prepare(int maxSamples) { buf.prepare(maxSamples); }
    void reset() { buf.reset(); phase = 0.0f; }
    float process(float x)
    {
        buf.write(x);
        phase = wrap01(phase + (1.0f - ratio) / window);
        const float p2 = wrap01(phase + 0.5f);
        const float a = buf.readLinear(base + phase * window);
        const float b = buf.readLinear(base + p2 * window);
        const float ga = fastSin01(phase * 0.5f), gb = fastSin01(p2 * 0.5f);  // sin(pi*p): equal power pair
        return a * ga + b * gb;
    }
};

// ---------------------------------------------------------------------------
// Doubler: two detuned, slightly late copies, one each side.
// ---------------------------------------------------------------------------
class Doubler
{
public:
    void prepare(double sr)
    {
        sr_ = (float)sr;
        for (auto& v : voice_) v.prepare((int)(sr * 0.1) + 8);
        rng_.reseed(0x51A7u);
        reset();
    }
    void reset() { for (auto& v : voice_) v.reset(); drift_[0] = drift_[1] = 0.0f; target_[0] = target_[1] = 0.0f; counter_ = 0; }
    void setup(float detuneCents, float timeMs)
    {
        const float r = std::pow(2.0f, detuneCents / 1200.0f);
        voice_[0].ratio = r; voice_[1].ratio = 1.0f / r;
        voice_[0].window = voice_[1].window = 0.035f * sr_;
        baseL_ = timeMs * 0.001f * sr_;
        baseR_ = timeMs * 0.00137f * sr_;   // a different lag per side so they never phase-lock
    }
    void process(float mono, float& outL, float& outR)
    {
        if (--counter_ <= 0)   // new drift targets ~3 times a second
        {
            counter_ = (int)(sr_ * 0.31f);
            target_[0] = rng_.nextBipolar() * 0.0012f * sr_;
            target_[1] = rng_.nextBipolar() * 0.0012f * sr_;
        }
        for (int i = 0; i < 2; ++i) drift_[i] += 0.00008f * (target_[i] - drift_[i]);
        voice_[0].base = std::max(4.0f, baseL_ + drift_[0]);
        voice_[1].base = std::max(4.0f, baseR_ + drift_[1]);
        outL = voice_[0].process(mono);
        outR = voice_[1].process(mono);
    }
private:
    PitchShifter voice_[2];
    mpc::dsp::Xorshift32 rng_;
    float sr_ = 44100.0f, baseL_ = 800.0f, baseR_ = 1000.0f, drift_[2] = {0, 0}, target_[2] = {0, 0};
    int counter_ = 0;
};

// ---------------------------------------------------------------------------
// Chorus: three modulated taps, left, centre and right.
// ---------------------------------------------------------------------------
class Chorus
{
public:
    void prepare(double sr) { sr_ = (float)sr; line_.prepare((int)(sr * 0.05) + 8); reset(); }
    void reset() { line_.reset(); phase_ = 0.0f; }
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
        line_.write(mono);
        phase_ = wrap01(phase_ + inc_);
        outL = outR = 0.0f;
        for (int k = 0; k < 3; ++k)
        {
            const float m = 0.5f + 0.5f * fastSin01(wrap01(phase_ + k * 0.3333f));
            const float y = line_.readLinear(base_ + depth_ * m + k * 0.0017f * sr_);
            outL += y * g_[k][0]; outR += y * g_[k][1];
        }
        outL *= 0.6f; outR *= 0.6f;
    }
private:
    DelayLine line_;
    float sr_ = 44100.0f, phase_ = 0.0f, inc_ = 0.0f, depth_ = 0.0f, base_ = 0.0f, g_[3][2] = {};
};

// ---------------------------------------------------------------------------
// Echo: stereo delay with dark/tape feedback and four field modes.
// ---------------------------------------------------------------------------
struct EchoSettings { float timeSamples = 16000.0f; float feedback = 0.35f; float tone = 0.5f; float wobble = 0.1f; int mode = 1; };

class Echo
{
public:
    void prepare(double sr)
    {
        sr_ = (float)sr;
        maxDelay_ = (int)(sr * 4.2);
        for (auto& l : line_) l.prepare(maxDelay_ + 8);
        rng_.reseed(0xEC40u);
        reset();
    }
    void reset()
    {
        for (int c = 0; c < 2; ++c) { line_[c].reset(); lp_[c].reset(); hp_[c].reset(); fbState_[c] = 0.0f; }
        curTime_ = -1.0f; lfo_ = 0.0f; wobNoise_ = 0.0f; wobTarget_ = 0.0f; since_ = 0; pan_ = 0.0f; panTarget_ = 0.0f; rise_ = 0;
    }
    void setup(const EchoSettings& s)
    {
        set_ = s;
        target_ = clamp(s.timeSamples, 8.0f, (float)maxDelay_ - 4.0f);
        if (curTime_ < 0.0f) curTime_ = target_;
        for (int c = 0; c < 2; ++c) { lp_[c].set(1200.0f * std::pow(10.0f, s.tone), sr_); hp_[c].set(110.0f, sr_); }
        fb_ = clamp(s.feedback, 0.0f, 0.95f);
        wobDepth_ = clamp(s.wobble, 0.0f, 1.0f) * 0.0028f * sr_;
    }
    // A new phrase (an onset at the input) restarts the Rise mode's spread.
    void onset() { rise_ = 0; }

    void process(float inL, float inR, float& outL, float& outR)
    {
        curTime_ += 0.00025f * (target_ - curTime_);   // glide like tape when the time moves
        lfo_ = wrap01(lfo_ + 0.6f / sr_);
        if ((++wobCount_ & 1023) == 0) wobTarget_ = rng_.nextBipolar();
        wobNoise_ += 0.0005f * (wobTarget_ - wobNoise_);
        const float d = clamp(curTime_ + wobDepth_ * (0.6f * fastSin01(lfo_) + 0.4f * wobNoise_ + 1.0f), 2.0f, (float)maxDelay_ - 2.0f);

        const float rl = line_[0].readLinear(d), rr = line_[1].readLinear(d);
        const float fl = shape(0, rl), fr = shape(1, rr);
        const float mono = 0.5f * (inL + inR);

        switch (set_.mode)
        {
            case 0:   // Straight: stereo in, stereo out
                line_[0].write(inL + fl * fb_); line_[1].write(inR + fr * fb_);
                outL = rl; outR = rr; break;
            case 1:   // Ping-Pong: voice enters left, repeats cross sides
                line_[0].write(mono + fr * fb_); line_[1].write(fl * fb_);
                outL = rl; outR = rr; break;
            default:  // Scatter / Rise: one line, each repeat placed somewhere new
            {
                line_[0].write(mono + fl * fb_); line_[1].write(0.0f);
                if (++since_ >= (int)d)
                {
                    since_ = 0;
                    if (set_.mode == 2) panTarget_ = rng_.nextBipolar();
                    else { ++rise_; panTarget_ = ((rise_ & 1) ? 1.0f : -1.0f) * std::min(1.0f, rise_ * 0.22f); }
                }
                pan_ += 0.004f * (panTarget_ - pan_);
                float gl, gr; panGains(pan_, gl, gr);
                outL = rl * gl * 1.41f; outR = rl * gr * 1.41f; break;
            }
        }
    }
private:
    float shape(int c, float x)
    {
        float y = hp_[c].hp(lp_[c].lp(x));
        return mpc::dsp::fastTanh(y * 1.2f) * 0.8333f;   // tape-ish ceiling in the loop
    }
    DelayLine line_[2];
    OnePole lp_[2], hp_[2];
    mpc::dsp::Xorshift32 rng_;
    EchoSettings set_;
    float sr_ = 44100.0f, target_ = 16000.0f, curTime_ = -1.0f, fb_ = 0.3f, wobDepth_ = 0.0f;
    float lfo_ = 0.0f, wobNoise_ = 0.0f, wobTarget_ = 0.0f, fbState_[2] = {0, 0}, pan_ = 0.0f, panTarget_ = 0.0f;
    int maxDelay_ = 1, since_ = 0, rise_ = 0;
    unsigned wobCount_ = 0;
};

// ---------------------------------------------------------------------------
// Crypt: two 8-line feedback delay networks. The body network is the room; the
// tail network is fed from the body (and from the Abyss octave-down shadow) and
// is longer, darker and slower, so the late sound sinks as it decays.
// ---------------------------------------------------------------------------
struct CryptSettings
{
    float size = 0.6f, decay = 3.5f, predelayMs = 30.0f, damp = 0.4f, dark = 0.3f, abyss = 0.0f, mod = 0.3f, width = 1.0f;
    bool  freeze = false;
};

class Fdn8
{
public:
    void prepare(double sr, const float* baseMs, float maxScale)
    {
        sr_ = (float)sr;
        for (int i = 0; i < 8; ++i)
        {
            baseMs_[i] = baseMs[i];
            line_[i].prepare((int)(baseMs[i] * 0.001f * sr_ * maxScale + 0.004f * sr_) + 8);
        }
        reset();
    }
    void reset() { for (int i = 0; i < 8; ++i) { line_[i].reset(); lp_[i].reset(); state_[i] = 0.0f; } for (float& p : modPhase_) p = 0.0f; }
    void setup(float scale, float decayS, float lpHz, float modDepthMs, float modRate, bool freeze)
    {
        for (int i = 0; i < 8; ++i)
        {
            len_[i] = baseMs_[i] * 0.001f * sr_ * scale;
            gain_[i] = freeze ? 1.0f : std::pow(10.0f, -3.0f * (len_[i] / sr_) / std::max(0.1f, decayS));
            lp_[i].set(freeze ? 0.45f * sr_ : lpHz, sr_);
        }
        modDepth_ = modDepthMs * 0.001f * sr_;
        for (int k = 0; k < 4; ++k) modInc_[k] = modRate * (0.71f + 0.23f * k) / sr_;
        freeze_ = freeze;
    }
    // in[8]: what to add to each line; out: the 8 line outputs before mixing.
    void process(const float* in, float* out)
    {
        float v[8];
        for (int i = 0; i < 8; ++i)
        {
            if (i < 4)
            {
                modPhase_[i] = wrap01(modPhase_[i] + modInc_[i]);
                v[i] = line_[i].readLinear(len_[i] + modDepth_ * (1.0f + fastSin01(modPhase_[i])));
            }
            else v[i] = line_[i].readInt((int)len_[i]);
            out[i] = v[i];
            v[i] = freeze_ ? v[i] : lp_[i].lp(v[i]);
            v[i] *= gain_[i];
        }
        hadamard8(v);
        for (int i = 0; i < 8; ++i) line_[i].write(v[i] + in[i]);
    }
private:
    static void hadamard8(float* x)
    {
        for (int h = 1; h < 8; h <<= 1)
            for (int i = 0; i < 8; i += h << 1)
                for (int j = i; j < i + h; ++j) { const float a = x[j], b = x[j + h]; x[j] = a + b; x[j + h] = a - b; }
        for (int i = 0; i < 8; ++i) x[i] *= 0.35355339f;
    }
    DelayLine line_[8];
    OnePole lp_[8];
    float sr_ = 44100.0f, baseMs_[8] = {}, len_[8] = {}, gain_[8] = {}, state_[8] = {};
    float modDepth_ = 0.0f, modPhase_[4] = {0.0f, 0.25f, 0.5f, 0.75f}, modInc_[4] = {};
    bool freeze_ = false;
};

class Crypt
{
public:
    void prepare(double sr)
    {
        sr_ = (float)sr;
        static const float bodyMs[8] = {29.7f, 37.1f, 41.1f, 43.7f, 53.3f, 59.9f, 67.7f, 73.1f};
        static const float tailMs[8] = {83.3f, 97.9f, 107.3f, 113.9f, 127.1f, 139.7f, 151.3f, 163.9f};
        body_.prepare(sr, bodyMs, 1.6f);
        tail_.prepare(sr, tailMs, 1.6f);
        for (int c = 0; c < 2; ++c)
        {
            pre_[c].prepare((int)(sr * 0.26) + 8);
            for (int k = 0; k < 4; ++k) diff_[c][k].prepare((int)(sr * 0.02) + 8);
        }
        abyss_.prepare((int)(sr * 0.12) + 8);
        abyss_.ratio = 0.5f; abyss_.window = 0.06f * sr_; abyss_.base = 0.004f * sr_;
        reset();
    }
    void reset()
    {
        body_.reset(); tail_.reset(); abyss_.reset(); abyssLp_.reset(); abyssHp_.reset();
        for (int c = 0; c < 2; ++c) { pre_[c].reset(); for (auto& d : diff_[c]) d.reset(); }
    }
    void setup(const CryptSettings& s)
    {
        set_ = s;
        const float scale = 0.35f + 1.2f * clamp(s.size, 0.0f, 1.0f);
        const float lpHz = 18000.0f * std::pow(0.08f, clamp(s.damp, 0.0f, 1.0f));      // 18k .. 1.4k
        const float dark = clamp(s.dark, 0.0f, 1.0f);
        body_.setup(scale, s.decay, lpHz, 0.25f + 1.0f * s.mod, 0.3f + 0.9f * s.mod, s.freeze);
        tail_.setup(scale, s.decay * (1.0f + 1.5f * dark), std::max(250.0f, lpHz * (1.0f - 0.82f * dark)),
                    0.6f + 1.6f * s.mod, 0.12f + 0.3f * s.mod, s.freeze);
        preSamples_ = std::max(1.0f, s.predelayMs * 0.001f * sr_);
        static const float dms[4] = {4.71f, 3.59f, 12.73f, 9.31f};
        for (int k = 0; k < 4; ++k) diffLen_[k] = dms[k] * 0.001f * sr_ * (0.6f + 0.4f * scale);
        abyssLp_.set(1800.0f, sr_); abyssHp_.set(60.0f, sr_);
        width_ = clamp(s.width, 0.0f, 1.0f);
        inGain_ = s.freeze ? 0.0f : 1.0f;
    }
    void process(float inL, float inR, float& outL, float& outR)
    {
        inGain_s_ += 0.001f * (inGain_ - inGain_s_);
        float x[2] = {inL * inGain_s_, inR * inGain_s_};
        for (int c = 0; c < 2; ++c)
        {
            pre_[c].write(x[c]);
            float y = pre_[c].readLinear(preSamples_ + c * 7.0f);
            for (int k = 0; k < 4; ++k)   // Schroeder allpass diffusers
            {
                const float d = diff_[c][k].readInt((int)(diffLen_[k] * (c ? 1.07f : 1.0f)));
                const float w = y + 0.6f * d;
                diff_[c][k].write(w);
                y = d - 0.6f * w;
            }
            x[c] = y;
        }
        float inB[8], outB[8], inT[8], outT[8];
        for (int i = 0; i < 8; ++i) inB[i] = (i & 1 ? x[1] : x[0]) * 0.5f;
        body_.process(inB, outB);

        // Abyss: an octave-down shadow of the voice, dark and band-limited, fed to the tail only.
        float shadow = 0.0f;
        if (set_.abyss > 0.001f)
            shadow = abyssHp_.hp(abyssLp_.lp(abyss_.process(0.5f * (x[0] + x[1])))) * set_.abyss * 0.6f;
        const float feed = 0.15f + 0.35f * set_.dark;
        for (int i = 0; i < 8; ++i) inT[i] = outB[(i + 3) & 7] * feed + shadow * ((i & 1) ? 0.5f : -0.5f);
        tail_.process(inT, outT);

        const float bodyLevel = 1.0f - 0.45f * set_.dark;
        const float tailLevel = 0.25f + 1.1f * set_.dark;
        float l = 0.0f, r = 0.0f;
        for (int i = 0; i < 8; ++i)
        {
            const float s = (i & 2) ? -1.0f : 1.0f;
            const float v = outB[i] * bodyLevel + outT[i] * tailLevel;
            if (i & 1) r += v * s; else l += v * s;
        }
        l *= 0.35f; r *= 0.35f;
        tailEnergy_ += 0.0005f * (std::fabs(outT[0]) + std::fabs(outT[1]) - tailEnergy_);
        const float m = 0.5f * (l + r), sd = 0.5f * (l - r) * width_;
        outL = m + sd; outR = m - sd;
    }
    float tailLevel() const { return tailEnergy_; }
private:
    Fdn8 body_, tail_;
    DelayLine pre_[2], diff_[2][4];
    PitchShifter abyss_;
    OnePole abyssLp_, abyssHp_;
    CryptSettings set_;
    float sr_ = 44100.0f, preSamples_ = 1.0f, diffLen_[4] = {}, width_ = 1.0f, inGain_ = 1.0f, inGain_s_ = 1.0f, tailEnergy_ = 0.0f;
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
    void reset() { phase_ = 0.0f; count_ = 0; env_ = 0.0f; for (int k = 0; k < 4; ++k) { pan_[k] = target_[k] = 0.0f; } width_ = 1.0f; }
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
        switch (mode_)
        {
            case kOrbit:
                phase_ = wrap01(phase_ + rate_ / sr_);
                for (int k = 0; k < 4; ++k) target_[k] = depth_ * fastSin01(wrap01(phase_ + k * 0.25f * spread_));
                for (int k = 0; k < 4; ++k) pan_[k] = target_[k];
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
                        target_[k] = t * depth_;
                    }
                }
                for (int k = 0; k < 4; ++k) pan_[k] += slew_ * (target_[k] - pan_[k]);
                width_ = 1.0f;
                break;
            case kBreathe:
            {
                const float e = clamp(env_ * 4.0f, 0.0f, 1.0f);
                const float w = (1.0f - depth_) + depth_ * (0.2f + 1.6f * e) * (0.5f + spread_);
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
    float pan_[4] = {}, target_[4] = {};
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
