// Katabasis - AUTO PAN: an LFO that swings the whole output (dry voice and
// every return) between the left and right speakers.
//
// Shapes: Sine, Triangle, Square, Random (a smooth glide to a new random
// place every cycle). Phase 0 is hard left and phase 0.5 hard right for every
// shape, so Pan Phase means the same thing whatever the shape.
//
// Rate is free (Hz) or locked to the MPC's tempo. When locked and the
// transport is playing, the phase is taken from the song position, so the
// sweep lands on the same beat every time the sequence plays.
//
// The pan law keeps a mono voice at constant power: at the centre both sides
// pass unchanged; towards one side the far channel is folded into the near one
// (so a stereo reverb tail moves with the voice instead of half of it
// vanishing) and the result is scaled by 1/sqrt(1 + sin a).
//
// Realtime safe: no allocation, no locks.

#ifndef KB_PAN_H
#define KB_PAN_H

#include <cmath>
#include "kb_dsp.h"
#include <cstdint>

namespace kb {

class AutoPan
{
public:
    enum Shape { kOff = 0, kSine, kTriangle, kSquare, kRandom };

    void prepare(double sampleRate)
    {
        sr_ = (float)sampleRate;
        // ~4 ms one-pole on the pan position: takes the click out of Square
        // and out of a phase jump when the transport starts.
        posCoef_ = 1.0f - std::exp(-1.0f / (0.004f * sr_));
        depthCoef_ = 1.0f - std::exp(-1.0f / (0.015f * sr_));
        reset();
    }

    void reset()
    {
        phase_ = 0.0;
        pos_ = 0.0f;
        depth_ = 0.0f;
        lastCycle_ = 0;
        rndFrom_ = 0.0f;
        rndTo_ = nextRandom();
    }

    // Per block. hz: cycles per second (already worked out from sync if locked);
    // depth 0..1; phaseOffset 0..1 of a cycle.
    void setup(int shape, float hz, float depth, float phaseOffset)
    {
        shape_ = shape;
        inc_ = (double)hz / (double)sr_;
        depthTarget_ = shape == kOff ? 0.0f : depth;
        offset_ = phaseOffset;
    }

    // Lock to the song: call once per block with the cycle phase at the block's first sample.
    void lockTo(double songPhase)
    {
        // Keep the free-running cycle counter moving so Random picks a new place each cycle.
        if (songPhase < phase_ - 0.5) advanceCycle();
        phase_ = songPhase;
    }

    // Per sample: pans l/r in place.
    void process(float& l, float& r)
    {
        depth_ += depthCoef_ * (depthTarget_ - depth_);

        double ph = phase_ + (double)offset_;
        ph -= std::floor(ph);
        const float target = (shape_ == kOff ? 0.0f : wave((float)ph)) * depth_;
        pos_ += posCoef_ * (target - pos_);

        phase_ += inc_;
        if (phase_ >= 1.0) { phase_ -= 1.0; advanceCycle(); }

        if (std::fabs(pos_) < 1e-5f) return;
        const float a = std::fabs(pos_) * 1.5707963f;
        const float s = sinPoly(a), c = sinPoly(1.5707963f - a);
        const float g = 1.0f / std::sqrt(1.0f + s);
        if (pos_ < 0.0f) { const float nl = (l + r * s) * g; r = r * c * g; l = nl; }
        else             { const float nr = (r + l * s) * g; l = l * c * g; r = nr; }
    }

    float position() const { return pos_; }   // -1 (left) .. +1 (right), for the EYE

private:
    float wave(float ph)
    {
        switch (shape_)
        {
        case kSine:     return -cos2pi(ph);
        case kTriangle: return 1.0f - 4.0f * std::fabs(ph - 0.5f);
        case kSquare:   return ph < 0.5f ? -1.0f : 1.0f;
        case kRandom:
        {   // cosine glide from the last random place to the next over one cycle
            const float t = 0.5f - 0.5f * cos2pi(0.5f * (float)phase_);
            return rndFrom_ + (rndTo_ - rndFrom_) * t;
        }
        default: return 0.0f;
        }
    }
    void advanceCycle()
    {
        ++lastCycle_;
        rndFrom_ = rndTo_;
        rndTo_ = nextRandom();
    }
    float nextRandom()
    {
        seed_ = seed_ * 1664525u + 1013904223u;
        // Biased away from the middle so a random move is always worth hearing.
        const float u = (float)(seed_ >> 8) * (1.0f / 16777216.0f) * 2.0f - 1.0f;
        return u < 0.0f ? -0.35f + 0.65f * u : 0.35f + 0.65f * u;
    }

    float sr_ = 44100.0f;
    int shape_ = kOff;
    double phase_ = 0.0, inc_ = 0.0;
    float offset_ = 0.0f;
    float pos_ = 0.0f, posCoef_ = 0.01f;
    float depth_ = 0.0f, depthTarget_ = 0.0f, depthCoef_ = 0.001f;
    float rndFrom_ = 0.0f, rndTo_ = 0.0f;
    uint32_t seed_ = 0x4B415441u, lastCycle_ = 0;
};

} // namespace kb

#endif
