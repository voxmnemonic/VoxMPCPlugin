// Katabasis: the Crypt, a stereo algorithmic reverb with a Dark Tail.
//
//   in (stereo) -> predelay -> pre-EQ (120 Hz high pass, 10 kHz soft top)
//     -> DIFFUSER: 8 channels x 4 steps (delay, shuffle + polarity, Hadamard), the
//        multichannel diffuser described in Geraint Luff's "Let's Write a Reverb"
//        (Signalsmith Audio, 2021). It turns every syllable into a dense, smooth
//        cloud in ~60 ms, with no flutter or "boing".
//     -> BODY: 16-line feedback delay network (Hadamard feedback, Jot & Chaigne's
//        per-line shelving absorption filters, so lows and mids ring for the Decay
//        time and the top dies away faster above a corner set by Damping,
//        cubic-interpolated modulated lines for a lush, chorus-free shimmer)
//     -> DARK TAIL: a second, longer 16-line FDN fed from the body. It decays up to
//        2.5x slower and much darker, so the late sound sinks rather than hisses.
//        ABYSS feeds an octave-down shadow of the voice into it, and lets the tail's
//        own sound fall through the shifter again: each pass an octave lower and
//        darker, until it drops out of hearing (a literal descent).
//   Early: a little of the diffuser output goes straight out, for a sense of room.
//   Freeze: input muted, loops lossless.
//
// All original code (MIT). Algorithms from the public literature:
//   J.-M. Jot & A. Chaigne, "Digital delay networks for designing artificial
//   reverberators", AES 1991 (FDN + absorption filters, one-pole design);
//   G. Luff, "Let's Write a Reverb" (diffuser structure).
#pragma once
#include "kb_dsp.h"
#include <cmath>

namespace kb {

// ---------------------------------------------------------------------------
// Delay-line pitch shifter with three Hann-windowed taps (the windows sum to a
// constant, so the level never pumps). Used for the doubler voices and Abyss.
// ---------------------------------------------------------------------------
struct PitchShifter
{
    Line buf;
    float phase = 0.0f, window = 2000.0f, ratio = 1.0f, base = 64.0f;
    void prepare(int maxSamples) { buf.prepare(maxSamples); }
    void reset() { buf.reset(); phase = 0.0f; }
    float process(float x)
    {
        buf.write(x);
        phase = wrap01(phase + (1.0f - ratio) / window);
        float y = 0.0f;
        for (int k = 0; k < 3; ++k)
        {
            const float p = wrap01(phase + (float)k * (1.0f / 3.0f));
            const float w = 0.5f - 0.5f * mpc::dsp::fastSin01(wrap01(p + 0.25f));   // sin^2(pi p)
            y += w * buf.hermite(base + p * window);
        }
        return y * (2.0f / 3.0f);
    }
};

struct CryptSettings
{
    float size = 0.6f, decay = 3.5f, predelayMs = 30.0f, damp = 0.4f, dark = 0.3f, abyss = 0.0f, mod = 0.3f, width = 1.0f;
    bool  freeze = false;
    bool operator==(const CryptSettings& o) const
    {
        return size == o.size && decay == o.decay && predelayMs == o.predelayMs && damp == o.damp && dark == o.dark &&
               abyss == o.abyss && mod == o.mod && width == o.width && freeze == o.freeze;
    }
};

// ---------------------------------------------------------------------------
// 16-line FDN with per-line shelving absorption and modulated cubic reads.
// Absorption (after Jot): each line's loss is set from its own length, so the
// decay time is exact whatever the size; a first-order shelf gives the top end
// its own, shorter decay time above the damping corner.
// ---------------------------------------------------------------------------
class Fdn16
{
public:
    static constexpr int N = 16;
    void prepare(double sr, float minMs, float maxMs, uint32_t seed)
    {
        sr_ = (float)sr;
        mpc::dsp::Xorshift32 rng(seed);
        maxSize_ = 0;
        for (int i = 0; i < N; ++i)
        {
            // Geometric spread, jittered, so no two lines share a common period.
            const float t = ((float)i + 0.5f + 0.35f * rng.nextBipolar()) / (float)N;
            baseMs_[i] = minMs * std::pow(maxMs / minMs, t);
            line_[i].prepare((int)((baseMs_[i] * kMaxScale + 8.0f) * 0.001f * sr_) + 8);
            maxSize_ = std::max(maxSize_, line_[i].size());
            modOffset_[i] = rng.nextFloat();
            modSpread_[i] = 0.6f + 0.8f * rng.nextFloat();
        }
        reset();
    }
    void reset()
    {
        for (int i = 0; i < N; ++i) line_[i].reset();
        clearSmall();
        primed_ = false; primedMod_ = false;
    }
    // Small state only (filters, LFO phases): cheap, safe on the audio thread.
    void clearSmall() { for (int i = 0; i < N; ++i) { s_[i] = 0.0f; modPhase_[i] = modOffset_[i]; } }
    // Idle wipe: let n samples of silence pass through every line (bounded work).
    void zeroAdvance(int n) { for (int i = 0; i < N; ++i) line_[i].zeroAdvance(n); }
    int maxSize() const { return maxSize_; }

