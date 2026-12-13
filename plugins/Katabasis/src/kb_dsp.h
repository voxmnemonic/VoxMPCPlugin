// Katabasis: shared DSP building blocks (all original code, MIT).
//
//   OnePole / Svf      TPT (zero-delay feedback) filters after Zavalishin, "The Art of VA Filter Design".
//   Line               power-of-two delay line with a 4-point Catmull-Rom (cubic Hermite) fractional read,
//                      so modulated delays keep their top end and don't add the zipper of linear reads.
//   Drift              smooth random modulation (smoothstep between random targets): an organic LFO.
//   Halfband / Oversampler4x
//                      polyphase IIR halfband filters (two allpass chains, the structure described by
//                      Valenzuela & Constantinides and used in Laurent de Soras' HIIR). Coefficients were
//                      designed offline for this plugin: stage A 12 coefficients, 0.035 transition band,
//                      ~-140 dB stopband; stage B 4 coefficients, 0.2 transition band, ~-100 dB.
//   Adaa1              first-order antiderivative antialiasing (Parker, Zavalishin, Le Bivic, DAFx 2016),
//                      evaluated in double precision.
//
// Everything allocates in prepare() only.
#pragma once
#include "mpc_plugin.h"
#include "dsp/math.h"
#include "dsp/noise.h"
#include <cmath>
#include <vector>
#include <algorithm>
#include <cstring>

