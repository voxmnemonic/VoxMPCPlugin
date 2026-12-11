// Katabasis: the drive section. Three stages (Velvet, Rust, Wire) run inside one
// 2x oversampled domain with three routings, and the dry voice is blended in that
// same domain so the anti-alias filters never comb against the clean path.
#pragma once
#include "mpc_plugin.h"
#include "dsp/math.h"
#include "dsp/biquad.h"
#include <cmath>

namespace kb {

using mpc::clamp;

// Triangle wavefolder: |x| beyond 1 folds back; continuous for every x.
inline float fold(float x)
{
    float t = 0.25f * x + 0.25f;
    t -= std::floor(t);                      // 0..1
    return 4.0f * std::fabs(t - 0.5f) - 1.0f; // -1..1 triangle, fold(0)=0, fold(1)=1
}

// Simple TPT one-pole (lowpass and highpass outputs), coefficient set per block.
struct OnePole
{
    float g = 0.5f, s = 0.0f;
    void set(float hz, float sr) { const float w = std::tan(3.14159265f * clamp(hz, 5.0f, 0.45f * sr) / sr); g = w / (1.0f + w); }
    float lp(float x) { const float v = g * (x - s); const float y = v + s; s = y + v; return y; }
    float hp(float x) { return x - lp(x); }
    void reset() { s = 0.0f; }
};

// Chamberlin-free TPT state-variable bandpass, for the Wire stage's radio band.
struct Svf
{
    float g = 0.1f, k = 1.0f, ic1 = 0.0f, ic2 = 0.0f;
    void set(float hz, float q, float sr) { g = std::tan(3.14159265f * clamp(hz, 20.0f, 0.45f * sr) / sr); k = 1.0f / q; }
    void tick(float x, float& lp, float& bp, float& hp)
    {
        const float a1 = 1.0f / (1.0f + g * (g + k)), a2 = g * a1, a3 = g * a2;
        const float v3 = x - ic2, v1 = a1 * ic1 + a2 * v3, v2 = ic2 + a2 * ic1 + a3 * v3;
        ic1 = 2.0f * v1 - ic1; ic2 = 2.0f * v2 - ic2;
        lp = v2; bp = v1; hp = x - k * v1 - v2;
    }
    void reset() { ic1 = ic2 = 0.0f; }
};

// Settings the drive reads once per block (plain values).
struct DriveSettings
{
    int   route = 0;          // 0 series, 1 parallel, 2 split
    float mix = 0.5f;         // 0..1
    float drive[3] = {0, 0, 0}, tone[3] = {0.5f, 0.5f, 0.5f}, level[3] = {1, 1, 1};
};

class Drive
{
public:
    void prepare(double sr)
    {
        srOs_ = (float)sr * 2.0f;
        // 4th-order Butterworth lowpass at ~0.42 of the base rate, run at 2x, for up- and down-sampling.
        const float fc = 0.21f * srOs_;
        auto c1 = mpc::dsp::BiquadCoeffs::lowpass(srOs_, fc, 0.5412f);
        auto c2 = mpc::dsp::BiquadCoeffs::lowpass(srOs_, fc, 1.3066f);
        for (int ch = 0; ch < 2; ++ch) { up_[ch][0].setCoeffs(c1); up_[ch][1].setCoeffs(c2); dn_[ch][0].setCoeffs(c1); dn_[ch][1].setCoeffs(c2); }
        reset();
    }
    void reset()
    {
        for (int ch = 0; ch < 2; ++ch)
        {
            for (auto& b : up_[ch]) b.reset();
            for (auto& b : dn_[ch]) b.reset();
            for (int s = 0; s < 3; ++s) { toneLp_[ch][s].reset(); preHp_[ch][s].reset(); band_[ch].reset(); dc_[ch][s].reset(); }
            gateEnv_[ch] = 0.0f;
        }
        for (int s = 0; s < 3; ++s) { wSm_[s] = 0.0f; }
        mixSm_ = 0.0f;
    }

    // Per block: set coefficients from the settings.
    void setup(const DriveSettings& d)
    {
        set_ = d;
        for (int s = 0; s < 3; ++s)
        {
            const float dr = clamp(d.drive[s], 0.0f, 1.0f);
            gain_[s] = 1.0f + dr * dr * (s == 1 ? 60.0f : 30.0f);
            // Make-up so the stage stays near unity at speech level (~0.25 peak).
            makeup_[s] = 0.25f / std::max(0.05f, fastShape(s, 0.25f * gain_[s]));
            wTarget_[s] = clamp(dr * 6.0f, 0.0f, 1.0f);
        }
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
        anyActive_ = wTarget_[0] + wTarget_[1] + wTarget_[2] > 0.0f || wSm_[0] + wSm_[1] + wSm_[2] > 1e-4f;
    }