    // scale: line length multiplier (0.4..1.5); t60: seconds below the corner;
    // hfRatio: top-end T60 / t60; cornerHz: where the shelf turns over.
    // drain: the network is not heard; empty it fast (-12 dB a pass) so it can go idle.
    void setup(float scale, float t60, float hfRatio, float cornerHz, float modMs, float modRate, bool freeze, bool drain = false)
    {
        scale = clamp(scale, 0.2f, kMaxScale);
        const float r = clamp(hfRatio, 0.02f, 1.0f);
        const float w = std::tan(kPi * clamp(cornerHz, 50.0f, 0.45f * sr_) / sr_);
        shelfG_ = w / (1.0f + w);
        for (int i = 0; i < N; ++i)
        {
            lenT_[i] = baseMs_[i] * 0.001f * sr_ * scale;
            if (drain)       { gLoT_[i] = gHiT_[i] = 0.25f; continue; }
            if (freeze)      { gLoT_[i] = gHiT_[i] = 1.0f; continue; }
            const float sec = lenT_[i] / sr_, t = std::max(0.05f, t60);
            gLoT_[i] = std::pow(10.0f, -3.0f * sec / t);
            gHiT_[i] = std::pow(10.0f, -3.0f * sec / (t * r));
        }
        if (!primed_)
        {
            for (int i = 0; i < N; ++i) { len_[i] = lenT_[i]; gLo_[i] = gLoT_[i]; gHi_[i] = gHiT_[i]; }
            primed_ = true;
        }
        settle();
        // Frozen loops are lossless, so they must not move: a moving read adds a
        // little energy every pass. The depth glides to zero instead of jumping.
        modDepthT_ = (freeze || drain) ? 0.0f : std::max(0.0f, modMs) * 0.001f * sr_;
        if (!primedMod_) { modDepth_ = modDepthT_; primedMod_ = true; }
        for (int i = 0; i < N; i += 2) modInc_[i] = modRate * modSpread_[i] / sr_;
    }
    // Once a block: glides run only while something is still moving.
    void settle()
    {
        gliding_ = false; gainMoving_ = false;
        for (int i = 0; i < N; ++i)
        {
            if (std::fabs(lenT_[i] - len_[i]) > 0.01f) gliding_ = true; else len_[i] = lenT_[i];
            if (std::fabs(gLoT_[i] - gLo_[i]) > 1e-6f || std::fabs(gHiT_[i] - gHi_[i]) > 1e-6f) gainMoving_ = true;
            else { gLo_[i] = gLoT_[i]; gHi_[i] = gHiT_[i]; }
        }
    }
    // in[16]: what to add to each line; out[16]: the line outputs (after absorption).
    // Half the lines (the even ones) are modulated with cubic reads; the others are
    // fixed and read linearly (exact once Size has settled). Eight moving lines are
    // plenty to keep the tail from ringing metallic, at half the cost.
    void process(const float* in, float* out)
    {
        if (gliding_) for (int i = 0; i < N; ++i) len_[i] += 0.0002f * (lenT_[i] - len_[i]);   // Size moves: glide
        if (gainMoving_)
            for (int i = 0; i < N; ++i) { gLo_[i] += 0.002f * (gLoT_[i] - gLo_[i]); gHi_[i] += 0.002f * (gHiT_[i] - gHi_[i]); }
        modDepth_ += 0.0002f * (modDepthT_ - modDepth_);
        float v[N];
        for (int i = 0; i < N; ++i)
        {
            float x;
            if ((i & 1) == 0)
            {
                modPhase_[i] += modInc_[i];
                if (modPhase_[i] >= 1.0f) modPhase_[i] -= 1.0f;
                x = line_[i].hermite(len_[i] + modDepth_ * (1.0f + mpc::dsp::fastSin01(modPhase_[i])));
            }
            else x = line_[i].linear(len_[i]);
            // TPT one-pole split at the corner: lows keep gLo, highs get gHi.
            const float vv = shelfG_ * (x - s_[i]);
            const float lo = vv + s_[i];
            s_[i] = lo + vv;
            const float y = gLo_[i] * lo + gHi_[i] * (x - lo);
            v[i] = y;
            out[i] = y;
        }
        hadamard16(v);
        for (int i = 0; i < N; ++i) line_[i].write(clamp(v[i] + in[i], -8.0f, 8.0f));   // clamp: never in normal use
    }
private:
    static constexpr float kMaxScale = 1.6f;
    Line line_[N];
    float sr_ = 44100.0f, baseMs_[N] = {}, lenT_[N] = {}, len_[N] = {}, s_[N] = {}, shelfG_ = 0.3f;
    float gLo_[N] = {}, gHi_[N] = {}, gLoT_[N] = {}, gHiT_[N] = {};
    float modDepth_ = 0.0f, modDepthT_ = 0.0f, modPhase_[N] = {}, modOffset_[N] = {}, modSpread_[N] = {}, modInc_[N] = {};
    int maxSize_ = 0;
    bool primed_ = false, primedMod_ = false, gliding_ = false, gainMoving_ = false;
};

// ---------------------------------------------------------------------------
// The Crypt.
// ---------------------------------------------------------------------------
class Crypt
{
public:
    void prepare(double sr)
    {
        sr_ = (float)sr;
        body_.prepare(sr, 31.0f, 97.0f, 0xB0D1u);
        tail_.prepare(sr, 113.0f, 263.0f, 0x7A11u);
        for (int c = 0; c < 2; ++c) pre_[c].prepare((int)(sr * 0.26) + 16);

        // Diffuser: 4 steps, each range about twice the last. Every channel's delay
        // is drawn from its own slice of the range, so they are spread but not regular.
        mpc::dsp::Xorshift32 rng(0xD1FFu);
        static const float rangeMs[kSteps] = {5.3f, 10.9f, 19.7f, 33.1f};
        for (int s = 0; s < kSteps; ++s)
        {
            for (int c = 0; c < 8; ++c)
            {
                const float ms = 0.4f + rangeMs[s] * ((float)c + 0.15f + 0.7f * rng.nextFloat()) / 8.0f;
                diffLen_[s][c] = std::max(2, (int)(ms * 0.001f * sr_));
                diff_[s][c].prepare(diffLen_[s][c] + 4);
                flip_[s][c] = (rng.next() & 1u) ? -1.0f : 1.0f;
                perm_[s][c] = c;
            }
            for (int c = 7; c > 0; --c) { const int j = (int)(rng.next() % (uint32_t)(c + 1)); std::swap(perm_[s][c], perm_[s][j]); }
        }
        abyss_.prepare((int)(sr * 0.16) + 16);
        abyss_.ratio = 0.5f; abyss_.window = 0.07f * sr_; abyss_.base = 0.004f * sr_;
        for (int c = 0; c < 2; ++c) { hp1_[c].set(120.0f, sr_); hp2_[c].set(120.0f, sr_); lp_[c].set(10000.0f, sr_); }
        abyssHp_[0].set(70.0f, sr_); abyssHp_[1].set(70.0f, sr_); abyssLp_[0].set(1500.0f, sr_); abyssLp_[1].set(1500.0f, sr_);
        reset();
    }
    void reset()
    {
        body_.reset(); tail_.reset(); abyss_.reset();
        for (auto& f : abyssHp_) f.reset();
        for (auto& f : abyssLp_) f.reset();
        for (int c = 0; c < 2; ++c) { pre_[c].reset(); hp1_[c].reset(); hp2_[c].reset(); lp_[c].reset(); }
        for (auto& st : diff_) for (auto& l : st) l.reset();
        tailMono_ = 0.0f; tailEnergy_ = 0.0f; preSm_ = -1.0f; feedSm_ = feed_; quiet_ = 0; primedSet_ = false;
        abyssSm_ = 0.0f; abyssClean_ = true;
    }