namespace kb {

using mpc::clamp;
constexpr float kPi = 3.14159265358979f;

inline float wrap01(float p) { return p - std::floor(p); }

// Accurate, cheap sines (odd polynomial, error < 1e-5), for per-sample use where the
// parabolic fastSin01 is too rough (panning laws, audible LFO shapes).
inline float sinPoly(float x)   // x in [-pi/2, pi/2]
{
    const float x2 = x * x;
    return x * (1.0f + x2 * (-1.0f / 6.0f + x2 * (1.0f / 120.0f + x2 * (-1.0f / 5040.0f + x2 * (1.0f / 362880.0f)))));
}
inline float sin2pi(float ph)   // sin(2*pi*ph), any ph
{
    float x = ph - std::floor(ph);          // [0,1)
    if (x >= 0.5f) x -= 1.0f;               // [-0.5,0.5)
    if (x > 0.25f) x = 0.5f - x;
    else if (x < -0.25f) x = -0.5f - x;
    return sinPoly(6.28318531f * x);
}
inline float cos2pi(float ph) { return sin2pi(ph + 0.25f); }

// ---------------------------------------------------------------------------
// TPT one-pole: lowpass and highpass outputs.
// ---------------------------------------------------------------------------
struct OnePole
{
    float g = 0.5f, s = 0.0f;
    void set(float hz, float sr) { const float w = std::tan(kPi * clamp(hz, 5.0f, 0.45f * sr) / sr); g = w / (1.0f + w); }
    float lp(float x) { const float v = g * (x - s); const float y = v + s; s = y + v; return y; }
    float hp(float x) { return x - lp(x); }
    void reset() { s = 0.0f; }
};

// ---------------------------------------------------------------------------
// TPT state-variable filter (lowpass, bandpass, highpass at once).
// ---------------------------------------------------------------------------
struct Svf
{
    float g = 0.1f, k = 1.0f, ic1 = 0.0f, ic2 = 0.0f;
    void set(float hz, float q, float sr) { g = std::tan(kPi * clamp(hz, 20.0f, 0.45f * sr) / sr); k = 1.0f / q; }
    void tick(float x, float& lp, float& bp, float& hp)
    {
        const float a1 = 1.0f / (1.0f + g * (g + k)), a2 = g * a1, a3 = g * a2;
        const float v3 = x - ic2, v1 = a1 * ic1 + a2 * v3, v2 = ic2 + a2 * ic1 + a3 * v3;
        ic1 = 2.0f * v1 - ic1; ic2 = 2.0f * v2 - ic2;
        lp = v2; bp = v1; hp = x - k * v1 - v2;
    }
    void reset() { ic1 = ic2 = 0.0f; }
};

// ---------------------------------------------------------------------------
// Delay line with integer and cubic Hermite reads. Delay 1 = the newest sample.
// ---------------------------------------------------------------------------
class Line
{
public:
    void prepare(int maxDelay)
    {
        int size = 16;
        while (size < maxDelay + 4) size <<= 1;
        buf_.assign((size_t)size, 0.0f);
        mask_ = size - 1; max_ = maxDelay; w_ = 0;
    }
    void reset() { if (!buf_.empty()) std::memset(buf_.data(), 0, buf_.size() * sizeof(float)); w_ = 0; }
    void write(float x) { buf_[(size_t)w_] = x; w_ = (w_ + 1) & mask_; }
    float tap(int d) const { d = d < 1 ? 1 : (d > max_ ? max_ : d); return buf_[(size_t)((w_ - d) & mask_)]; }
    // Fractional read, d clamped to [2, max-2] so all four points exist.
    float hermite(float d) const
    {
        d = clamp(d, 2.0f, (float)(max_ - 2));
        const int i = (int)d;
        const float f = d - (float)i;
        const float xm1 = buf_[(size_t)((w_ - i + 1) & mask_)];
        const float x0  = buf_[(size_t)((w_ - i) & mask_)];
        const float x1  = buf_[(size_t)((w_ - i - 1) & mask_)];
        const float x2  = buf_[(size_t)((w_ - i - 2) & mask_)];
        const float c1 = 0.5f * (x1 - xm1);
        const float c2 = xm1 - 2.5f * x0 + 2.0f * x1 - 0.5f * x2;
        const float c3 = 0.5f * (x2 - xm1) + 1.5f * (x0 - x1);
        return ((c3 * f + c2) * f + c1) * f + x0;
    }
    // Linear read (cheap; exact on whole-sample delays). d clamped to [1, max-1].
    float linear(float d) const
    {
        d = clamp(d, 1.0f, (float)(max_ - 1));
        const int i = (int)d;
        const float f = d - (float)i;
        const float x0 = buf_[(size_t)((w_ - i) & mask_)];
        const float x1 = buf_[(size_t)((w_ - i - 1) & mask_)];
        return x0 + f * (x1 - x0);
    }
    // Write n zeros (time passes in silence). Bounded work: used to wipe an idle
    // effect a block at a time instead of clearing megabytes in one go.
    void zeroAdvance(int n)
    {
        if (buf_.empty()) return;
        const int size = mask_ + 1;
        n = n < size ? n : size;
        const int first = std::min(n, size - w_);
        std::memset(buf_.data() + w_, 0, (size_t)first * sizeof(float));
        if (n > first) std::memset(buf_.data(), 0, (size_t)(n - first) * sizeof(float));
        w_ = (w_ + n) & mask_;
    }
    int size() const { return mask_ + 1; }
    int maxDelay() const { return max_; }
private:
    std::vector<float> buf_;
    int mask_ = 0, max_ = 1, w_ = 0;
};

// ---------------------------------------------------------------------------
// Drift: smooth random motion in [-1, 1]. New target every 1/rate seconds
// (jittered), smoothstep in between so there are no corners.
// ---------------------------------------------------------------------------
struct Drift
{
    mpc::dsp::Xorshift32 rng;
    float from = 0.0f, to = 0.0f, phase = 0.0f, inc = 0.0001f, rateInc = 0.0001f;
    void seed(uint32_t s) { rng.reseed(s); from = rng.nextBipolar(); to = rng.nextBipolar(); phase = rng.nextFloat(); }
    void setRate(float hz, float sr) { rateInc = clamp(hz, 0.001f, 50.0f) / sr; if (inc <= 0.0f) inc = rateInc; }
    float next()
    {
        phase += inc;
        if (phase >= 1.0f)
        {
            phase -= 1.0f; from = to; to = rng.nextBipolar();
            inc = rateInc * (0.7f + 0.6f * rng.nextFloat());
        }
        const float t = phase * phase * (3.0f - 2.0f * phase);
        return from + (to - from) * t;
    }
};

// ---------------------------------------------------------------------------
// Polyphase IIR halfband filter, 2x up or down.
// ---------------------------------------------------------------------------
struct AllpassZ2   // y[n] = a*(x[n] - y[n-1]) + x[n-1], the z^-2 allpass run at the low rate
{
    float a = 0.0f, x1 = 0.0f, y1 = 0.0f;
    float operator()(float x) { const float y = a * (x - y1) + x1; x1 = x; y1 = y; return y; }
};

template <int N>
class Halfband
{
public:
    void init(const float* coefs)
    {
        for (int i = 0; i < N; ++i)
        {
            if (i & 1) p1_[i / 2].a = coefs[i];
            else       p0_[i / 2].a = coefs[i];
        }
        reset();
    }
    void reset()
    {
        for (auto& a : p0_) a.x1 = a.y1 = 0.0f;
        for (auto& a : p1_) a.x1 = a.y1 = 0.0f;
    }
    // One low-rate sample in, two high-rate samples out (unity gain).
    void up(float x, float& o0, float& o1)
    {
        float a = x, b = x;
        for (auto& s : p0_) a = s(a);
        for (auto& s : p1_) b = s(b);
        o0 = a; o1 = b;
    }
    // Two high-rate samples in (x0 earlier), one low-rate sample out.
    float down(float x0, float x1)
    {
        float a = x1, b = x0;
        for (auto& s : p0_) a = s(a);
        for (auto& s : p1_) b = s(b);
        return 0.5f * (a + b);
    }
private:
    AllpassZ2 p0_[(N + 1) / 2], p1_[N / 2];
};

namespace hb {
static const float kStageA[12] = {0.020502732684f, 0.078829758219f, 0.166468812319f, 0.272134319383f,
                                  0.384642520029f, 0.495028259810f, 0.597478932069f, 0.689273663714f,
                                  0.770184250197f, 0.841757809935f, 0.906739977446f, 0.968751651567f};
static const float kStageB[4]  = {0.049551035313f, 0.193570326347f, 0.426736688756f, 0.767070072813f};
}

// One channel of 4x oversampling: up() gives 4 samples, down() takes 4 back.
class Oversampler4x
{
public:
    void init() { upA_.init(hb::kStageA); dnA_.init(hb::kStageA); upB_.init(hb::kStageB); dnB_.init(hb::kStageB); }
    void reset() { upA_.reset(); dnA_.reset(); upB_.reset(); dnB_.reset(); }
    void up(float x, float* o4)
    {
        float a, b;
        upA_.up(x, a, b);            // 1x -> 2x
        upB_.up(a, o4[0], o4[1]);    // 2x -> 4x, one filter running over the 2x stream
        upB_.up(b, o4[2], o4[3]);
    }
    float down(const float* i4)
    {
        const float a = dnB_.down(i4[0], i4[1]);
        const float b = dnB_.down(i4[2], i4[3]);
        return dnA_.down(a, b);
    }
private:
    Halfband<12> upA_, dnA_;
    Halfband<4>  upB_, dnB_;
};

// ---------------------------------------------------------------------------
// First-order ADAA around a memoryless shaper. Shape supplies f(x) and F(x)
// (its antiderivative), both in double.
// ---------------------------------------------------------------------------
template <class Shape>
struct Adaa1
{
    Shape shape;
    double xp = 0.0, Fp = 0.0;
    void reset() { xp = 0.0; Fp = shape.F(0.0); }
    float process(float xf)
    {
        const double x = xf;
        const double F1 = shape.F(x);
        const double d = x - xp;
        double y;
        if (std::fabs(d) > 1.0e-5) y = (F1 - Fp) / d;
        else                       y = shape.f(0.5 * (x + xp));
        xp = x; Fp = F1;
        return (float)y;
    }
};

// Hadamard transforms (normalised, orthogonal) for 8 and 16 channels.
inline void hadamard8(float* x)
{
    for (int h = 1; h < 8; h <<= 1)
        for (int i = 0; i < 8; i += h << 1)
            for (int j = i; j < i + h; ++j) { const float a = x[j], b = x[j + h]; x[j] = a + b; x[j + h] = a - b; }
    for (int i = 0; i < 8; ++i) x[i] *= 0.35355339f;
}
inline void hadamard16(float* x)
{
    for (int h = 1; h < 16; h <<= 1)
        for (int i = 0; i < 16; i += h << 1)
            for (int j = i; j < i + h; ++j) { const float a = x[j], b = x[j + h]; x[j] = a + b; x[j + h] = a - b; }
    for (int i = 0; i < 16; ++i) x[i] *= 0.25f;
}

// Equal-power pan gains from a position in [-1,1], using the fast sine.
inline void panGains(float p, float& gl, float& gr)
{
    const float t = (clamp(p, -1.0f, 1.0f) + 1.0f) * 0.125f;   // 0..0.25 of a cycle
    gl = mpc::dsp::fastSin01(t + 0.25f);   // cos
    gr = mpc::dsp::fastSin01(t);           // sin
}

} // namespace kb

