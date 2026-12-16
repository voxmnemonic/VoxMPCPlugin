// Offline harness: includes the plugin source directly.
#include KB_SRC
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include <string>
#include <chrono>
#include <xmmintrin.h>
#include <pmmintrin.h>

static void writeWav(const char* path, const std::vector<float>& L, const std::vector<float>& R, int sr)
{
    FILE* f = fopen(path, "wb"); if (!f) return;
    int n = (int)L.size(); int data = n * 2 * 4;
    auto w32 = [&](uint32_t v) { fwrite(&v, 4, 1, f); }; auto w16 = [&](uint16_t v) { fwrite(&v, 2, 1, f); };
    fwrite("RIFF", 1, 4, f); w32(36 + data); fwrite("WAVEfmt ", 1, 8, f); w32(16); w16(3); w16(2); w32(sr); w32(sr * 8); w16(8); w16(32);
    fwrite("data", 1, 4, f); w32(data);
    for (int i = 0; i < n; ++i) { fwrite(&L[i], 4, 1, f); fwrite(&R[i], 4, 1, f); }
    fclose(f);
}
static std::vector<float> readRaw(const char* path)
{
    std::vector<float> v; FILE* f = fopen(path, "rb"); if (!f) return v;
    fseek(f, 0, SEEK_END); long n = ftell(f) / 4; fseek(f, 0, SEEK_SET); v.resize((size_t)n); fread(v.data(), 4, (size_t)n, f); fclose(f); return v;
}

int main(int argc, char** argv)
{
    _mm_setcsr(_mm_getcsr() | 0x8040);
    // usage: harness in.raw out.wav [idx=val ...]   (in.raw: mono float32 at 44100)
    if (argc < 3) { fprintf(stderr, "usage\n"); return 1; }
    const int sr = 44100;
    std::vector<float> in = readRaw(argv[1]);
    Katabasis k;
    if (getenv("KB_PROG")) k.setProgram(atoi(getenv("KB_PROG")));   // a built-in preset first, then any idx=val
    struct Ev { int at; int idx; float val; };
    std::vector<Ev> evs;
    for (int a = 3; a < argc; ++a)
    {
        int idx; float val, t;
        if (argv[a][0] == '@' && sscanf(argv[a], "@%f:P=%d", &t, &idx) == 2) evs.push_back({(int)(t * sr), -1 - idx, 0.0f});   // program change
        else if (argv[a][0] == '@' && sscanf(argv[a], "@%f:%d=%f", &t, &idx, &val) == 3) evs.push_back({(int)(t * sr), idx, val});
        else if (sscanf(argv[a], "%d=%f", &idx, &val) == 2) k.set(idx, val);
    }
    k.prepare(sr, 512);
    const int n = (int)in.size();
    std::vector<float> L(n), R(n);
    std::vector<float> bl(512), br(512);
    mpc::ProcessContext ctx;
    ctx.sampleRate = sr; ctx.numInputs = 2; ctx.numOutputs = 2; ctx.transport.bpm = 120.0;
    auto t0 = std::chrono::steady_clock::now();
    unsigned rs = 1;
    double worst = 0.0, worstAt = 0.0, sumRatio = 0.0; long blocks = 0;
    FILE* blockLog = getenv("KB_BLOCKLOG") ? fopen(getenv("KB_BLOCKLOG"), "w") : nullptr;   // per-block times
    const int fixedBlock = getenv("KB_BLOCK") ? atoi(getenv("KB_BLOCK")) : 0;   // e.g. 128 like the MPC
    for (int pos = 0; pos < n;)
    {
        rs = rs * 1103515245u + 12345u;
        int bs = fixedBlock > 0 ? fixedBlock : 32 + (int)((rs >> 16) % 481); if (bs > n - pos) bs = n - pos;
        bool progChange = false;
        for (auto& e : evs) if (e.at >= pos && e.at < pos + bs)
        {
            if (e.idx < 0) { k.setProgram(-1 - e.idx); progChange = true; }   // as the host: state load, then reset() before the next block
            else k.set(e.idx, e.val);
        }
        for (int i = 0; i < bs; ++i) { bl[i] = in[pos + i]; br[i] = in[pos + i]; }
        float* ins[2] = {bl.data(), br.data()};
        ctx.inputs = ins; ctx.outputs = ins; ctx.numFrames = bs;
        auto b0 = std::chrono::steady_clock::now();
        if (progChange) k.reset();   // what mpc_plugin.h does on the audio thread after a program/state load
        k.process(ctx);
        const double bt = std::chrono::duration<double>(std::chrono::steady_clock::now() - b0).count();
        const double ratio = bt / (bs / (double)sr);
        if (pos > sr / 2 && ratio > worst) { worst = ratio; worstAt = pos / (double)sr; }
        sumRatio += ratio; ++blocks;
        if (blockLog) fprintf(blockLog, "%d %d %.9f\n", pos, bs, bt);
        for (int i = 0; i < bs; ++i) { L[pos + i] = bl[i]; R[pos + i] = br[i]; }
        pos += bs;
    }
    auto t1 = std::chrono::steady_clock::now();
    double secs = std::chrono::duration<double>(t1 - t0).count();
    fprintf(stderr, "worst block: %.1f%% of its duration at %.2f s (mean %.2f%%)\n", 100.0 * worst, worstAt, 100.0 * sumRatio / (double)blocks);
    fprintf(stderr, "realtime factor: %.1fx  (%.2f%% of one core)\n", (n / (double)sr) / secs, 100.0 * secs / (n / (double)sr));
    if (blockLog) fclose(blockLog);
    writeWav(argv[2], L, R, sr);
    return 0;
}