    // In place on one stereo frame.
    void process(float& l, float& r)
    {
        // Smooth stage weights and mix at the base rate.
        for (int s = 0; s < 3; ++s) wSm_[s] += 0.002f * (wTarget_[s] - wSm_[s]);
        mixSm_ += 0.002f * (mixTarget_ - mixSm_);
        if (!anyActive_ || mixSm_ < 1e-4f) return;   // the section is out: pass the voice untouched

        float* io[2] = {&l, &r};
        for (int ch = 0; ch < 2; ++ch)
        {
            const float x = *io[ch];
            float out = 0.0f;
            for (int k = 0; k < 2; ++k)   // two oversampled samples (zero-stuffed, gain 2)
            {
                float u = (k == 0) ? 2.0f * x : 0.0f;
                u = up_[ch][1].process(up_[ch][0].process(u));
                const float driven = chain(ch, u);
                float y = u + (driven - u) * mixSm_;
                y = dn_[ch][1].process(dn_[ch][0].process(y));
                if (k == 0) out = y;      // decimate: keep the first of each pair
            }
            *io[ch] = out;
        }
    }

private:
    static float fastShape(int stage, float x)
    {
        switch (stage)
        {
            case 0: return std::fabs(mpc::dsp::fastTanh(x + 0.2f) - mpc::dsp::fastTanh(0.2f));
            case 1: return std::fabs(x > 0.0f ? mpc::dsp::softClip(x * 1.6f) * 0.6f : mpc::dsp::fastTanh(x));
            default: return std::fabs(fold(x));
        }
    }

    float stage(int ch, int s, float x)
    {
        const float g = gain_[s];
        float y;
        switch (s)
        {
            case 0:   // Velvet: biased tanh (even harmonics), DC removed, tone lowpass
                y = mpc::dsp::fastTanh(x * g + 0.2f) - mpc::dsp::fastTanh(0.2f);
                y = dc_[ch][0].hp(y);
                y = toneLp_[ch][0].lp(y);
                break;
            case 1:   // Rust: gated asymmetric fuzz
            {
                const float a = std::fabs(x);
                gateEnv_[ch] += (a > gateEnv_[ch] ? 0.02f : 0.0004f) * (a - gateEnv_[ch]);
                const float gate = clamp((gateEnv_[ch] - 0.002f) * 300.0f, 0.0f, 1.0f);
                float v = preHp_[ch][1].hp(x) * g;
                v = v > 0.0f ? mpc::dsp::softClip(v * 1.6f) * 0.6f : mpc::dsp::fastTanh(v);
                y = dc_[ch][1].hp(v) * gate;
                y = toneLp_[ch][1].lp(y);
                break;
            }
            default:  // Wire: radio band, rectify + fold
            {
                float lp, bp, hp; band_[ch].tick(x, lp, bp, hp);
                const float v = bp * g * 1.5f;
                const float rect = std::fabs(v) * 1.2f - 0.3f;
                const float t = clamp(set_.drive[2], 0.0f, 1.0f);
                y = fold(v * 0.7f) * (1.0f - 0.5f * t) + mpc::dsp::softClip(rect) * 0.5f * t;
                y = dc_[ch][2].hp(y);
                y = toneLp_[ch][2].lp(y);
                break;
            }
        }
        return y * makeup_[s] * set_.level[s];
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
        switch (set_.route)
        {
            case 1:  return parallel(ch, x, 0);
            case 2:  return parallel(ch, blendStage(ch, 0, x), 1);
            default: return blendStage(ch, 2, blendStage(ch, 1, blendStage(ch, 0, x)));
        }
    }

    float srOs_ = 88200.0f;
    DriveSettings set_;
    float gain_[3] = {1, 1, 1}, makeup_[3] = {1, 1, 1}, wTarget_[3] = {0, 0, 0}, wSm_[3] = {0, 0, 0};
    float mixTarget_ = 0.0f, mixSm_ = 0.0f;
    bool  anyActive_ = false;
    mpc::dsp::Biquad up_[2][2], dn_[2][2];
    OnePole toneLp_[2][3], preHp_[2][3], dc_[2][3];
    Svf band_[2];
    float gateEnv_[2] = {0, 0};
};

} // namespace kb