namespace kb {

// ---------------------------------------------------------------------------
// Life: run / drain / flush / sleep for an effect with big delay lines, so it never
// needs a reset (a multi-megabyte clear) on the audio thread when it comes back.
//   Run    in use.
//   Drain  not heard (its return is at 0): input muted, loops emptied fast; going
//          back to Run is seamless because nothing was cleared.
//   Flush  quiet (< -100 dB for 50 ms): lines wiped a block at a time (bounded work).
//   Sleep  clean and not processed at all (no CPU).
// E needs setDrain(bool), quietSamples(), clearSmall(), flush(n), flushLength().
// ---------------------------------------------------------------------------
struct Life
{
    enum State { kSleep, kRun, kDrain, kFlush };
    State st = kSleep;
    int flushed = 0;

    template <class E>
    void plan(E& e, bool wanted, int n, float sr, int flushRate = 1)
    {
        if (wanted)
        {
            if (st != kRun) { e.setDrain(false); st = kRun; }
            return;
        }
        if (st == kRun) { e.setDrain(true); st = kDrain; }
        if (st == kDrain && e.quietSamples() > (int)(0.05f * sr)) { e.clearSmall(); st = kFlush; flushed = 0; }
        if (st == kFlush)
        {
            e.flush(n * flushRate);
            flushed += n * flushRate;
            if (flushed >= e.flushLength()) st = kSleep;
        }
    }
    bool processing() const { return st == kRun || st == kDrain; }
    void slept() { st = kSleep; flushed = 0; }   // after a full reset(): buffers are clean
};

} // namespace kb
