// Katabasis: the Maw, a tail generator (the second engine of the CRYPT return).
//
// Where the Crypt imitates a room, the Maw is a feedback machine you play:
// eight delay lines all tuned from one Time, a mixing matrix whose amount is
// the Dense knob, and a feedback gain (Regen) that is allowed past unity.
//
//   in (stereo) -> predelay -> input diffusion (4 allpasses per side, amount = Dense)
//     -> TANK: 8 cubic-read delay lines. Line i is Time * (1 - Dense * spread_i) long,
//        so at Dense 0 every line has the same length (a plain echo) and turning
//        Dense up spreads them apart and smears the echoes into a tail.
//        The lines are mixed by a 3-stage butterfly of plane rotations: angle 0 is
//        the identity (each line only hears itself), 45 degrees mixes every line into
//        every other. The angle follows Dense. Every stage is orthogonal, so the
//        matrix never adds or removes energy; Regen alone sets the loop gain.
//     -> per line: Tone (bipolar one-pole: low-pass left, high-pass right), DC block
//     -> NODE, the thing in the loop that keeps Regen > 100% bounded:
//        Clean  a peak limiter over the whole tank (transparent until it is needed)
//        Grit   soft saturation in every line (tanh), louder Regen = more grit
//        Fall   Clean + an octave-down copy of the tank fed back into its input, so
//               each pass falls another octave
//        Rise   the same, an octave up
//   Regen: 0-50% = feedback 0..1 per pass; 50-75% = held at exactly 1 (an endless tail
//   the limiter keeps in check); 75-100% = above 1, the tail swells into the node and
//   blooms on its own.
//   LFO: centre off, left = smooth random wander, right = sine, on every line's length.
//   Time Move: what a change of Time does. Blend crossfades old -> new line length (no
//   pitch); Glide slews the length slowly (tape-like pitch bend); Jump slews it in ~10 ms.
//   Freeze: input muted, gain exactly 1, tone, LFO and node feed off, so it loops.
//
// All original code (MIT). Ideas used are textbook: feedback delay networks
// (Jot & Chaigne 1991; Stautner & Puckette 1982), Schroeder allpasses, orthogonal
// rotation butterflies. The control set was inspired by the behaviour of hardware
// "tail generator" reverbs described in public manuals; no code or data from any
// product is used.
#pragma once
#include "kb_dsp.h"
#include "kb_crypt.h"   // PitchShifter
#include <cmath>

namespace kb {

struct MawSettings
{
    float dense = 0.6f, regen = 0.4f, timeMs = 220.0f, tone = 0.0f, lfo = 0.2f, lfoRate = 0.3f;
    float predelayMs = 30.0f, width = 1.0f;
    int node = 0, move = 0;   // node: 0 Clean, 1 Grit, 2 Fall, 3 Rise; move: 0 Blend, 1 Glide, 2 Jump
    bool freeze = false;
};

class Maw
{
public:
    static constexpr int N = 8;
    static constexpr float kMaxTimeMs = 2000.0f;

    void prepare(double sr)
    {
        sr_ = (float)sr;
        const int maxLen = (int)((kMaxTimeMs + kMaxModMs + 10.0f) * 0.001f * sr_) + 8;
        for (int i = 0; i < N; ++i) line_[i].prepare(maxLen);
        for (int c = 0; c < 2; ++c) pre_[c].prepare((int)(sr * 0.26) + 16);
        static const float apMs[2][kAp] = {{4.71f, 3.59f, 12.73f, 9.31f}, {5.27f, 3.13f, 11.89f, 8.63f}};
        for (int c = 0; c < 2; ++c)
            for (int a = 0; a < kAp; ++a)
            {
                apLen_[c][a] = std::max(2, (int)(apMs[c][a] * 0.001f * sr_));
                ap_[c][a].prepare(apLen_[c][a] + 4);
            }
        shifter_.prepare((int)(sr * 0.16) + 16);
        shifter_.base = 0.003f * sr_;
        for (int i = 0; i < N; ++i)
        {
            drift_[i].seed(0x3A11u + 7919u * (uint32_t)i);
            lfoPhase_[i] = (float)i / (float)N;
        }
        reset();
    }

