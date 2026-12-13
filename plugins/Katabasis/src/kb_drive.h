// Katabasis: the drive section. Three stages (Velvet, Rust, Fuzz) run inside one
// 4x oversampled domain (two polyphase IIR halfband stages, ~-100 dB images) with
// three routings. Every shaper is also antiderivative-antialiased (ADAA, first
// order), so even Rust and Fuzz at full gain stay clean of the
// inharmonic fizz that plain oversampling leaves behind. The dry voice is blended
// in the same domain so the anti-alias filters never comb against the clean path,
// and alignDry() gives the global Mix an identically filtered dry signal.
#pragma once
#include "kb_dsp.h"
#include "dsp/biquad.h"
#include <cmath>

namespace kb {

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

// Fuzz (0.5.0, replaces the Wire wavefolder): a two-stage silicon fuzz voiced for
// vocals. Stage A is a soft algebraic clipper u/sqrt(1+u^2) (rounded, never brittle),
// stage B the same curve slightly biased (a touch of even harmonics, like a
// mismatched pair). Each is ADAA'd on its own; between them a low-pass smooths what
// A made. (0.5.1: both curves have square-root antiderivatives; 0.5.0's log/exp
// ones cost ~20x more per sample on the MPC's in-order cores.)
struct FuzzA
{
    double f(double x) const { return x / std::sqrt(1.0 + x * x); }
    double F(double x) const { return std::sqrt(1.0 + x * x) - 1.0; }   // F(0) = 0
};
struct FuzzB
{
    double b = 0.12, sb = 0.12 / std::sqrt(1.0 + 0.0144);
    double f(double x) const { const double u = x + b; return u / std::sqrt(1.0 + u * u) - sb; }
    double F(double x) const { const double u = x + b; return std::sqrt(1.0 + u * u) - sb * x; }
};
// The two stages as one curve, for the make-up gain estimate only.
struct FuzzChain
{
    FuzzA a; FuzzB bq;
    double f(double x) const { return bq.f(2.5 * a.f(x)); }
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
        osStep_ = 1.0f / (0.01f * sr_);
        duckStep_ = 1.0f / (0.008f * sr_);
        reset();
    }
    void reset()
    {
        for (int ch = 0; ch < 2; ++ch)
        {
            os_[ch].reset(); dryOs_[ch].reset();
            for (int s = 0; s < 3; ++s) { toneLp_[ch][s].reset(); preHp_[ch][s].reset(); dc_[ch][s].reset(); }
            band_[ch].reset(); vel_[ch].reset(); rust_[ch].reset(); fuzzA_[ch].reset(); fuzzB_[ch].reset();
            gateEnv_[ch] = 0.0f;
        }
        for (int s = 0; s < 3; ++s) { wSm_[s] = wTarget_[s]; gSm_[s] = gTarget_[s]; mkSm_[s] = mkTarget_[s]; }
        mixSm_ = mixTarget_;
        route_ = set_.route; duck_ = 1.0f;
        osAmt_ = (mixTarget_ > 0.0f && (wTarget_[0] + wTarget_[1] + wTarget_[2]) > 0.0f) ? 1.0f : 0.0f;
        osIdle_ = dryIdle_ = false;   // states were just cleared
    }

