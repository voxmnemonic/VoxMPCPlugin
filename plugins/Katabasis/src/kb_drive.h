// Katabasis: the drive section. Three stages (Velvet, Rust, Wire) run inside one
// 4x oversampled domain (two polyphase IIR halfband stages, ~-100 dB images) with
// three routings. Every shaper is also antiderivative-antialiased (ADAA, first
// order), so even Rust at full gain and Wire's wavefolder stay clean of the
// inharmonic fizz that plain oversampling leaves behind. The dry voice is blended
// in the same domain so the anti-alias filters never comb against the clean path,
// and alignDry() gives the global Mix an identically filtered dry signal.
#pragma once
#include "kb_dsp.h"
#include "dsp/biquad.h"
#include <cmath>

namespace kb {

// Triangle wavefolder: |x| beyond 1 folds back; continuous for every x. Period 4.
inline float fold(float x)
{
    const float w = x + 1.0f - 4.0f * std::floor(0.25f * (x + 1.0f));   // [0,4)
    return 1.0f - std::fabs(w - 2.0f);
}

namespace shapes {

// Velvet: a biased algebraic sigmoid u/sqrt(1+u^2): softer knee than tanh, and the
// bias makes it asymmetric, so it adds even (tube-like) harmonics. DC removed after.
struct Velvet
{
    double b = 0.25, sb = 0.25 / std::sqrt(1.0 + 0.0625);
    static double s(double u) { return u / std::sqrt(1.0 + u * u); }
    double f(double x) const { return s(x + b) - sb; }
    double F(double x) const { const double u = x + b; return std::sqrt(1.0 + u * u) - sb * x; }
};

// Rust: asymmetric cubic clipper, a low ceiling on the positive half and a high one
// on the negative half, like a starved transistor fuzz.
struct Rust
{
    double tp = 0.5, tn = 1.0;
    static double c(double u) { return u >= 1.0 ? 2.0 / 3.0 : (u <= -1.0 ? -2.0 / 3.0 : u - u * u * u / 3.0); }
    static double C(double u) { const double a = std::fabs(u); return a >= 1.0 ? (2.0 / 3.0) * a - 0.25 : u * u * 0.5 - u * u * u * u / 12.0; }
    double f(double x) const { return x >= 0.0 ? tp * c(x / tp) : tn * c(x / tn); }
    double F(double x) const { return x >= 0.0 ? tp * tp * C(x / tp) : tn * tn * C(x / tn); }
};

// Wire: triangle wavefolder blended with a rectified fold (octave-up grit).
struct Wire
{
    double m = 0.0;   // 0 pure fold .. 0.5 half rectified
    static double foldD(double u) { const double w = u + 1.0 - 4.0 * std::floor(0.25 * (u + 1.0)); return 1.0 - std::fabs(w - 2.0); }
    static double G(double u)   // antiderivative of foldD with G(0) = 0 (periodic, period 4)
    {
        const double w = u + 1.0 - 4.0 * std::floor(0.25 * (u + 1.0));
        return w < 2.0 ? 0.5 * (w - 1.0) * (w - 1.0) : 1.0 - 0.5 * (3.0 - w) * (3.0 - w);
    }
    double f(double x) const { return (1.0 - m) * foldD(0.7 * x) + m * foldD(0.7 * std::fabs(x)); }
    double F(double x) const
    {
        const double a = G(0.7 * x) / 0.7;
        const double r = (x >= 0.0 ? 1.0 : -1.0) * G(0.7 * std::fabs(x)) / 0.7;
        return (1.0 - m) * a + m * r;
    }
};

} // namespace shapes

// Settings the drive reads once per block (plain values).
struct DriveSettings
{
    int   route = 0;          // 0 series, 1 parallel, 2 split
    float mix = 0.5f;         // 0..1
    float drive[3] = {0, 0, 0}, tone[3] = {0.5f, 0.5f, 0.5f}, level[3] = {1, 1, 1};
    bool  on[3] = {true, true, true};   // 0.4.0 stage switches: fade the stage's weight only, keep its curve
};

class Drive
{
public:
    void prepare(double sr)
    {
        sr_ = (float)sr;
        srOs_ = (float)sr * 4.0f;
        for (int ch = 0; ch < 2; ++ch) { os_[ch].init(); dryOs_[ch].init(); }
        gateAtk_ = 1.0f - std::exp(-1.0f / (0.0005f * sr_));
        gateRel_ = 1.0f - std::exp(-1.0f / (0.06f * sr_));
        smooth_ = 1.0f - std::exp(-1.0f / (0.02f * sr_));
        duckStep_ = 1.0f / (0.008f * sr_);
        reset();
    }
    void reset()
    {
        for (int ch = 0; ch < 2; ++ch)
        {
            os_[ch].reset(); dryOs_[ch].reset();
            for (int s = 0; s < 3; ++s) { toneLp_[ch][s].reset(); preHp_[ch][s].reset(); dc_[ch][s].reset(); }
            band_[ch].reset(); vel_[ch].reset(); rust_[ch].reset(); wire_[ch].reset();
            gateEnv_[ch] = 0.0f;
        }
        for (int s = 0; s < 3; ++s) { wSm_[s] = wTarget_[s]; gSm_[s] = gTarget_[s]; mkSm_[s] = mkTarget_[s]; }
        mixSm_ = mixTarget_;
        route_ = set_.route; duck_ = 1.0f;
    }

