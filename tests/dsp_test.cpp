// dsp_test.cpp - Loopsy's engine, measured. Built and run by tools/run_tests.py (zig c++, -Werror).
//
// SPDX-License-Identifier: MIT

#include "loop_engine.h"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <memory>
#include <vector>

using namespace loopsy;

static int g_fail = 0;
#define CHECK(cond, ...) do { if (cond) { std::printf("PASS  "); std::printf(__VA_ARGS__); std::printf("\n"); } \
                              else { std::printf("FAIL  "); std::printf(__VA_ARGS__); std::printf("\n"); ++g_fail; } } while (0)

static const double SR = 48000.0;
static const int BLK = 128;

struct Rig
{
    std::unique_ptr<Engine> e{ new Engine() };
    Controls c;
    std::vector<float> outL, outR;
    Rig() { e->prepare(SR); c.onA = c.onB = false; }

    // feed `frames` of a generator (gen(i) -> sample) and keep the output
    template <class G> void run(int frames, G gen)
    {
        std::vector<float> il(BLK), ir(BLK), ol(BLK), orr(BLK);
        int done = 0;
        while (done < frames)
        {
            const int n = std::min(BLK, frames - done);
            for (int i = 0; i < n; ++i) { il[(size_t)i] = gen(done + i); ir[(size_t)i] = il[(size_t)i]; }
            e->process(il.data(), ir.data(), ol.data(), orr.data(), n, c);
            outL.insert(outL.end(), ol.begin(), ol.begin() + n);
            outR.insert(outR.end(), orr.begin(), orr.begin() + n);
            done += n;
        }
    }
    void silence(int frames) { run(frames, [](int) { return 0.0f; }); }
    void clear() { outL.clear(); outR.clear(); }
};

static float sine(double hz, int i, float a = 0.5f) { return a * (float)std::sin(2.0 * 3.14159265358979 * hz * i / SR); }

static double rms(const std::vector<float>& v, size_t a = 0, size_t b = 0)
{
    if (b == 0 || b > v.size()) b = v.size();
    double s = 0.0;
    for (size_t i = a; i < b; ++i) s += (double)v[i] * v[i];
    return b > a ? std::sqrt(s / (double)(b - a)) : 0.0;
}
// pitch by autocorrelation (60..1000 Hz), robust against grain overlaps
static double freqOf(const std::vector<float>& v, size_t a, size_t b)
{
    const size_t w = std::min<size_t>(8192, b - a - 1000);
    const int lo = (int)(SR / 1000.0), hi = (int)(SR / 60.0);
    double best = -1.0; int lag = 0;
    std::vector<double> c((size_t)hi + 2, 0.0);
    for (int k = lo; k <= hi + 1; ++k)
    {
        double s = 0.0, e0 = 0.0, e1 = 0.0;
        for (size_t i = a; i < a + w; ++i) { s += (double)v[i] * v[i + (size_t)k]; e0 += (double)v[i] * v[i]; e1 += (double)v[i + (size_t)k] * v[i + (size_t)k]; }
        c[(size_t)k] = s / std::sqrt(e0 * e1 + 1e-12);
    }
    for (int k = lo + 1; k <= hi; ++k)   // first strong peak
        if (c[(size_t)k] > c[(size_t)k - 1] && c[(size_t)k] >= c[(size_t)k + 1] && c[(size_t)k] > 0.6) { lag = k; best = c[(size_t)k]; break; }
    if (lag == 0) return 0.0;
    const double y0 = c[(size_t)lag - 1], y1 = best, y2 = c[(size_t)lag + 1];
    const double d = 0.5 * (y0 - y2) / (y0 - 2.0 * y1 + y2);
    return SR / ((double)lag + d);
}
static bool finite(const std::vector<float>& v, float lim)
{
    for (float x : v) if (!std::isfinite(x) || std::fabs(x) > lim) return false;
    return true;
}