    // Per block: targets and coefficients from the settings.
    void setup(const DriveSettings& d)
    {
        set_ = d;
        for (int s = 0; s < 3; ++s)
        {
            const float dr = clamp(d.drive[s], 0.0f, 1.0f);
            gTarget_[s] = 1.0f + dr * dr * (s == 1 ? 60.0f : s == 0 ? 30.0f : 90.0f);   // Fuzz goes furthest
            wTarget_[s] = d.on[s] ? clamp(dr * 6.0f, 0.0f, 1.0f) : 0.0f;
        }
        // Make-up: each stage's output RMS for a sine at a typical vocal peak
        // (measured through the stage's own curve, 32 points) is brought back to
        // the input's RMS, so turning a drive up changes the tone, not the level.
        // Fuzz is driven after a 150 Hz high-pass, which takes some energy out first.
        // (Recomputed only when a drive amount moved: it costs 32 curve evaluations.)
        if (gTarget_[0] != mkG_[0]) { mkTarget_[0] = makeup(vel_[0].shape, 0.25 * gTarget_[0], 0.3); mkG_[0] = gTarget_[0]; }
        if (gTarget_[1] != mkG_[1]) { mkTarget_[1] = makeup(rust_[0].shape, 0.25 * gTarget_[1], 0.3); mkG_[1] = gTarget_[1]; }
        if (gTarget_[2] != mkG_[2]) { mkTarget_[2] = makeup(shapes::FuzzChain(), 0.2 * gTarget_[2], 0.3); mkG_[2] = gTarget_[2]; }
        for (int ch = 0; ch < 2; ++ch)
        {
            // Velvet: tilt tone, a lowpass sweeping 1.5k..16k.
            toneLp_[ch][0].set(1500.0f * std::pow(10.0f, d.tone[0] * 1.03f), srOs_);
            // Rust: pre highpass for a thinner fuzz, then a lowpass 900..9k.
            preHp_[ch][1].set(220.0f, srOs_);
            toneLp_[ch][1].set(900.0f * std::pow(10.0f, d.tone[1]), srOs_);
            // Fuzz: 150 Hz high-pass in (no mud, no boom on plosives), a 5 kHz smoother
            // between the stages, and Tone as a low-pass 1.2k..9.5k after.
            preHp_[ch][2].set(150.0f, srOs_);
            band_[ch].set(5000.0f, 0.7f, srOs_);
            toneLp_[ch][2].set(1200.0f * std::pow(7.9f, d.tone[2]), srOs_);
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

        // With the whole drive off (Unsummoned, Drive Mix 0 or every stage off) the 4x
        // domain is skipped. Going in or out crossfades the direct and oversampled paths
        // over 10 ms, so the few samples of filter delay never step.
        const bool wanted = active || (mixTarget_ > 0.0f && (wTarget_[0] + wTarget_[1] + wTarget_[2]) > 0.0f);
        if (wanted) osAmt_ = std::min(1.0f, osAmt_ + osStep_);
        else        osAmt_ = std::max(0.0f, osAmt_ - osStep_);
        if (osAmt_ <= 0.0f) { osIdle_ = true; return; }
        if (osIdle_) { os_[0].reset(); os_[1].reset(); osIdle_ = false; }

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
            const float y = os_[ch].down(u);
            *io[ch] = osAmt_ >= 1.0f ? y : x + osAmt_ * (y - x);
        }
    }

    // The same up/down filters with nothing in between: the dry signal the global
    // Mix blends against, so dry and wet line up to the sample and never comb.
    // needed: false when the global Mix is fully wet (the dry is not heard), so the
    // dry filters can rest; they restart clean when Mix comes back down.
    void alignDry(float& l, float& r, bool needed)
    {
        float u[4];
        if (!needed || osAmt_ <= 0.0f)
        {   // voice is direct too (or no dry heard): raw dry lines up. Keep a short
            // history so the filters wake warm (a cold start ticks when Mix leaves 100 %).
            hist_[0][histPos_] = l; hist_[1][histPos_] = r; histPos_ = (histPos_ + 1) & (kHist - 1);
            dryIdle_ = true; return;
        }
        if (dryIdle_)
        {
            for (int ch = 0; ch < 2; ++ch)
            {
                dryOs_[ch].reset();
                for (int k = 0; k < kHist; ++k) { dryOs_[ch].up(hist_[ch][(histPos_ + k) & (kHist - 1)], u); dryOs_[ch].down(u); }
            }
            dryIdle_ = false;
        }
        dryOs_[0].up(l, u); const float yl = dryOs_[0].down(u);
        dryOs_[1].up(r, u); const float yr = dryOs_[1].down(u);
        l += osAmt_ * (yl - l); r += osAmt_ * (yr - r);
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
            default:  // Fuzz: high-pass, soft clip, smooth, biased tanh, gate, tone
            {
                y = fuzzA_[ch].process(preHp_[ch][2].hp(x) * g);
                float lp, bp, hp; band_[ch].tick(y, lp, bp, hp);
                y = fuzzB_[ch].process(2.5f * lp);
                y = dc_[ch][2].hp(y) * (0.35f + 0.65f * gate_[ch]);   // a softer gate than Rust: tails still sing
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
    float osAmt_ = 0.0f, osStep_ = 0.002f, mkG_[3] = {-1.0f, -1.0f, -1.0f};
    bool osIdle_ = true, dryIdle_ = true;
    static constexpr int kHist = 256;
    float hist_[2][kHist] = {};
    int histPos_ = 0;
    Oversampler4x os_[2], dryOs_[2];
    OnePole toneLp_[2][3], preHp_[2][3], dc_[2][3];
    Svf band_[2];
    Adaa1<shapes::Velvet> vel_[2];
    Adaa1<shapes::Rust> rust_[2];
    Adaa1<shapes::FuzzA> fuzzA_[2];
    Adaa1<shapes::FuzzB> fuzzB_[2];
    float gateEnv_[2] = {0, 0}, gate_[2] = {0, 0}, gateAtk_ = 0.04f, gateRel_ = 0.0004f;
};

} // namespace kb