    // Per block: targets and coefficients from the settings.
    void setup(const DriveSettings& d)
    {
        set_ = d;
        for (int s = 0; s < 3; ++s)
        {
            const float dr = clamp(d.drive[s], 0.0f, 1.0f);
            gTarget_[s] = 1.0f + dr * dr * (s == 1 ? 60.0f : s == 0 ? 30.0f : 18.0f);   // Wire tops out lower: more folds only add fizz
            wTarget_[s] = d.on[s] ? clamp(dr * 6.0f, 0.0f, 1.0f) : 0.0f;
        }
        const double wm = 0.5 * clamp(d.drive[2], 0.0f, 1.0f);
        for (int ch = 0; ch < 2; ++ch) wire_[ch].shape.m = wm;
        // Make-up: each stage's output RMS for a sine at a typical vocal peak
        // (measured through the stage's own curve, 32 points) is brought back to
        // the input's RMS, so turning a drive up changes the tone, not the level.
        // Wire's input is first narrowed to its radio band, so it is driven from a
        // lower level and given that energy back.
        mkTarget_[0] = makeup(vel_[0].shape, 0.25 * gTarget_[0], 0.3);
        mkTarget_[1] = makeup(rust_[0].shape, 0.25 * gTarget_[1], 0.3);
        mkTarget_[2] = makeup(wire_[0].shape, 0.12 * 1.5 * gTarget_[2], 0.33);
        for (int ch = 0; ch < 2; ++ch)
        {
            // Velvet: tilt tone, a lowpass sweeping 1.5k..16k.
            toneLp_[ch][0].set(1500.0f * std::pow(10.0f, d.tone[0] * 1.03f), srOs_);
            // Rust: pre highpass for a thinner fuzz, then a lowpass 900..9k.
            preHp_[ch][1].set(220.0f, srOs_);
            toneLp_[ch][1].set(900.0f * std::pow(10.0f, d.tone[1]), srOs_);
            // Wire: radio band centre 500..2800 Hz.
            band_[ch].set(500.0f * std::pow(5.6f, d.tone[2]), 0.9f, srOs_);
            toneLp_[ch][2].set(4500.0f, srOs_);
            for (int s = 0; s < 3; ++s) dc_[ch][s].set(12.0f, srOs_);
        }
        mixTarget_ = clamp(d.mix, 0.0f, 1.0f);
    }

    // In place on one stereo frame (base rate). Always runs, so the section's
    // (tiny, allpass-like) phase never jumps when a stage switches on or off.
    void process(float& l, float& r)
    {
        for (int s = 0; s < 3; ++s)
        {
            wSm_[s] += smooth_ * (wTarget_[s] - wSm_[s]);
            gSm_[s] += smooth_ * (gTarget_[s] - gSm_[s]);
            mkSm_[s] += smooth_ * (mkTarget_[s] - mkSm_[s]);
        }
        mixSm_ += smooth_ * (mixTarget_ - mixSm_);
        // A Route change dips the drive to dry for ~8 ms, switches, and comes back:
        // the topology never jumps under a sounding signal.
        if (route_ != set_.route) { duck_ -= duckStep_; if (duck_ <= 0.0f) { duck_ = 0.0f; route_ = set_.route; } }
        else if (duck_ < 1.0f) duck_ = std::min(1.0f, duck_ + duckStep_);
        const float wet = mixSm_ * duck_;
        const bool active = wet > 1e-5f && (wSm_[0] + wSm_[1] + wSm_[2]) > 1e-5f;

        float* io[2] = {&l, &r};
        for (int ch = 0; ch < 2; ++ch)
        {
            const float x = *io[ch];
            const float a = std::fabs(x);
            gateEnv_[ch] += (a > gateEnv_[ch] ? gateAtk_ : gateRel_) * (a - gateEnv_[ch]);
            gate_[ch] = clamp((gateEnv_[ch] - 0.002f) * 300.0f, 0.0f, 1.0f);

            float u[4];
            os_[ch].up(x, u);
            if (active)
                for (int k = 0; k < 4; ++k) u[k] += (chain(ch, u[k]) - u[k]) * wet;
            *io[ch] = os_[ch].down(u);
        }
    }