    void reset()
    {
        for (int i = 0; i < N; ++i)
        {
            line_[i].reset(); tone_[i].reset(); dc_[i].reset();
            lenA_[i] = lenB_[i] = lenT_[i]; xf_[i] = 0.0f;
        }
        for (int c = 0; c < 2; ++c) { pre_[c].reset(); for (auto& l : ap_[c]) l.reset(); }
        shifter_.reset(); shLp_.reset(); shHp_.reset();
        env_ = 0.0f; energy_ = 0.0f; quiet_ = 0;
        preSm_ = preT_; primed_ = false; gPrimed_ = false; rndMix_ = lfoRandom_ ? 1.0f : 0.0f;
        toneAmt_ = 0.0f; activeTone_ = 0; gritAmt_ = 0.0f;
    }

    // --- Going idle without a reset on the audio thread (see Crypt) -----------
    void setDrain(bool d) { if (d != drain_) { drain_ = d; setup(set_); } }
    int quietSamples() const { return quiet_; }
    void clearSmall()
    {
        for (int i = 0; i < N; ++i) { tone_[i].reset(); dc_[i].reset(); }
        shLp_.reset(); shHp_.reset(); shifter_.phase = 0.0f;
        env_ = 0.0f; energy_ = 0.0f; quiet_ = 0;
    }
    void flush(int n)
    {
        for (int i = 0; i < N; ++i) line_[i].zeroAdvance(n);
        for (int c = 0; c < 2; ++c) { pre_[c].zeroAdvance(n); for (auto& l : ap_[c]) l.zeroAdvance(n); }
        shifter_.buf.zeroAdvance(n);
    }
    int flushLength() const { return line_[0].size(); }

    void setup(const MawSettings& s)
    {
        set_ = s;
        const float dense = clamp(s.dense, 0.0f, 1.0f);
        const float t = clamp(s.timeMs, 2.0f, kMaxTimeMs) * 0.001f * sr_;
        // Spread: line i shrinks by up to spread_[i] of Time as Dense goes up.
        const float d = std::pow(dense, 0.75f);
        float lmax = 1.0f;
        for (int i = 0; i < N; ++i)
        {
            // Whole samples: an unmodulated cubic read is then exact, so a held tail does not dull.
            lenT_[i] = std::max(4.0f, std::round(t * (1.0f - d * kSpread[i])));
            lmax = std::max(lmax, lenT_[i]);
        }
        if (!primed_)
        {
            for (int i = 0; i < N; ++i) { lenA_[i] = lenB_[i] = lenT_[i]; xf_[i] = 0.0f; }
            preSm_ = std::max(2.0f, s.predelayMs * 0.001f * sr_);
            primed_ = true;
        }

        // Regen -> loop gain per pass of the longest line.
        const float r = clamp(s.regen, 0.0f, 1.0f);
        float g;
        if (r <= 0.5f)       g = r * 2.0f;
        else if (r <= 0.75f) g = 1.0f;
        else                 g = 1.0f + 0.4f * (r - 0.75f) * 4.0f;
        if (s.freeze) g = 1.0f;
        if (drain_) g = 0.1f;   // not heard: empty the tank fast
        gain_ = g;
        // Each line gets the gain for its own length, so short and long lines die together.
        // Targets only: the loop gains glide per sample (a step on a ringing tank comes
        // out one line length later as a click, e.g. on summon or Freeze).
        for (int i = 0; i < N; ++i) gLineT_[i] = std::pow(std::max(g, 1e-4f), lenT_[i] / lmax);
        if (g < 1e-3f) for (int i = 0; i < N; ++i) gLineT_[i] = 0.0f;
        gMoving_ = true;
        if (!gPrimed_) { for (int i = 0; i < N; ++i) gLine_[i] = gLineT_[i]; gPrimed_ = true; }
        passSec_ = lmax / sr_;

        // Matrix angle: 0 (identity) .. pi/4 (full mix).
        const float th = 0.785398f * std::pow(dense, 0.6f);
        rotC_ = std::cos(th); rotS_ = std::sin(th);
        apG_ = 0.7f * std::pow(dense, 0.8f);

        // Tone: centre (|t| < 2%) is off.
        const float tone = clamp(s.tone, -1.0f, 1.0f);
        // The filter fades in and out (~20 ms) instead of switching, and a change from
        // low-pass to high-pass fades out, swaps, and fades back in: no step in the loop.
        toneMode_ = s.freeze ? 0 : (tone < -0.02f ? -1 : (tone > 0.02f ? 1 : 0));
        toneLpHz_ = 18000.0f * std::pow(400.0f / 18000.0f, std::fabs(tone));
        toneHpHz_ = 20.0f * std::pow(3000.0f / 20.0f, std::max(0.0f, tone));
        applyToneCoefs();
        for (auto& f : dc_) f.set(5.0f, sr_);

        // LFO.
        const float lfo = clamp(s.lfo, -1.0f, 1.0f);
        lfoRandom_ = lfo < 0.0f;
        const float a = std::fabs(lfo) < 0.02f ? 0.0f : std::fabs(lfo);
        modT_ = s.freeze ? 0.0f : a * a * std::min(kMaxModMs * 0.001f * sr_, 0.3f * 0.001f * sr_ + 0.04f * t);
        lfoInc_ = clamp(s.lfoRate, 0.01f, 20.0f) / sr_;
        for (int i = 0; i < N; ++i) drift_[i].setRate(s.lfoRate * (0.7f + 0.09f * (float)i), sr_);

        // Time Move.
        move_ = s.move;
        // Glide: ~0.45 s, read head at most 0.5 samples/sample off speed (pitch within 0.5x..1.5x).
        // Jump: ~25 ms, at most 6 samples/sample (a fast, audible swoop, not a click).
        glide_ = move_ == 1 ? 1.0f - std::exp(-1.0f / (0.45f * sr_)) : 1.0f - std::exp(-1.0f / (0.025f * sr_));
        slewMax_ = move_ == 1 ? 0.5f : 6.0f;
        xfInc_ = 1.0f / (0.06f * sr_);

        node_ = s.node;
        shiftAmt_ = (s.freeze || node_ < 2) ? 0.0f : 0.55f;
        if (node_ == 2) { shifter_.ratio = 0.5f; shifter_.window = 0.07f * sr_; shLp_.set(2500.0f, sr_); shHp_.set(60.0f, sr_); }
        if (node_ == 3) { shifter_.ratio = 2.0f; shifter_.window = 0.045f * sr_; shLp_.set(7000.0f, sr_); shHp_.set(250.0f, sr_); }
        gritK_ = 1.2f + 1.8f * r;
        rel_ = 1.0f - std::exp(-1.0f / (0.15f * sr_));

        preT_ = std::max(2.0f, s.predelayMs * 0.001f * sr_);
        width_ = clamp(s.width, 0.0f, 1.0f);
        inGain_ = (s.freeze || drain_) ? 0.0f : 1.0f;
        if (drain_) shiftAmt_ = 0.0f;
    }