    // --- Going idle without a reset on the audio thread -----------------------
    // drain: not heard any more; mute the input and empty the loops fast. Undoing it
    // is seamless (nothing was cleared). Once quiet, flush() wipes the lines a block
    // at a time (bounded work), and then the Crypt can sleep with clean buffers.
    void setDrain(bool d) { if (d != drain_) { drain_ = d; setup(set_, true); } }
    int quietSamples() const { return quiet_; }
    void clearSmall()
    {
        body_.clearSmall(); tail_.clearSmall();
        for (auto& f : abyssHp_) f.reset();
        for (auto& f : abyssLp_) f.reset();
        for (int c = 0; c < 2; ++c) { hp1_[c].reset(); hp2_[c].reset(); lp_[c].reset(); }
        tailMono_ = 0.0f; tailEnergy_ = 0.0f; quiet_ = 0;
    }
    void flush(int n)
    {
        body_.zeroAdvance(n); tail_.zeroAdvance(n); abyss_.buf.zeroAdvance(n);
        for (int c = 0; c < 2; ++c) pre_[c].zeroAdvance(n);
        for (auto& st : diff_) for (auto& l : st) l.zeroAdvance(n);
    }
    int flushLength() const { return std::max(std::max(body_.maxSize(), tail_.maxSize()), pre_[0].size()); }