    // The same up/down filters with nothing in between: the dry signal the global
    // Mix blends against, so dry and wet line up to the sample and never comb.
    void alignDry(float& l, float& r)
    {
        float u[4];
        dryOs_[0].up(l, u); l = dryOs_[0].down(u);
        dryOs_[1].up(r, u); r = dryOs_[1].down(u);
    }

private:
    template <class Shape>
    static float makeup(const Shape& sh, double amp, double target)
    {
        double acc = 0.0;
        for (int i = 0; i < 32; ++i)
        {
            const double y = sh.f(amp * std::sin(6.283185307179586 * (i + 0.5) / 32.0)) - sh.f(0.0);
            acc += y * y;
        }
        const double rms = std::sqrt(acc / 32.0);
        return (float)clamp(target * 0.70710678 / std::max(1e-3, rms), 0.05, 8.0);
    }

    float stage(int ch, int s, float x)
    {
        const float g = gSm_[s];
        float y;
        switch (s)
        {
            case 0:   // Velvet: biased sigmoid (even harmonics), DC removed, tone lowpass
                y = vel_[ch].process(x * g);
                y = dc_[ch][0].hp(y);
                y = toneLp_[ch][0].lp(y);
                break;
            case 1:   // Rust: gated asymmetric fuzz
                y = rust_[ch].process(preHp_[ch][1].hp(x) * g);
                y = dc_[ch][1].hp(y) * gate_[ch];
                y = toneLp_[ch][1].lp(y);
                break;
            default:  // Wire: radio band, then fold / rectified fold
            {
                float lp, bp, hp; band_[ch].tick(x, lp, bp, hp);
                y = wire_[ch].process(bp * g * 1.5f);
                y = dc_[ch][2].hp(y);
                y = toneLp_[ch][2].lp(y);
                break;
            }
        }
        return y * mkSm_[s] * set_.level[s];
    }

    // One stage blended with its own input by its weight (0 = clean pass).
    float blendStage(int ch, int s, float x)
    {
        if (wSm_[s] < 1e-4f) return x;
        return x + (stage(ch, s, x) - x) * wSm_[s];
    }

    // Parallel sum of a set of stages; a stage that is off contributes nothing,
    // and with every stage off the clean input passes.
    float parallel(int ch, float x, int first)
    {
        float sum = 0.0f, w = 0.0f;
        for (int s = first; s < 3; ++s)
        {
            if (wSm_[s] < 1e-4f) continue;
            sum += stage(ch, s, x) * wSm_[s];
            w += wSm_[s];
        }
        const float n = std::max(1.0f, w);
        return sum / n + x * (1.0f - std::min(1.0f, w));
    }

    float chain(int ch, float x)
    {
        switch (route_)
        {
            case 1:  return parallel(ch, x, 0);
            case 2:  return parallel(ch, blendStage(ch, 0, x), 1);
            default: return blendStage(ch, 2, blendStage(ch, 1, blendStage(ch, 0, x)));
        }
    }

    float sr_ = 44100.0f, srOs_ = 176400.0f;
    DriveSettings set_;
    float gTarget_[3] = {1, 1, 1}, gSm_[3] = {1, 1, 1}, mkTarget_[3] = {1, 1, 1}, mkSm_[3] = {1, 1, 1};
    float wTarget_[3] = {0, 0, 0}, wSm_[3] = {0, 0, 0};
    float mixTarget_ = 0.0f, mixSm_ = 0.0f, smooth_ = 0.001f, duck_ = 1.0f, duckStep_ = 0.003f;
    int route_ = 0;
    Oversampler4x os_[2], dryOs_[2];
    OnePole toneLp_[2][3], preHp_[2][3], dc_[2][3];
    Svf band_[2];
    Adaa1<shapes::Velvet> vel_[2];
    Adaa1<shapes::Rust> rust_[2];
    Adaa1<shapes::Wire> wire_[2];
    float gateEnv_[2] = {0, 0}, gate_[2] = {0, 0}, gateAtk_ = 0.04f, gateRel_ = 0.0004f;
};

} // namespace kb