    // How long a thrown tail rings before the Throw hold may let go (seconds).
    float ringSeconds() const
    {
        if (gain_ >= 0.999f) return 20.0f;
        if (gain_ < 1e-3f) return std::max(0.5f, passSec_);
        return clamp(3.0f * passSec_ / -std::log10(gain_), 0.5f, 20.0f);
    }

    void process(float inL, float inR, float& outL, float& outR)
    {
        inGainSm_ += 0.001f * (inGain_ - inGainSm_);
        preSm_ += 0.0005f * (preT_ - preSm_);
        modDepth_ += 0.0005f * (modT_ - modDepth_);
        // 0.5.2: the LFO shape (sine right of centre, random left) glides instead of switching,
        // so turning Maw LFO through the centre no longer jumps every read head (a crackle).
        rndMix_ += 0.0005f * ((lfoRandom_ ? 1.0f : 0.0f) - rndMix_);
        shiftSm_ += 0.001f * (shiftAmt_ - shiftSm_);
        // Tone: fade toward the wanted filter; swap filter type only once faded out.
        const float toneT = (toneMode_ != 0 && toneMode_ == activeTone_) ? 1.0f : 0.0f;
        toneAmt_ += 0.001f * (toneT - toneAmt_);
        if (toneMode_ != activeTone_ && toneAmt_ < 1e-3f)
        {
            activeTone_ = toneMode_; toneAmt_ = 0.0f;
            for (auto& f : tone_) f.reset();
            applyToneCoefs();
        }
        gritAmt_ += 0.001f * (((node_ == 1 && !set_.freeze) ? 1.0f : 0.0f) - gritAmt_);

        // Predelay and input diffusion.
        float x[2] = {inL * inGainSm_, inR * inGainSm_};
        for (int c = 0; c < 2; ++c)
        {
            pre_[c].write(x[c]);
            float y = pre_[c].hermite(preSm_ + (float)c * 5.0f);
            for (int a = 0; a < kAp; ++a)
            {
                // Schroeder allpass: v = y + g*d; out = d - g*v.
                const float dl = ap_[c][a].tap(apLen_[c][a]);
                const float v = y + apG_ * dl;
                ap_[c][a].write(v);
                y = dl - apG_ * v;
            }
            x[c] = y;
        }

        // Read the tank.
        float v[N];
        const bool lfoOn = modDepth_ > 0.01f;
        if (lfoOn) lfoPh_ = wrap01(lfoPh_ + lfoInc_);
        for (int i = 0; i < N; ++i)
        {
            float m = 0.0f;
            if (lfoOn)
            {
                float w;
                if (rndMix_ <= 1e-4f) w = mpc::dsp::fastSin01(wrap01(lfoPh_ + lfoPhase_[i]));
                else if (rndMix_ >= 0.9999f) w = drift_[i].next();
                else
                {
                    const float ws = mpc::dsp::fastSin01(wrap01(lfoPh_ + lfoPhase_[i]));
                    w = ws + (drift_[i].next() - ws) * rndMix_;
                }
                m = modDepth_ * (1.0f + clamp(w, -1.0f, 1.0f));
            }
            float y;
            if (move_ == 0)
            {
                // Blend: crossfade between two read heads when the length changes.
                if (xf_[i] <= 0.0f && std::fabs(lenT_[i] - lenA_[i]) > 0.5f) { lenB_[i] = lenT_[i]; xf_[i] = 1e-6f; }
                if (xf_[i] > 0.0f)
                {
                    const float a = line_[i].hermite(lenA_[i] + m), b = line_[i].hermite(lenB_[i] + m);
                    y = a + (b - a) * xf_[i];
                    xf_[i] += xfInc_;
                    if (xf_[i] >= 1.0f) { lenA_[i] = lenB_[i]; xf_[i] = 0.0f; }
                }
                else y = line_[i].hermite(lenA_[i] + m);
            }
            else
            {
                lenA_[i] += clamp(glide_ * (lenT_[i] - lenA_[i]), -slewMax_, slewMax_);
                xf_[i] = 0.0f; lenB_[i] = lenA_[i];
                y = line_[i].hermite(lenA_[i] + m);
            }
            v[i] = y;
        }

        // Output taps (before the loop processing, so the node never colours the first echo).
        float l = 0.0f, r = 0.0f, mono = 0.0f;
        for (int i = 0; i < N; i += 2) { l += v[i] * kSign[i]; r += v[i + 1] * kSign[i + 1]; }
        for (int i = 0; i < N; ++i) mono += v[i] * kSign[i];
        l *= 0.5f; r *= 0.5f;

        // Loop: gain, tone, DC block, node.
        if (gMoving_)
        {
            bool still = true;
            for (int i = 0; i < N; ++i)
            {
                const float d = gLineT_[i] - gLine_[i];
                if (std::fabs(d) > 1e-6f) { gLine_[i] += clamp(d, -kGStep, kGStep); still = false; }
                else gLine_[i] = gLineT_[i];
            }
            if (still) gMoving_ = false;
        }
        float peak = 0.0f;
        for (int i = 0; i < N; ++i)
        {
            float y = v[i] * gLine_[i];
            if (activeTone_ != 0)
            {
                const float f = activeTone_ < 0 ? tone_[i].lp(y) : tone_[i].hp(y);
                y += toneAmt_ * (f - y);
            }
            y = dc_[i].hp(y);
            if (gritAmt_ > 1e-4f) y += gritAmt_ * (mpc::dsp::fastTanh(gritK_ * y) / gritK_ - y);
            v[i] = y;
            peak = std::max(peak, std::fabs(y));
        }
        // Peak limiter over the whole tank (all nodes; Grit rarely reaches it).
        env_ = peak > env_ ? peak : env_ + rel_ * (peak - env_);
        const float lg = env_ > kThr ? kThr / env_ : 1.0f;

        mixRotate(v);

        // Feed the tank: input on alternating signs (L -> even lines, R -> odd), plus the shifter.
        float sh = 0.0f;
        if (shiftSm_ <= 1e-4f && shiftAmt_ <= 0.0f && !shClean_)
        {   // off: wipe the shifter (32 KB) so Fall/Rise never replays an old tank
            shifter_.reset(); shLp_.reset(); shHp_.reset(); shClean_ = true;
        }
        if (shiftSm_ > 1e-4f || shiftAmt_ > 0.0f)
        {
            shClean_ = false;
            float s = shifter_.process(mono * 0.3536f);
            s = shLp_.lp(shHp_.hp(s));
            sh = s * shiftSm_;
        }
        for (int i = 0; i < N; ++i)
        {
            const float in = x[i & 1] * 0.5f * kSign[i] + sh * kSign[(i * 3 + 1) & 7];
            line_[i].write(clamp(v[i] * lg + in, -4.0f, 4.0f));
        }

        energy_ += 0.0005f * (std::fabs(l) + std::fabs(r) - energy_);
        const float mm = 0.5f * (l + r), sd = 0.5f * (l - r) * width_;
        outL = mm + sd; outR = mm - sd;
        quiet_ = (std::fabs(outL) + std::fabs(outR) < 2e-5f) ? quiet_ + 1 : 0;   // -100 dB
    }
    float tailLevel() const { return energy_; }

private:
    static constexpr int kAp = 4;
    static constexpr float kMaxModMs = 25.0f;
    static constexpr float kThr = 0.5f;
    // How far each line may shrink at full Dense (fraction of Time). Distinct and
    // non-harmonic so the echoes never line up again.
    static constexpr float kSpread[N] = {0.0f, 0.613f, 0.217f, 0.457f, 0.091f, 0.701f, 0.331f, 0.539f};
    static constexpr float kSign[N] = {1.0f, 1.0f, -1.0f, 1.0f, 1.0f, -1.0f, -1.0f, -1.0f};