    // Per block. The coefficient work (64 pow calls) is skipped when nothing changed.
    void setup(const CryptSettings& s, bool force = false)
    {
        if (!force && primedSet_ && s == set_) { body_.settle(); tail_.settle(); return; }
        primedSet_ = true;
        set_ = s;
        const float size = clamp(s.size, 0.0f, 1.0f), dark = clamp(s.dark, 0.0f, 1.0f), mod = clamp(s.mod, 0.0f, 1.0f);
        const float scale = 0.4f + 1.1f * size;
        // Damping: the corner falls 9 kHz -> 1.35 kHz and the top end's decay
        // shortens to 1/2 .. 1/10 of the Decay time.
        const float damp = clamp(s.damp, 0.0f, 1.0f);
        const float corner = 9000.0f * std::pow(0.15f, damp);
        const float ratio = 0.5f - 0.4f * damp;
        body_.setup(scale, s.decay, ratio, corner, 0.15f + 0.9f * mod, 0.25f + 0.9f * mod, s.freeze, drain_);
        // The Dark Tail rings longer and much darker: its corner drops toward 300 Hz.
        tail_.setup(scale, s.decay * (1.0f + 1.5f * dark), ratio * (1.0f - 0.7f * dark),
                    std::max(300.0f, corner * (1.0f - 0.85f * dark)), 0.4f + 2.6f * mod, 0.08f + 0.35f * mod, s.freeze, drain_);
        preT_ = std::max(2.0f, s.predelayMs * 0.001f * sr_);
        if (preSm_ < 0.0f) preSm_ = preT_;
        width_ = clamp(s.width, 0.0f, 1.0f);
        inGain_ = (s.freeze || drain_) ? 0.0f : 1.0f;
        // Frozen: the body stops feeding the tail, or the lossless tail would fill up forever.
        feed_ = s.freeze ? 0.0f : 0.2f + 0.45f * dark;
        bodyLevel_ = 1.0f - 0.45f * dark;
        tailLevel_ = 0.3f + 1.25f * dark;
        abyssIn_ = drain_ ? 0.0f : clamp(s.abyss, 0.0f, 1.0f);
        abyssFb_ = s.freeze ? 0.0f : 0.5f * abyssIn_;
        erLevel_ = 0.22f * (1.0f - 0.6f * dark);
    }
    void process(float inL, float inR, float& outL, float& outR)
    {
        inGainSm_ += 0.001f * (inGain_ - inGainSm_);
        preSm_ += 0.0005f * (preT_ - preSm_);
        feedSm_ += 0.001f * (feed_ - feedSm_);
        float x[2] = {inL * inGainSm_, inR * inGainSm_};
        for (int c = 0; c < 2; ++c)
        {
            pre_[c].write(x[c]);
            float y = pre_[c].hermite(preSm_ + (float)c * 7.0f);
            y = hp2_[c].hp(hp1_[c].hp(y));
            x[c] = lp_[c].lp(y);
        }

        // Diffuser.
        float d[8];
        for (int c = 0; c < 8; ++c) d[c] = x[c & 1] * 0.5f;
        for (int s = 0; s < kSteps; ++s)
        {
            float t[8];
            for (int c = 0; c < 8; ++c) { diff_[s][c].write(d[c]); t[c] = diff_[s][c].tap(diffLen_[s][c]); }
            for (int c = 0; c < 8; ++c) d[c] = t[perm_[s][c]] * flip_[s][c];
            hadamard8(d);
        }

        // Body.
        float inB[16], outB[16];
        for (int i = 0; i < 16; ++i) inB[i] = d[i & 7] * (i < 8 ? 0.7071f : -0.7071f);
        body_.process(inB, outB);

        // Abyss: octave-down shadow of the voice plus the tail falling through again.
        // Abyss fades in and out (~20 ms); its shifter only runs while it is heard and is
        // wiped (32 KB) once it is off, so turning it back on never replays old sound.
        float shadow = 0.0f;
        abyssSm_ += 0.001f * (abyssIn_ - abyssSm_);
        if (abyssSm_ > 1e-4f || abyssIn_ > 0.0f)
        {
            abyssClean_ = false;
            float a = abyss_.process(0.5f * (x[0] + x[1]) + abyssFb_ * tailMono_);
            a = abyssHp_[1].hp(abyssHp_[0].hp(a));
            a = abyssLp_[1].lp(abyssLp_[0].lp(a));
            shadow = mpc::dsp::fastTanh(a * 1.5f) * 0.6667f * abyssSm_;
        }
        else if (!abyssClean_)
        {
            abyss_.reset(); for (auto& f : abyssHp_) f.reset(); for (auto& f : abyssLp_) f.reset();
            abyssClean_ = true; abyssSm_ = 0.0f;
        }

        // Dark Tail.
        float inT[16], outT[16];
        for (int i = 0; i < 16; ++i) inT[i] = outB[(i * 5 + 3) & 15] * feedSm_ + shadow * ((i & 1) ? 0.35f : -0.35f);
        tail_.process(inT, outT);

        // Out: two orthogonal sign patterns (rows of a 16x16 Hadamard) for L and R.
        float l = 0.0f, r = 0.0f, tm = 0.0f;
        for (int i = 0; i < 16; ++i)
        {
            const float v = outB[i] * bodyLevel_ + outT[i] * tailLevel_;
            l += (kRowL >> i & 1u) ? -v : v;
            r += (kRowR >> i & 1u) ? -v : v;
            tm += (i & 1) ? -outT[i] : outT[i];
        }
        float erL = 0.0f, erR = 0.0f;
        for (int c = 0; c < 8; c += 2) { erL += d[c] * ((c & 2) ? -1.0f : 1.0f); erR += d[c + 1] * ((c & 4) ? -1.0f : 1.0f); }
        l = l * 0.25f + erL * erLevel_;
        r = r * 0.25f + erR * erLevel_;
        tailMono_ = tm * 0.25f;
        tailEnergy_ += 0.0005f * (std::fabs(outT[0]) + std::fabs(outT[1]) - tailEnergy_);
        const float m = 0.5f * (l + r), sd = 0.5f * (l - r) * width_;
        outL = m + sd; outR = m - sd;
        quiet_ = (std::fabs(outL) + std::fabs(outR) < 2e-5f) ? quiet_ + 1 : 0;   // -100 dB
    }
    float tailLevel() const { return tailEnergy_; }
private:
    static constexpr int kSteps = 4;
    // Bit i set = channel i negated. Rows 0x5555-style patterns are orthogonal.
    static constexpr uint32_t kRowL = 0x3C3Cu;   // Hadamard-like row
    static constexpr uint32_t kRowR = 0x5A5Au;
    Fdn16 body_, tail_;
    Line pre_[2], diff_[kSteps][8];
    int diffLen_[kSteps][8] = {}, perm_[kSteps][8] = {};
    float flip_[kSteps][8] = {};
    PitchShifter abyss_;
    OnePole hp1_[2], hp2_[2], lp_[2], abyssHp_[2], abyssLp_[2];
    CryptSettings set_;
    float sr_ = 44100.0f, preT_ = 1000.0f, preSm_ = -1.0f, width_ = 1.0f, inGain_ = 1.0f, inGainSm_ = 1.0f;
    float feed_ = 0.3f, feedSm_ = 0.3f, bodyLevel_ = 1.0f, tailLevel_ = 0.5f, abyssIn_ = 0.0f, abyssFb_ = 0.0f, erLevel_ = 0.2f;
    float tailMono_ = 0.0f, tailEnergy_ = 0.0f, abyssSm_ = 0.0f;
    int quiet_ = 0;
    bool drain_ = false, abyssClean_ = true, primedSet_ = false;
};

} // namespace kb