int main()
{
    const int L = 48000;   // one second loops

    // 1. record, close, play back
    {
        Rig r;
        r.e->cmdRec(r.c);
        r.run(L, [](int i) { return sine(220.0, i); });
        r.e->cmdRec(r.c);
        r.clear();
        r.silence(L);
        double err = 0.0;
        for (int i = 1500; i < L; ++i) err = std::max(err, (double)std::fabs(r.outL[(size_t)i] - sine(220.0, i)));   // after the 10 ms fade-in
        CHECK(r.e->status().length == L && r.e->status().state == kPlaying, "record: loop is %d frames and playing", r.e->status().length);
        CHECK(err < 2e-4, "record -> play: loop matches what went in (max error %.6f, 16-bit memory)", err);

        // 2. overdub a second tone, undo, redo
        r.e->cmdRec(r.c);                                   // overdub
        r.run(L, [](int i) { return sine(330.0, i, 0.3f); });
        r.e->cmdRec(r.c);                                   // back to play
        r.clear(); r.silence(L);
        double e2 = 0.0;
        for (int i = 0; i < L; ++i) e2 = std::max(e2, (double)std::fabs(r.outL[(size_t)i] - sine(220.0, i) - sine(330.0, i, 0.3f)));
        CHECK(r.e->status().layers == 2 && e2 < 4e-4, "overdub: 2 layers, both tones play (max error %.6f)", e2);
        r.e->cmdUndo();
        r.clear(); r.silence(L);
        double e3 = 0.0;
        for (int i = 0; i < L; ++i) e3 = std::max(e3, (double)std::fabs(r.outL[(size_t)i] - sine(220.0, i)));
        CHECK(r.e->status().active == 1 && e3 < 2e-4, "undo: only the first layer plays (max error %.6f)", e3);
        r.e->cmdRedo();
        r.clear(); r.silence(L);
        double e4 = 0.0;
        for (int i = 0; i < L; ++i) e4 = std::max(e4, (double)std::fabs(r.outL[(size_t)i] - sine(220.0, i) - sine(330.0, i, 0.3f)));
        CHECK(r.e->status().active == 2 && e4 < 4e-4, "redo: the overdub is back (max error %.6f)", e4);
        // a new overdub after an undo erases the undone layer
        r.e->cmdUndo(); r.e->cmdRec(r.c); r.silence(1000); r.e->cmdRec(r.c);
        CHECK(r.e->status().layers == 2, "overdub after undo replaces the undone layer (%d layers)", r.e->status().layers);
    }

    // 3. REPEATS fades the loop while overdubbing, and only then
    {
        Rig r;
        r.e->cmdRec(r.c); r.run(L, [](int i) { return sine(300.0, i); }); r.e->cmdRec(r.c);
        r.c.repeats = 0.5f;
        r.e->cmdRec(r.c); r.silence(3 * L); r.e->cmdRec(r.c);
        r.clear(); r.silence(L);
        const double ratio = rms(r.outL) / (0.5 / std::sqrt(2.0));
        CHECK(std::fabs(ratio - 0.125) < 0.01, "repeats 50%%: three passes of overdub leave 0.5^3 = 0.125 (measured %.4f)", ratio);
        r.clear(); r.silence(2 * L);
        CHECK(std::fabs(rms(r.outL) / (0.5 / std::sqrt(2.0)) - 0.125) < 0.01, "repeats: playback alone never fades");
    }

    // 4. ADD prints a modifier: one-shot overdub at 2x speed turns a 200 Hz loop into 400 Hz
    {
        Rig r;
        r.e->cmdRec(r.c); r.run(L, [](int i) { return sine(200.0, i); }); r.e->cmdRec(r.c);
        r.c.mode = kAdd; r.c.repeats = 1.0f;
        r.c.onA = true; r.c.modA = kSmoothSpeed; r.c.knobA = 1.0f;      // 2x
        r.silence(4000);                                                // let the tape-style speed settle
        r.e->cmdOneShot(r.c);
        r.silence(L + 200);
        const bool off = r.e->takeModsOffRequest();
        r.c.onA = false;
        r.clear(); r.silence(2 * L);
        const double f = freqOf(r.outL, (size_t)L / 2, (size_t)L * 3 / 2);
        CHECK(off && r.e->status().layers == 2, "ADD one-shot: one pass printed, then the modifiers are switched off");
        CHECK(std::fabs(f - 400.0) < 12.0, "ADD prints Smooth Speed 2x into the loop: 200 Hz became %.1f Hz", f);
    }

    // 5. Stretcher keeps the pitch, Pitcher moves it, Speed moves both
    {
        Rig r;
        r.e->cmdRec(r.c); r.run(L, [](int i) { return sine(200.0, i); }); r.e->cmdRec(r.c);
        r.c.onB = true; r.c.modB = kStretcher; r.c.knobB = 0.5f;        // 2x as fast
        r.clear(); r.silence(L);
        const double fs = freqOf(r.outL, 4000, (size_t)L);
        CHECK(std::fabs(fs - 200.0) < 4.0, "Stretcher 2x keeps the pitch (%.1f Hz)", fs);
        r.c.onB = false; r.c.onA = true; r.c.modA = kPitcher; r.c.knobA = 1.0f / 3.0f;   // +1 octave
        r.clear(); r.silence(L);
        const double fp = freqOf(r.outL, 6000, (size_t)L);
        CHECK(std::fabs(fp - 400.0) < 8.0, "Pitcher +12 st doubles the pitch (%.1f Hz)", fp);
        r.c.onA = true; r.c.modA = kSmoothSpeed; r.c.knobA = -0.25f;     // 0.5x
        r.clear(); r.silence(2 * L);
        const double fh = freqOf(r.outL, (size_t)L, (size_t)(2 * L));
        CHECK(std::fabs(fh - 100.0) < 6.0, "Smooth Speed half way to stop plays at half speed (%.1f Hz)", fh);
        r.c.knobA = 0.0f;
        r.clear(); r.silence(L);
        double err = 0.0;   // back at noon the play head locks to the record head again
        const int p0 = r.e->status().pos;
        r.clear(); r.silence(L);
        for (int i = 0; i < L; ++i) err = std::max(err, (double)std::fabs(r.outL[(size_t)i] - sine(200.0, (p0 + i) % L)));
        CHECK(err < 3e-4, "modifier back at noon: the play head is locked to the record head (max error %.6f)", err);
    }

    // 6. SAMP: one-shot sample player stops at the end
    {
        Rig r;
        r.c.mode = kSamp; r.c.sampleLoop = false;
        r.e->cmdRec(r.c); r.run(L / 2, [](int i) { return sine(250.0, i); }); r.e->cmdRec(r.c);
        r.silence(L / 2 + 500);
        CHECK(r.e->status().state == kStopped, "SAMP one-shot: playback stops at the end of the sample");
        r.e->cmdPlayStop(r.c);
        CHECK(r.e->status().state == kPlaying && r.e->status().pos == 0, "SAMP: the right footswitch retriggers from the start");
        r.e->cmdRec(r.c);
        CHECK(r.e->status().state == kRecording && r.e->status().layers == 1, "SAMP: a new recording replaces the sample");
    }

    // 7. Stability is silent without a loop, and makes hiss with one
    {
        Rig r;
        r.c.stability = 1.0f; r.c.noise = 1.0f;
        r.silence(L);
        CHECK(rms(r.outL) == 0.0, "Stability: no hiss while the looper is empty");
        r.e->cmdRec(r.c); r.silence(L); r.e->cmdRec(r.c);
        r.clear(); r.silence(L);
        CHECK(rms(r.outL) > 1e-4 && finite(r.outL, 2.0f), "Stability: a silent loop hisses (%.1f dBFS rms)", 20.0 * std::log10(rms(r.outL)));
    }

    // 8. many overdubs: eight layers kept, the rest merged, nothing lost
    {
        Rig r;
        r.e->cmdRec(r.c); r.run(L, [](int i) { return sine(110.0, i, 0.1f); }); r.e->cmdRec(r.c);
        int maxLayers = 0;
        for (int k = 0; k < 20; ++k)
        {
            r.e->cmdRec(r.c); r.run(L / 4, [k](int i) { return sine(200.0 + 37.0 * k, i, 0.02f); }); r.e->cmdRec(r.c);
            r.silence(L / 2);
            maxLayers = std::max(maxLayers, r.e->status().layers);
        }
        r.silence(2 * L);
        CHECK(r.e->status().layers <= kMaxLayers && maxLayers <= kMaxLayers + 1 && !r.e->status().merging,
              "21 layers recorded: %d kept (at most %d at once), the oldest merged", r.e->status().layers, maxLayers);
        CHECK(finite(r.outL, 4.0f), "merging: output stays finite and bounded");
    }

    // 9. memory pressure: a 30 s loop and full-length overdubs
    {
        Rig r;
        const int LL = 30 * 48000;
        r.e->cmdRec(r.c); r.run(LL, [](int i) { return sine(150.0, i, 0.2f); }); r.e->cmdRec(r.c);
        for (int k = 0; k < 6; ++k) { r.e->cmdRec(r.c); r.run(LL, [k](int i) { return sine(300.0 + 50 * k, i, 0.05f); }); r.e->cmdRec(r.c); r.clear(); }
        r.silence(4 * 48000);
        const Status s = r.e->status();
        CHECK(s.length == LL && s.layers >= 2 && r.e->freePages() >= 0 && finite(r.outL, 4.0f),
              "30 s loop + 6 full overdubs: %d layers, %d free pages, memory full %s", s.layers, r.e->freePages(), s.memFull ? "yes" : "no");
    }

    // 10. every modifier at every setting, in NORM and ADD
    {
        bool ok = true;
        for (int m = 0; m < kNumMods; ++m)
            for (int mode = 0; mode < 2; ++mode)
            {
                Rig r;
                r.c.mode = mode;
                r.e->cmdRec(r.c); r.run(L / 2, [](int i) { return sine(180.0, i) + 0.2f * sine(1300.0, i); }); r.e->cmdRec(r.c);
                const bool chB = m >= kSteppedSpeed && m <= kFilter ? true : (m >= kStretcher);
                (chB ? r.c.onB : r.c.onA) = true; (chB ? r.c.modB : r.c.modA) = m;
                r.c.stability = 0.6f;
                r.e->cmdRec(r.c);
                for (int step = 0; step <= 20; ++step)
                {
                    (chB ? r.c.knobB : r.c.knobA) = -1.0f + step * 0.1f;
                    r.run(L / 8, [](int i) { return 0.2f * sine(440.0, i); });
                }
                r.e->cmdRec(r.c);
                r.silence(L);
                if (!finite(r.outL, 8.0f) || !finite(r.outR, 8.0f)) { ok = false; std::printf("      modifier %s mode %d misbehaved\n", kModName[m], mode); }
            }
        CHECK(ok, "all 12 modifiers swept CCW -> CW while overdubbing, NORM and ADD: finite and bounded");
    }

    // 11. BENT down = the stock pedal, bit for bit
    {
        Rig a, b;
        b.c.bXtal = b.c.bRot = b.c.bAddr = b.c.bSkip = b.c.bGhost = b.c.bHowl = 1.0f; b.c.bRam = 2;   // bend stays false
        for (Rig* r : { &a, &b })
        {
            r->c.stability = 0.4f; r->c.onA = r->c.onB = true; r->c.modA = kDropper; r->c.knobA = -0.6f; r->c.modB = kScrambler; r->c.knobB = 0.7f;
            r->e->cmdRec(r->c); r->run(L, [](int i) { return sine(210.0, i); }); r->e->cmdRec(r->c);
            r->e->cmdRec(r->c); r->run(L, [](int i) { return sine(320.0, i, 0.2f); }); r->e->cmdRec(r->c);
            r->e->cmdUndo(); r->silence(L);
        }
        const bool same = a.outL.size() == b.outL.size() &&
                          std::memcmp(a.outL.data(), b.outL.data(), a.outL.size() * sizeof(float)) == 0 &&
                          std::memcmp(a.outR.data(), b.outR.data(), a.outR.size() * sizeof(float)) == 0;
        CHECK(same, "BEND down: bend knobs at maximum change nothing (bit-identical output)");
        // and with the bend up, every bend does something
        Rig c;
        c.c.bend = true; c.c.bXtal = c.c.bRot = c.c.bAddr = c.c.bSkip = c.c.bGhost = c.c.bHowl = 0.7f; c.c.bRam = 1;
        c.e->cmdRec(c.c); c.run(L, [](int i) { return sine(210.0, i); }); c.e->cmdRec(c.c);
        c.e->cmdRec(c.c); c.run(L, [](int i) { return sine(320.0, i, 0.2f); }); c.e->cmdRec(c.c);
        c.e->cmdUndo(); c.silence(4 * L);
        CHECK(finite(c.outL, 4.0f) && c.outL.size() == a.outL.size() + 3 * (size_t)L, "BEND up, every bend at 70%%: finite and bounded");
    }

    // 12. fuzz: random commands and controls for two minutes of audio
    {
        Rig r;
        Rng q; q.seed(1234);
        bool ok = true;
        for (int k = 0; k < 600; ++k)
        {
            const int cmd = (int)(q.next() % 9u);
            switch (cmd)
            {
                case 0: r.e->cmdRec(r.c); break;
                case 1: r.e->cmdPlayStop(r.c); break;
                case 2: r.e->cmdOneShot(r.c); break;
                case 3: r.e->cmdUndo(); break;
                case 4: r.e->cmdRedo(); break;
                case 5: if (q.uni() < 0.1f) r.e->cmdErase(); break;
                case 6: r.e->setActive((int)(q.next() % 10u)); break;
                default: break;
            }
            r.c.mode = (int)(q.next() % 3u);
            r.c.onA = q.uni() < 0.6f; r.c.onB = q.uni() < 0.6f;
            r.c.modA = modFor(false, q.uni() < 0.5f, (int)(q.next() % 3u));
            r.c.modB = modFor(true, q.uni() < 0.5f, (int)(q.next() % 3u));
            r.c.knobA = q.bi(); r.c.knobB = q.bi(); r.c.repeats = q.uni(); r.c.stability = q.uni();
            r.c.volume = 2.0f * q.uni(); r.c.sampleLoop = q.uni() < 0.5f; r.c.playDub = q.uni() < 0.3f;
            r.c.bend = q.uni() < 0.3f; r.c.bXtal = q.uni(); r.c.bRot = q.uni(); r.c.bAddr = q.uni(); r.c.bSkip = q.uni();
            r.c.bGhost = q.uni(); r.c.bHowl = q.uni(); r.c.bRam = (int)(q.next() % 3u);
            r.run(9600, [&q](int i) { return sine(100.0 + 50.0 * (i % 7), i, 0.4f) + 0.05f * q.bi(); });
            if (!finite(r.outL, 16.0f) || !finite(r.outR, 16.0f)) { ok = false; std::printf("      fuzz step %d went bad\n", k); break; }
            r.clear();
        }
        CHECK(ok, "fuzz: 600 random commands and settings over 2 minutes of audio, output finite and bounded");
    }

    // 13. CPU: eight layers, Pitcher + Filter, Stability, 60 s of audio
    {
        Rig r;
        r.e->cmdRec(r.c); r.run(4 * L, [](int i) { return sine(150.0, i, 0.2f); }); r.e->cmdRec(r.c);
        for (int k = 0; k < 7; ++k) { r.e->cmdRec(r.c); r.run(4 * L, [k](int i) { return sine(200.0 + 30 * k, i, 0.05f); }); r.e->cmdRec(r.c); }
        r.c.onA = r.c.onB = true; r.c.modA = kPitcher; r.c.knobA = 0.3f; r.c.modB = kFilter; r.c.knobB = -0.4f; r.c.stability = 0.5f;
        r.clear();
        const auto t0 = std::chrono::steady_clock::now();
        r.run(60 * 48000, [](int i) { return sine(300.0, i, 0.1f); });
        const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        std::printf("INFO  CPU: 60 s of audio (8 layers, Pitcher, Filter, Stability) in %.2f s = %.0fx real time on this PC\n", sec, 60.0 / sec);
        CHECK(60.0 / sec > 20.0, "CPU: comfortably faster than real time");
    }

    std::printf("\n%s (%d failure%s)\n", g_fail ? "FAILED" : "ALL PASSED", g_fail, g_fail == 1 ? "" : "s");
    return g_fail ? 1 : 0;
}