    void applyToneCoefs()
    {
        if (activeTone_ < 0) for (auto& f : tone_) f.set(toneLpHz_, sr_);
        if (activeTone_ > 0) for (auto& f : tone_) f.set(toneHpHz_, sr_);
    }

    // 3-stage butterfly of plane rotations (orthogonal for any angle).
    void mixRotate(float* v) const
    {
        for (int h = 1; h < N; h <<= 1)
            for (int i = 0; i < N; i += h << 1)
                for (int j = i; j < i + h; ++j)
                {
                    const float a = v[j], b = v[j + h];
                    v[j] = rotC_ * a + rotS_ * b;
                    v[j + h] = -rotS_ * a + rotC_ * b;
                }
    }

    MawSettings set_;
    Line line_[N], pre_[2], ap_[2][kAp];
    int apLen_[2][kAp] = {};
    OnePole tone_[N], dc_[N], shLp_, shHp_;
    Drift drift_[N];
    PitchShifter shifter_;
    float sr_ = 44100.0f;
    float lenT_[N] = {}, lenA_[N] = {}, lenB_[N] = {}, xf_[N] = {}, gLine_[N] = {}, gLineT_[N] = {}, lfoPhase_[N] = {};
    float gain_ = 0.8f, passSec_ = 0.2f, rotC_ = 1.0f, rotS_ = 0.0f, apG_ = 0.0f;
    int toneMode_ = 0, node_ = 0, move_ = 0;
    bool lfoRandom_ = false, primed_ = false;
    float rndMix_ = 0.0f;
    float modT_ = 0.0f, modDepth_ = 0.0f, lfoInc_ = 0.0f, lfoPh_ = 0.0f;
    float slewMax_ = 1.0f, glide_ = 0.001f, xfInc_ = 0.001f, shiftAmt_ = 0.0f, shiftSm_ = 0.0f, gritK_ = 1.5f;
    float preT_ = 1000.0f, preSm_ = 1000.0f, width_ = 1.0f, inGain_ = 1.0f, inGainSm_ = 1.0f;
    float env_ = 0.0f, energy_ = 0.0f, rel_ = 0.0001f;
    float toneLpHz_ = 18000.0f, toneHpHz_ = 20.0f, toneAmt_ = 0.0f, gritAmt_ = 0.0f;
    int activeTone_ = 0, quiet_ = 0;
    bool drain_ = false, shClean_ = true, gMoving_ = false, gPrimed_ = false;
    static constexpr float kGStep = 0.0005f;   // ~45 ms for a full 0..1 swing at 44.1 kHz
};

} // namespace kb
