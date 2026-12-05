// loop_engine.h - Loopsy's looper engine: layered loop memory, a record head and a play head, twelve modifiers,
// Stability and the BENT circuit bends. No framework dependency (the DSP tests build it on its own).
//
// SPDX-License-Identifier: MIT
//
// SIGNAL FLOW (per frame)
//
//   input ──┬───────────────────────────────────────────────────────────── dry (DRY KILL removes it) ──┐
//           │                                                                                         (+)── out
//           │   loop memory ─ play head (speed / trimmer / scrambler / stutter / stretch / pitch) ─┐    │
//           │                                                                                    │    │
//           │        modifiers A then B (dropper, filter, swapper, stopper fade) ◄───────────────┘    │
//           │        └─► Stability (wow, flutter, tone, grit, hiss, drop-outs) ─► Volume ─────────────┘
//           │                                                                          │
//           └─► record head ──► NORM: layer = layer x Repeats + input     ADD: layer = what you hear x Repeats
//                                                                                        + input (it prints)
//
// MEMORY. The loop lives in 16-bit stereo pages of 4096 frames taken from one pool allocated in the constructor
// (kPoolPages pages, 20 MB). Every overdub is its own layer: the new material plus how much it faded everything below
// it (an "arc" of the loop faded one pass more than the rest). Playback sums the active layers, so LAYERS / undo /
// redo are instant and cost nothing. Eight layers are kept; when a ninth is made, or the pool runs low, the oldest two
// are merged into one "mega layer" a few pages per block (no spikes).
//
// HEADS. The record head always runs forward at real time. Time modifiers move only the play head; when none is
// active the play head is locked to the record head. Jumps are cross-faded over 4 ms.
//
// REALTIME. process() never allocates, locks or does I/O. Commands (rec, stop, undo...) are called between blocks
// on the audio thread by the plugin. Expensive maths (tan, pow, exp) runs at control rate (every 32 frames).

#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

namespace loopsy {

constexpr int kPageBits = 12;
constexpr int kPage = 1 << kPageBits;          // frames per page
constexpr int kMaxPages = 384;                 // longest loop: 1,572,864 frames (32.8 s at 48 kHz, 35.7 s at 44.1)
constexpr int kMaxFrames = kMaxPages * kPage;
constexpr int kPoolPages = 1280;               // 1280 x 16 KB = 20 MB, shared by every layer
constexpr int kMaxLayers = 8;                  // layers kept apart (undo depth); more are merged at the bottom
constexpr int kLayerSlots = 12;
constexpr float kScale = 16384.0f;             // int16 full scale = +-2.0 (6 dB of headroom)
constexpr float kInvScale = 1.0f / kScale;
constexpr int kCtl = 32;                       // control-rate period (frames)
constexpr int kXfade = 192;                    // play-head jump cross-fade (frames)
constexpr int kGrain = 2048;                   // Stretcher / Pitcher grain length
constexpr int kHowlLen = 4096;
constexpr float kPi = 3.14159265358979f;

enum State { kEmpty = 0, kRecording, kPlaying, kDubbing, kStopped };
enum Mode { kNorm = 0, kAdd, kSamp };
enum Mod
{
    kSmoothSpeed = 0, kDropper, kTrimmer,       // channel A, bank 1 (slots 1 2 3)
    kSteppedSpeed, kScrambler, kFilter,         // channel B, bank 1 (slots 4 5 6)
    kChromaSpeed, kPitcher, kStutter,           // channel A, alt bank (BANK A dip)
    kStretcher, kStopper, kSwapper,             // channel B, alt bank (BANK B dip)
    kNumMods
};
static const char* const kModName[kNumMods] = { "Smooth Speed", "Dropper", "Trimmer", "Stepped Speed", "Scrambler",
                                                "Filter", "Chromatic Speed", "Pitcher", "Stutter", "Stretcher",
                                                "Stopper", "Swapper" };
inline int modFor(bool chB, bool altBank, int slot)   // slot 0..2
{
    slot = slot < 0 ? 0 : (slot > 2 ? 2 : slot);
    return (chB ? 3 : 0) + (altBank ? 6 : 0) + slot;
}

// ------------------------------------------------------------------------------------------------------------------
// small helpers
// ------------------------------------------------------------------------------------------------------------------
struct Rng
{
    uint32_t s = 0x9E3779B9u;
    void seed(uint32_t v) { s = v ? v : 0x9E3779B9u; }
    uint32_t next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return s; }
    float uni() { return (float)(next() >> 8) * (1.0f / 16777216.0f); }         // 0..1
    float bi() { return uni() * 2.0f - 1.0f; }                                   // -1..1
};

inline uint32_t hash32(uint32_t x)
{
    x ^= x >> 16; x *= 0x7feb352dU; x ^= x >> 15; x *= 0x846ca68bU; x ^= x >> 16;
    return x;
}
inline float hashUni(uint32_t x) { return (float)(hash32(x) >> 8) * (1.0f / 16777216.0f); }

inline float clampf(float x, float lo, float hi) { return x < lo ? lo : (x > hi ? hi : x); }
inline float softSat(float x, float c) { return x / (1.0f + c * std::fabs(x)); }    // unity small-signal gain
inline int16_t toI16(float v)
{
    v *= kScale;
    if (v > 32767.0f) v = 32767.0f;
    if (v < -32768.0f) v = -32768.0f;
    return (int16_t)std::lrintf(v);
}
// sin(2 pi p) for p in [0,1): parabolic approximation (no transcendental per sample)
inline float fastSin01(float p)
{
    float x = p * 2.0f - 1.0f;                      // -1..1  ~ -pi..pi
    float y = 4.0f * x * (1.0f - std::fabs(x));     // ~ -sin
    y = 0.225f * (y * std::fabs(y) - y) + y;
    return -y;
}

// play-head speed of the three speed modifiers (k = knob, -1..1, noon 0)
inline float speedOf(int mod, float k)
{
    const float a = std::fabs(k);
    switch (mod)
    {
        case kSmoothSpeed:
            if (k >= 0.0f) return 1.0f + k;                            // noon 1x .. 2x
            return a < 0.5f ? 1.0f - 2.0f * a : -(a - 0.5f) * 2.0f;    // slows to a stop, then reverse to -1x
        case kSteppedSpeed:
        {
            static const float up[] = { 1.0f, 1.5f, 2.0f, 3.0f, 4.0f };                       // fifths and octaves
            static const float dn[] = { 1.0f, 0.6667f, 0.5f, 0.25f, -0.5f, -1.0f, -2.0f };
            if (k >= 0.0f) return up[(int)std::floor(a * 4.0f + 0.5f)];
            return dn[(int)std::floor(a * 6.0f + 0.5f)];
        }
        case kChromaSpeed:
            return std::pow(2.0f, std::floor(k * 12.0f + 0.5f) / 12.0f);  // semitones, +-1 octave
    }
    return 1.0f;
}

struct OnePole
{
    float z = 0.0f, a = 1.0f;
    void setHz(float hz, float sr) { a = 1.0f - std::exp(-2.0f * kPi * clampf(hz, 5.0f, 0.45f * sr) / sr); }
    float lp(float x) { z += a * (x - z); return z; }
    float hp(float x) { z += a * (x - z); return x - z; }
};

// Cytomic TPT state variable filter, one channel. Coefficients set at control rate.
struct Svf
{
    float ic1 = 0.0f, ic2 = 0.0f, a1 = 1.0f, a2 = 0.0f, a3 = 0.0f, k = 1.4f;
    void set(float hz, float q, float sr)
    {
        const float g = std::tan(kPi * clampf(hz, 10.0f, 0.45f * sr) / sr);
        k = 1.0f / q;
        a1 = 1.0f / (1.0f + g * (g + k)); a2 = g * a1; a3 = g * a2;
    }
    void run(float x, float& lp, float& hp)
    {
        const float v3 = x - ic2, v1 = a1 * ic1 + a2 * v3, v2 = ic2 + a2 * ic1 + a3 * v3;
        ic1 = 2.0f * v1 - ic1; ic2 = 2.0f * v2 - ic2;
        lp = v2; hp = x - k * v1 - v2;
    }
    void reset() { ic1 = ic2 = 0.0f; }
};

// ------------------------------------------------------------------------------------------------------------------
// memory
// ------------------------------------------------------------------------------------------------------------------
struct Pool
{
    std::vector<int16_t> mem;
    std::vector<int16_t> freeList;
    int freeTop = 0;

    void init() { mem.assign((size_t)kPoolPages * kPage * 2, 0); freeList.assign(kPoolPages, 0); clear(); }
    void clear() { for (int i = 0; i < kPoolPages; ++i) freeList[(size_t)i] = (int16_t)(kPoolPages - 1 - i); freeTop = kPoolPages; }
    int alloc()
    {
        if (freeTop <= 0) return -1;
        const int p = freeList[(size_t)--freeTop];
        std::memset(page(p), 0, sizeof(int16_t) * kPage * 2);
        return p;
    }
    void release(int p) { if (p >= 0 && freeTop < kPoolPages) freeList[(size_t)freeTop++] = (int16_t)p; }
    int16_t* page(int p) { return mem.data() + (size_t)p * kPage * 2; }
    const int16_t* page(int p) const { return mem.data() + (size_t)p * kPage * 2; }
};

struct Layer
{
    int16_t pg[kMaxPages];
    int32_t s = 0;          // arc start: where the overdub began
    int32_t rem = 0;        // arc length: frames past the last full pass
    float gIn = 1.0f;       // what this layer did to everything below it, inside the arc
    float gOut = 1.0f;      //                                            and elsewhere
    void clear() { std::fill(pg, pg + kMaxPages, (int16_t)-1); s = 0; rem = 0; gIn = gOut = 1.0f; }
};

// ------------------------------------------------------------------------------------------------------------------
// controls, set once per block by the plugin
// ------------------------------------------------------------------------------------------------------------------
struct Controls
{
    float volume = 1.0f;        // linear loop gain (VOLUME, noon = 1)
    float repeats = 1.0f;       // per-pass feedback while overdubbing (1 = infinite)
    float knobA = 0.0f, knobB = 0.0f;   // MOD A / MOD B, -1..1, noon = 0
    bool onA = false, onB = false;
    int modA = kSmoothSpeed, modB = kSteppedSpeed;
    float stability = 0.0f;     // 0..1
    float noise = 0.5f;         // Stability hiss level 0..1
    int mode = kNorm;
    bool dryKill = false, assist = true, sampleLoop = true, playDub = false;
    // BENT (all ignored while bend is false)
    bool bend = false;
    float bXtal = 0, bRot = 0, bAddr = 0, bSkip = 0, bGhost = 0, bHowl = 0;
    int bRam = 0;               // 0 = 16 bit, 1 = 12 bit, 2 = 8 bit
};

struct Status
{
    int state = kEmpty, layers = 0, active = 0, length = 0, pos = 0, passes = 0;
    bool memFull = false, merging = false, oneShot = false;
};

// ------------------------------------------------------------------------------------------------------------------
class Engine
{
public:
    Engine() { pool_.init(); for (auto& y : layers_) y.clear(); }

    void prepare(double sr)
    {
        sr_ = (float)(sr > 1000.0 ? sr : 48000.0);
        eraseAll();
        resetDsp();
    }
    // Clears the filters and smoothers, keeps the loop (programs and state loads must not erase it).
    void resetDsp()
    {
        for (auto& f : svf_) f.reset();
        for (auto& f : tone_) f.z = 0.0f;
        for (auto& f : hpf_) f.z = 0.0f;
        for (auto& f : hiss_) f.z = 0.0f;
        std::fill(howl_.begin(), howl_.end(), 0.0f);
        howlPos_ = 0;
        ctlCount_ = 0;
        xfLeft_ = 0;
        grainsOn_ = false;
        playGain_ = (state_ == kPlaying || state_ == kDubbing) ? 1.0f : 0.0f;
        vol_ = -1.0f;
    }

    // ----- commands (audio thread, between blocks) -------------------------------------------------------------
    void cmdRec(const Controls& c)
    {
        mode_ = c.mode;
        if (c.mode == kSamp)
        {
            if (state_ == kRecording) { closeLoop(); restart(); state_ = kPlaying; }
            else { eraseAll(); startRecording(); }
            return;
        }
        switch (state_)
        {
            case kEmpty: startRecording(); break;
            case kRecording: closeLoop(); if (c.playDub) { state_ = kPlaying; startDub(false); } else state_ = kPlaying; break;
            case kPlaying: startDub(false); break;
            case kDubbing: commitDub(); state_ = kPlaying; break;
            case kStopped: restart(); state_ = kPlaying; break;
        }
    }
    void cmdPlayStop(const Controls& c)
    {
        mode_ = c.mode;
        switch (state_)
        {
            case kEmpty: break;
            case kRecording: closeLoop(); state_ = kStopped; break;
            case kPlaying: if (c.mode == kSamp) { restart(); } else state_ = kStopped; break;
            case kDubbing: commitDub(); state_ = kStopped; break;
            case kStopped: restart(); state_ = kPlaying; break;
        }
    }
    void cmdOneShot(const Controls& c)
    {
        mode_ = c.mode;
        if (c.mode == kSamp) return;
        if (state_ == kStopped) { restart(); state_ = kPlaying; }
        if (state_ == kPlaying) startDub(true);
    }
    void cmdUndo()
    {
        if (state_ == kDubbing) { cancelDub(); state_ = kPlaying; return; }
        if (state_ == kRecording || n_ == 0) return;
        if (act_ > minActive()) --act_;
    }
    void cmdRedo() { if (state_ != kDubbing && state_ != kRecording && act_ < n_) ++act_; }
    void cmdErase() { eraseAll(); }
    // LAYERS knob: 1..n layers playing (ignored while recording or overdubbing)
    void setActive(int k)
    {
        if (state_ == kDubbing || state_ == kRecording || n_ == 0) return;
        act_ = std::max(minActive(), std::min(k, n_));
    }
    // One-shot overdub in ADD finished: the plugin turns the modifiers off (the pedal does).
    bool takeModsOffRequest() { const bool r = modsOff_; modsOff_ = false; return r; }

    Status status() const
    {
        Status s;
        s.state = state_; s.layers = n_; s.active = act_; s.length = L_; s.pos = rp_; s.passes = passes_;
        s.memFull = memFull_; s.merging = merging_; s.oneShot = oneShotLeft_ > 0;
        return s;
    }
    int freePages() const { return pool_.freeTop; }
    float sampleRate() const { return sr_; }

    // ----- audio ------------------------------------------------------------------------------------------------
    void process(const float* inL, const float* inR, float* outL, float* outR, int n, const Controls& c)
    {
        mode_ = c.mode;
        assist_ = c.assist;
        if (state_ == kDubbing && c.mode == kSamp) { commitDub(); state_ = kPlaying; }
        mergeStep();
        if (vol_ < 0.0f) vol_ = c.volume;

        for (int i = 0; i < n; ++i)
        {
            if (ctlCount_ <= 0) { control(c); ctlCount_ = kCtl; }
            --ctlCount_;

            const float dl = inL ? inL[i] : 0.0f, dr = inR ? inR[i] : dl;
            vol_ += 0.002f * (c.volume - vol_);

            // ---- the loop: read, modify, age ----
            const float pgTarget = (state_ == kPlaying || state_ == kDubbing) ? 1.0f : 0.0f;
            playGain_ += (pgTarget - playGain_) * 0.01f;
            if (pgTarget == 0.0f && playGain_ < 1e-4f) playGain_ = 0.0f;
            float ll = 0.0f, lr = 0.0f;
            const bool running = (state_ == kPlaying || state_ == kDubbing);
            if (L_ > 0 && (running || playGain_ > 0.0f))
            {
                readLoop(ll, lr, running);
                modsPost(ll, lr, dl, dr);
                if (c.bend) bendPost(ll, lr, c);
                stability(ll, lr);
                ll *= playGain_; lr *= playGain_;
            }
            const float pl = ll * vol_, pr = lr * vol_;     // what you hear (and what ADD prints)

            // ---- record head ----
            if (state_ == kRecording) recordFrame(dl, dr, c);
            else if (state_ == kDubbing) dubFrame(dl, dr, pl, pr, c);
            if (running || state_ == kRecording) advance(c);

            const float dry = c.dryKill ? 0.0f : 1.0f;
            outL[i] = dl * dry + pl;
            outR[i] = dr * dry + pr;
        }
    }

private:
    // ===== loop memory ==========================================================================================
    int minActive() const { return merging_ ? 2 : 1; }
    int pagesOf(int frames) const { return (frames + kPage - 1) >> kPageBits; }

    float attRaw(int j, int p) const
    {
        const Layer& y = layers_[j];
        int d = p - y.s;
        if (d < 0) d += L_;
        return d < y.rem ? y.gIn : y.gOut;
    }
    // composite at integer frame p (0 <= p < L)
    inline void tap(int p, float& l, float& r) const
    {
        const int page = p >> kPageBits, off = (p & (kPage - 1)) * 2;
        float g = 1.0f, sl = 0.0f, sr = 0.0f;
        for (int j = act_ - 1 - (skipTop_ ? 1 : 0); j >= 0; --j)
        {
            const int pg = layers_[j].pg[page];
            if (pg >= 0) { const int16_t* s = pool_.page(pg) + off; sl += g * (float)s[0]; sr += g * (float)s[1]; }
            if (j == 0) break;
            if (!(merging_ && j == 1 && page < mergePage_)) g *= attRaw(j, p);
            if (g == 0.0f) break;
        }
        if (ghost_ > 0.0f)   // BENT Ghosts: undone layers leak back in
            for (int j = act_; j < n_; ++j)
            {
                const int pg = layers_[j].pg[page];
                if (pg >= 0) { const int16_t* s = pool_.page(pg) + off; sl += ghost_ * (float)s[0]; sr += ghost_ * (float)s[1]; }
            }
        l = sl * kInvScale; r = sr * kInvScale;
    }
    // fractional read with linear interpolation, x anywhere (wrapped into the loop)
    inline void readAt(double x, float& l, float& r) const
    {
        const double Ld = (double)L_;
        if (x < 0.0 || x >= Ld) { x = std::fmod(x, Ld); if (x < 0.0) x += Ld; if (x >= Ld) x = 0.0; }
        int i0 = (int)x;
        const float fr = (float)(x - (double)i0);
        int i1 = i0 + 1; if (i1 >= L_) i1 = 0;
        if (addrMask_) { const int a = i0 ^ addrMask_, b = i1 ^ addrMask_; if (a < L_) i0 = a; if (b < L_) i1 = b; }
        float l0, r0;
        tap(i0, l0, r0);
        if (fr <= 0.0f) { l = l0; r = r0; return; }
        float l1, r1;
        tap(i1, l1, r1);
        l = l0 + fr * (l1 - l0); r = r0 + fr * (r1 - r0);
    }

    int16_t* wptr(Layer& y, int p)
    {
        int16_t& pg = y.pg[p >> kPageBits];
        if (pg < 0)
        {
            const int a = pool_.alloc();
            if (a < 0) { memFull_ = true; return nullptr; }
            pg = (int16_t)a;
        }
        return pool_.page(pg) + (p & (kPage - 1)) * 2;
    }
    void freeLayer(Layer& y)
    {
        for (int k = 0; k < kMaxPages; ++k) if (y.pg[k] >= 0) { pool_.release(y.pg[k]); y.pg[k] = -1; }
        y.clear();
    }
    void eraseAll()
    {
        pool_.clear();
        for (auto& y : layers_) y.clear();
        n_ = act_ = 0; L_ = 0; rp_ = 0; vh_ = 0.0; xPrev_ = 0.0;
        state_ = kEmpty; merging_ = false; skipTop_ = false; dubAdd_ = false; mergePage_ = 0; memFull_ = false; oneShotLeft_ = 0; passes_ = 0;
        stopT_ = 0.0f; stutOn_ = false; skipLeft_ = 0; grainsOn_ = false; xfLeft_ = 0;
    }
    void startRecording()
    {
        eraseAll();
        n_ = act_ = 1;
        state_ = kRecording;
        rp_ = 0;
    }
    void closeLoop()
    {
        L_ = std::max(rp_, 2048);
        if (L_ > kMaxFrames) L_ = kMaxFrames;
        restart();
    }
    void restart() { rp_ = 0; vh_ = (double)regionStart(); xPrev_ = vh_; xfLeft_ = 0; grainsOn_ = false; stopT_ = 0.0f; }

    void startDub(bool oneShot)
    {
        if (L_ <= 0) return;
        // a new overdub erases everything that was undone (as on the pedal)
        for (int j = act_; j < n_; ++j) freeLayer(layers_[j]);
        n_ = act_;
        if (n_ >= kLayerSlots) return;
        Layer& y = layers_[n_];
        y.clear();
        y.s = rp_; y.rem = 0; y.gIn = y.gOut = 1.0f;
        ++n_; act_ = n_;
        dubT_ = 0; dubGOut_ = 1.0f;
        oneShotLeft_ = oneShot ? L_ : 0;
        state_ = kDubbing;
        dubAdd_ = mode_ == kAdd;
        skipTop_ = dubAdd_;
        if (dubAdd_ && assist_) { vh_ = (double)rp_; stutA_ = vh_; }     // Additive Assist: print from where you are
        if (pool_.freeTop < pagesOf(L_) + 4) beginMerge();
    }
    void commitDub()
    {
        Layer& y = layers_[n_ - 1];
        bool any = false;
        for (int k = 0; k < kMaxPages && !any; ++k) any = y.pg[k] >= 0;
        if (!any && dubT_ == 0) { freeLayer(y); --n_; act_ = n_; }
        oneShotLeft_ = 0;
        skipTop_ = false;
        if (n_ > kMaxLayers) beginMerge();
    }
    void cancelDub()
    {
        freeLayer(layers_[n_ - 1]);
        --n_; act_ = n_;
        oneShotLeft_ = 0;
        skipTop_ = false;
    }
    void beginMerge() { if (!merging_ && n_ >= 3 && act_ >= 2) { merging_ = true; mergePage_ = 0; } }

    // Folds layer 1 into layer 0, a few pages per block.
    void mergeStep()
    {
        if (!merging_) return;
        const int pages = pagesOf(L_);
        for (int b = 0; b < 3 && mergePage_ < pages; ++b, ++mergePage_)
        {
            Layer& a = layers_[0];
            Layer& c = layers_[1];
            const int k = mergePage_;
            const int pa = a.pg[k], pc = c.pg[k];
            if (pa < 0 && pc >= 0) { a.pg[k] = (int16_t)pc; c.pg[k] = -1; continue; }
            if (pa < 0) continue;
            int16_t* da = pool_.page(pa);
            const int16_t* dc = pc >= 0 ? pool_.page(pc) : nullptr;
            const int frames = std::min(kPage, L_ - k * kPage);
            for (int i = 0; i < frames; ++i)
            {
                const float g = attRaw(1, k * kPage + i);
                for (int ch = 0; ch < 2; ++ch)
                {
                    const float v = (float)da[2 * i + ch] * g + (dc ? (float)dc[2 * i + ch] : 0.0f);
                    da[2 * i + ch] = (int16_t)std::max(-32768.0f, std::min(32767.0f, v));
                }
            }
            if (pc >= 0) { pool_.release(pc); c.pg[k] = -1; }
        }
        if (mergePage_ >= pages)
        {
            for (int j = 1; j < n_ - 1; ++j) layers_[j] = layers_[j + 1];
            layers_[n_ - 1].clear();
            --n_; act_ = std::max(1, act_ - 1);
            merging_ = false;
            if (n_ > kMaxLayers || (state_ == kDubbing && pool_.freeTop < pagesOf(L_) + 4)) beginMerge();
        }
    }

    // ===== record head ==========================================================================================
    void recordFrame(float l, float r, const Controls& c)
    {
        if (c.bend && howlFb_ > 0.0f) { l += howlLast_[0] * howlFb_ * 0.5f; r += howlLast_[1] * howlFb_ * 0.5f; }
        int16_t* w = wptr(layers_[0], rp_);
        if (!w) return;
        w[0] = toI16(ramQ(l, c)); w[1] = toI16(ramQ(r, c));
        if (c.bend && rot_ > 0.0f) rotBits(w);
    }
    void dubFrame(float l, float r, float pl, float pr, const Controls& c)
    {
        Layer& y = layers_[n_ - 1];
        const float f = clampf(c.repeats, 0.0f, 1.0f);
        int16_t* w = wptr(y, rp_);
        if (w)
        {
            float nl, nr;
            if (c.mode == kAdd) { nl = f * pl + l; nr = f * pr + r; }                       // prints what you hear
            else { nl = (float)w[0] * kInvScale * f + l; nr = (float)w[1] * kInvScale * f + r; }
            w[0] = toI16(ramQ(nl, c)); w[1] = toI16(ramQ(nr, c));
            if (c.bend && rot_ > 0.0f) rotBits(w);
        }
        // what this pass does to the layers below: NORM fades them by Repeats, ADD replaces them
        const float fl = c.mode == kAdd ? 0.0f : f;
        ++dubT_;
        bool fullPass = false;
        if (++y.rem >= L_) { y.rem = 0; dubGOut_ *= fl; fullPass = true; }
        y.gOut = dubGOut_;
        y.gIn = dubGOut_ * fl;
        if (oneShotLeft_ > 0 && --oneShotLeft_ == 0)
        {
            commitDub();
            state_ = kPlaying;
            if (c.mode == kAdd) modsOff_ = true;
            return;
        }
        // ADD: every pass is its own layer, so the next pass prints the one just made (and never hears itself)
        if (fullPass && dubAdd_) { commitDub(); state_ = kPlaying; startDub(false); }
    }
    void advance(const Controls& c)
    {
        if (++rp_ >= (state_ == kRecording ? kMaxFrames : L_))
        {
            if (state_ == kRecording) { closeLoop(); state_ = kPlaying; if (c.playDub) startDub(false); return; }
            rp_ = 0;
            ++passes_;
            if (c.mode == kSamp && !c.sampleLoop && state_ == kPlaying) { state_ = kStopped; return; }
            if (c.bend && addrAmt_ > 0.0f) pickAddrMask();
        }
    }

    float ramQ(float x, const Controls& c) const
    {
        if (!c.bend || c.bRam == 0) return x;
        const float q = c.bRam == 1 ? 1024.0f : 64.0f;          // 12 bit / 8 bit words (+-2 range)
        return std::floor(x * q + 0.5f) / q;
    }
    void rotBits(int16_t* w)
    {
        if (brng_.uni() < rot_ * 0.004f)
        {
            const int ch = (int)(brng_.next() & 1u);
            const int bit = 6 + (int)(brng_.next() % 9u);
            w[ch] = (int16_t)(w[ch] ^ (int16_t)(1 << bit));
        }
    }
    void pickAddrMask()
    {
        const int top = 7 + (int)(addrAmt_ * 8.0f);
        int m = 0;
        for (int b = 7; b <= top; ++b) if (brng_.uni() < addrAmt_ * 0.6f) m |= 1 << b;
        addrMask_ = m;
    }

    // ===== control rate =========================================================================================
    static bool live(bool on, float k) { return on && std::fabs(k) > 0.03f; }

    void control(const Controls& c)
    {
        const float ka = c.knobA, kb = c.knobB;
        const bool la = live(c.onA, ka), lb = live(c.onB, kb);
        const int ma = c.modA, mb = c.modB;
        auto active = [&](int m) -> float { if (la && ma == m) return ka; if (lb && mb == m) return kb; return 0.0f; };
        auto has = [&](int m) { return (la && ma == m) || (lb && mb == m); };

        // speed
        float sp = 1.0f;
        for (int m : { (int)kSmoothSpeed, (int)kSteppedSpeed, (int)kChromaSpeed }) if (has(m)) sp *= speedOf(m, active(m));
        // stopper
        const bool stopOn = has(kStopper);
        const float ks = active(kStopper);
        if (stopOn)
        {
            const float T = 0.15f + 6.0f * (1.0f - std::fabs(ks)) * (1.0f - std::fabs(ks));   // seconds to stop
            stopT_ += (float)kCtl / sr_;
            const float t = clampf(1.0f - stopT_ / T, 0.0f, 1.0f);
            if (ks < 0.0f) { stopRate_ = t * t; stopGainT_ = 1.0f; } else { stopRate_ = 1.0f; stopGainT_ = t * t; }
        }
        else { stopT_ = 0.0f; stopRate_ = 1.0f; stopGainT_ = 1.0f; }
        // bend: crystal drift
        float xt = 1.0f;
        if (c.bend && c.bXtal > 0.0f)
        {
            xtalDrift_ += (brng_.bi() * 0.35f - xtalDrift_ * 0.02f);
            xtalDrift_ = clampf(xtalDrift_, -1.0f, 1.0f);
            xt = 1.0f - c.bXtal * (0.35f + 0.2f * xtalDrift_);
        }
        // granular
        const bool st = has(kStretcher), pi = has(kPitcher);
        stretch_ = st ? std::pow(2.0f, active(kStretcher) * 2.0f) : 1.0f;     // 1/4x .. 4x
        pitch_ = pi ? std::pow(2.0f, active(kPitcher) * 3.0f) : 1.0f;          // +-3 octaves
        granular_ = st || pi;
        const float dir = sp < 0.0f ? -1.0f : 1.0f;
        const float slow = stopRate_ * xt;
        if (granular_) { rateT_ = (float)stretch_ * dir * slow; grainRate_ = pitch_ * dir * slow; }
        else { rateT_ = sp * slow; grainRate_ = 1.0f; }
        smoothSpeed_ = has(kSmoothSpeed) || stopOn;    // tape-like inertia

        // trimmer
        if (has(kTrimmer))
        {
            const float k = active(kTrimmer);
            const int steps = (int)std::floor(std::fabs(k) * 5.0f + 0.5f);
            const int len = std::max(1024, L_ >> steps);
            if (k < 0.0f) { rs_ = 0; re_ = len; } else { rs_ = L_ - len; re_ = L_; }
        }
        else { rs_ = 0; re_ = L_; }
        // scrambler
        scrAmt_ = has(kScrambler) ? std::fabs(active(kScrambler)) : 0.0f;
        scrRandom_ = active(kScrambler) < 0.0f;
        // stutter
        const bool stut = has(kStutter);
        if (stut)
        {
            const float k = active(kStutter);
            int w = std::max(512, (int)((double)(re_ - rs_) / (double)(2 << (int)std::floor(std::fabs(k) * 6.0f))));
            if (!stutOn_ || w != stutW_ || (k < 0.0f) != stutBack_)
            {
                stutW_ = w; stutBack_ = k < 0.0f; stutOn_ = true; stutT_ = 0.0;
                stutA_ = vh_ - (stutBack_ ? (double)w : 0.0);
            }
        }
        else stutOn_ = false;
        // bends
        bend_ = c.bend;
        ghost_ = 0.0f; addrAmt_ = 0.0f; rot_ = 0.0f; howlFb_ = 0.0f;
        if (c.bend)
        {
            ghostFlicker_ += 0.08f * (brng_.uni() - ghostFlicker_);
            ghost_ = c.bGhost * 0.45f * (0.4f + 1.2f * ghostFlicker_);
            addrAmt_ = c.bAddr;
            if (addrAmt_ <= 0.0f) addrMask_ = 0; else if (addrMask_ == 0 && brng_.uni() < 0.02f) pickAddrMask();
            rot_ = c.bRot;
            howlFb_ = c.bHowl * 1.15f;
            const float hl = 300.0f + 1500.0f * xt * (0.6f + 0.4f * ghostFlicker_);
            howlLen_ = (int)clampf(hl * (sr_ / 48000.0f), 64.0f, (float)(kHowlLen - 2));
            if (c.bSkip > 0.0f && skipLeft_ <= 0 && brng_.uni() < c.bSkip * 0.03f)
            {
                skipLen_ = 1 << (10 + (int)(brng_.next() % 4u));
                skipLeft_ = skipLen_ * (2 + (int)(brng_.next() % 5u));
                skipA_ = vh_;
                skipT_ = 0;
            }
        }
        else { addrMask_ = 0; skipLeft_ = 0; }
        moving_ = granular_ || std::fabs(rateT_ - 1.0f) > 1e-6f || has(kSmoothSpeed) || has(kSteppedSpeed) ||
                  has(kChromaSpeed) || rs_ != 0 || re_ != L_ || scrAmt_ > 0.0f || stut || stopOn ||
                  (c.bend && (c.bXtal > 0.0f || c.bSkip > 0.0f || c.bAddr > 0.0f));

        // dropper
        dropTarget_ = 1.0f;
        if (has(kDropper))
        {
            const float k = active(kDropper), a = std::fabs(k);
            if (dropLeft_ <= 0)
            {
                int cell;
                bool drop;
                if (a > 0.85f)                  // granular crumbling
                {
                    cell = (int)(sr_ * (0.004f + 0.01f * rng_.uni()));
                    drop = rng_.uni() < 0.45f + 0.4f * (a - 0.85f) / 0.15f;
                    dropDepth_ = 0.0f; dropFast_ = true;
                }
                else if (k < 0.0f)              // random stream of drops
                {
                    cell = (int)(sr_ * (0.03f + 0.09f * rng_.uni()));
                    drop = rng_.uni() < a * 0.55f;
                    dropDepth_ = rng_.uni() < 0.5f ? 0.0f : 0.3f;
                    dropFast_ = rng_.uni() < 0.5f;
                }
                else                            // a fixed pattern that repeats with the loop
                {
                    const int cells = 32;
                    const int idx = (int)((vh_ - rs_) * cells / std::max(1, re_ - rs_));
                    cell = std::max(64, (re_ - rs_) / cells);
                    drop = hashUni((uint32_t)idx * 2654435761u + 17u) < a * 0.6f;
                    dropDepth_ = hashUni((uint32_t)idx + 991u) < 0.5f ? 0.0f : 0.25f;
                    dropFast_ = hashUni((uint32_t)idx + 7u) < 0.5f;
                }
                dropLeft_ = std::max(kCtl, cell);
                dropOn_ = drop;
            }
            dropLeft_ -= kCtl;
            dropTarget_ = dropOn_ ? dropDepth_ : 1.0f;
        }
        else dropLeft_ = 0;
        // filter
        filterOn_ = has(kFilter);
        if (filterOn_)
        {
            const float k = active(kFilter), a = std::fabs(k);
            filterHp_ = k > 0.0f;
            const float hz = filterHp_ ? 20.0f * std::pow(300.0f, a) : 20000.0f * std::pow(0.0075f, a);
            for (auto& f : svf_) f.set(hz, 0.62f, sr_);
        }
        // swapper
        swapOn_ = has(kSwapper);
        swapK_ = active(kSwapper);
        // stability (control-rate part)
        stab_ = clampf(c.stability, 0.0f, 1.0f);
        if (stab_ > 0.0f)
        {
            wowRateDrift_ += 0.05f * (rng_.bi() - wowRateDrift_);
            const float lpHz = 20000.0f * std::pow(0.11f, stab_);        // 20 kHz .. 2.2 kHz
            for (auto& f : tone_) f.setHz(lpHz, sr_);
            for (auto& f : hpf_) f.setHz(20.0f + 120.0f * stab_, sr_);
            for (auto& f : hiss_) f.setHz(5000.0f, sr_);
            hissGain_ = c.noise * 0.03f * std::pow(stab_, 1.3f);
            if (stab_ > 0.5f && tapeDropLeft_ <= 0 && rng_.uni() < (stab_ - 0.5f) * 0.012f)
            {
                tapeDropLeft_ = (int)(sr_ * (0.02f + 0.1f * rng_.uni()));
                tapeDropDepth_ = 0.25f + 0.6f * rng_.uni();
            }
        }
        if (tapeDropLeft_ > 0) tapeDropLeft_ -= kCtl;
    }

    double regionStart() const { return (double)(rs_ < L_ ? rs_ : 0); }
    double wrapRegion(double x) const
    {
        const double a = (double)rs_, b = (double)(re_ > rs_ ? re_ : L_);
        const double w = b - a;
        if (w <= 0.0) return 0.0;
        if (x < a || x >= b) { x = std::fmod(x - a, w); if (x < 0.0) x += w; x += a; if (x >= b) x = a; }
        return x;
    }

    // ===== play head ============================================================================================
    void readLoop(float& l, float& r, bool running)
    {
        // head motion
        if (running)
        {
            if (!moving_) { if (vh_ != (double)rp_) vh_ = (double)rp_; rate_ = 1.0f; }
            else
            {
                rate_ += (rateT_ - rate_) * (smoothSpeed_ ? 0.0003f : 0.02f);
                vh_ = wrapRegion(vh_ + (double)rate_);
            }
        }
        double x = vh_;
        // scrambler: a pattern of slices
        if (scrAmt_ > 0.0f)
        {
            const int slices = scrAmt_ > 0.6f ? 16 : 8;
            const double w = (double)(re_ - rs_) / slices;
            const int sl = std::min(slices - 1, std::max(0, (int)((vh_ - rs_) / w)));
            if (sl != scrSlice_)
            {
                scrSlice_ = sl;
                const float p = std::pow(scrAmt_, 0.7f);
                if (scrRandom_) scrMap_ = rng_.uni() < p ? (int)(rng_.next() % (uint32_t)slices) : sl;
                else scrMap_ = hashUni((uint32_t)sl * 7919u + 3u) < p ? (int)(hash32((uint32_t)sl + 77u) % (uint32_t)slices) : sl;
            }
            x = rs_ + scrMap_ * w + (vh_ - rs_ - sl * w);
        }
        // stutter: a loop inside the loop
        if (stutOn_)
        {
            if (running) stutT_ += std::fabs((double)rate_);
            x = wrapRegion(stutA_ + std::fmod(stutT_, (double)stutW_));
        }
        // BENT skip: the head sticks like a scratched disc
        if (skipLeft_ > 0)
        {
            if (running) { ++skipT_; --skipLeft_; }
            x = wrapRegion(skipA_ + (double)(skipT_ % skipLen_));
        }
        // Stability: wow and flutter move the read point, never the head
        if (stab_ > 0.0f && running)
        {
            wowPh_ += (0.45f + 0.25f * wowRateDrift_) / sr_; if (wowPh_ >= 1.0f) wowPh_ -= 1.0f;
            flPh_ += (6.5f + 2.0f * wowRateDrift_) / sr_; if (flPh_ >= 1.0f) flPh_ -= 1.0f;
            const float depth = sr_ * (0.012f * std::pow(stab_, 1.5f) * (0.5f + 0.5f * fastSin01(wowPh_)) +
                                       0.0009f * stab_ * stab_ * (0.5f + 0.5f * fastSin01(flPh_)));
            x -= (double)depth;
        }

        if (granular_)
        {
            if (!grainsOn_) { for (int g = 0; g < 2; ++g) { gPos_[g] = x; gAge_[g] = g * (kGrain / 2); } grainsOn_ = true; }
            float sl = 0.0f, sr = 0.0f;
            for (int g = 0; g < 2; ++g)
            {
                if (gAge_[g] >= kGrain) { gAge_[g] = 0; gPos_[g] = alignGrain(x, gPos_[1 - g], (double)grainRate_); }
                const float ph = (float)gAge_[g] / (float)kGrain;
                const float w = 0.5f - 0.5f * fastSin01(ph < 0.75f ? ph + 0.25f : ph - 0.75f);   // Hann
                float a, b;
                readAt(gPos_[g], a, b);
                sl += w * a; sr += w * b;
                if (running) { gPos_[g] += (double)grainRate_; ++gAge_[g]; }
            }
            l = sl; r = sr;
            xPrev_ = x;
            return;
        }
        if (grainsOn_) { grainsOn_ = false; xfOld_ = gPos_[0]; xfLeft_ = kXfade; }

        // a jump in the read point is cross-faded
        const double step = running ? (double)rate_ : 0.0;
        double dx = x - (xPrev_ + step);
        if (L_ > 0) { const double Ld = (double)L_; if (dx > Ld * 0.5) dx -= Ld; else if (dx < -Ld * 0.5) dx += Ld; }
        if (std::fabs(dx) > 2.0 && xfLeft_ <= 0) { xfOld_ = xPrev_ + step; xfLeft_ = kXfade; }
        else if (xfLeft_ > 0) xfOld_ += step;
        xPrev_ = x;
        readAt(x, l, r);
        if (xfLeft_ > 0)
        {
            float a, b;
            readAt(xfOld_, a, b);
            const float t = (float)xfLeft_ / (float)kXfade;
            l = l + (a - l) * t; r = r + (b - r) * t;
            --xfLeft_;
        }
    }

    // WSOLA-style splice: start the new grain where it best continues the grain that is fading out, so Stretcher and
    // Pitcher keep the pitch steady (a plain grain restart jumps the phase every hop, about 5 % of pitch error).
    double alignGrain(double x, double other, double q) const
    {
        constexpr int kPts = 24, kStep = 5, kRange = 120, kHop = 3;
        float ref[kPts];
        for (int k = 0; k < kPts; ++k) { float a, b; readAt(other + q * (double)(k * kStep), a, b); ref[k] = a + b; }
        double best = -1e30; int bestD = 0;
        for (int d = -kRange; d <= kRange; d += kHop)
        {
            double sum = 0.0;
            for (int k = 0; k < kPts; ++k) { float a, b; readAt(x + (double)d + q * (double)(k * kStep), a, b); sum += (double)ref[k] * (a + b); }
            if (sum > best) { best = sum; bestD = d; }
        }
        return x + (double)bestD;
    }

    // ===== modifiers that do not move the head ==================================================================
    void modsPost(float& l, float& r, float dl, float dr)
    {
        // dropper
        dropG_ += (dropTarget_ - dropG_) * (dropFast_ ? 0.05f : 0.004f);
        if (dropTarget_ < 1.0f || dropG_ < 0.9999f) { l *= dropG_; r *= dropG_; }
        // filter
        if (filterOn_)
        {
            float lp, hp;
            svf_[0].run(l, lp, hp); l = filterHp_ ? hp : lp;
            svf_[1].run(r, lp, hp); r = filterHp_ ? hp : lp;
        }
        // swapper: the loop gets out of the way of what you play
        if (swapOn_)
        {
            const float in = std::max(std::fabs(dl), std::fabs(dr));
            env_ = in > env_ ? in : env_ * 0.9995f;
            float target = 1.0f;
            const float a = std::fabs(swapK_);
            if (a <= 0.03f) target = state_ == kDubbing ? 0.0f : 1.0f;                     // noon: mute while dubbing
            else if (swapK_ < 0.0f) target = env_ > 0.25f * std::pow(0.004f, a) ? 0.0f : 1.0f;   // instant, threshold
            else target = env_ > 0.01f ? 0.0f : 1.0f;                                       // gradual fade
            const float sp = swapK_ > 0.03f ? (0.00002f + 0.004f * a * a) : 0.05f;
            swapG_ += (target - swapG_) * (target < swapG_ ? sp : 0.002f);
        }
        else swapG_ += (1.0f - swapG_) * 0.01f;
        if (swapG_ < 0.9999f) { l *= swapG_; r *= swapG_; }
        // stopper (fade side)
        stopG_ += (stopGainT_ - stopG_) * 0.01f;
        if (stopG_ < 0.9999f) { l *= stopG_; r *= stopG_; }
    }

    // ===== BENT ==================================================================================================
    void bendPost(float& l, float& r, const Controls& c)
    {
        if (howlFb_ > 0.0f)   // HOWL: the output finds its way back to the input
        {
            int rd = howlPos_ - howlLen_; if (rd < 0) rd += kHowlLen;
            const float hl = howl_[(size_t)rd * 2], hr = howl_[(size_t)rd * 2 + 1];
            l += howlFb_ * softSat(hl, 1.0f); r += howlFb_ * softSat(hr, 1.0f);
            l = softSat(l, 0.3f); r = softSat(r, 0.3f);
            howl_[(size_t)howlPos_ * 2] = l; howl_[(size_t)howlPos_ * 2 + 1] = r;
            if (++howlPos_ >= kHowlLen) howlPos_ = 0;
            howlLast_[0] = l; howlLast_[1] = r;
        }
        if (c.bRam > 0) { l = ramQ(l, c); r = ramQ(r, c); }
        if (rot_ > 0.0f && L_ > 0 && brng_.uni() < rot_ * 0.0005f)    // rot creeps into the memory under the head
        {
            const int p = (int)vh_;
            Layer& y = layers_[(size_t)(brng_.next() % (uint32_t)std::max(1, act_))];
            const int pg = y.pg[std::min(kMaxPages - 1, p >> kPageBits)];
            if (pg >= 0) rotBits(pool_.page(pg) + (p & (kPage - 1)) * 2);
        }
    }

    // ===== Stability =============================================================================================
    void stability(float& l, float& r)
    {
        if (stab_ <= 0.0f) return;
        const float m = std::min(1.0f, stab_ * 4.0f);
        l = l + m * (tone_[0].lp(l) - l); r = r + m * (tone_[1].lp(r) - r);
        l = l + m * (hpf_[0].hp(l) - l);  r = r + m * (hpf_[1].hp(r) - r);
        const float c = 0.7f * stab_;
        l = softSat(l, c); r = softSat(r, c);
        const float n0 = rng_.bi(), n1 = rng_.bi();
        l += hissGain_ * hiss_[0].lp(n0); r += hissGain_ * hiss_[1].lp(n1);
        const float dt = tapeDropLeft_ > 0 ? 1.0f - tapeDropDepth_ : 1.0f;
        tapeDropG_ += (dt - tapeDropG_) * 0.003f;
        if (tapeDropG_ < 0.9999f) { l *= tapeDropG_; r *= tapeDropG_; }
    }

    // ===== state =================================================================================================
    Pool pool_;
    Layer layers_[kLayerSlots];
    int n_ = 0, act_ = 0, L_ = 0, rp_ = 0, passes_ = 0;
    int state_ = kEmpty, mode_ = kNorm;
    bool merging_ = false, memFull_ = false, modsOff_ = false, dubAdd_ = false, skipTop_ = false, assist_ = true;
    int mergePage_ = 0, oneShotLeft_ = 0, dubT_ = 0;
    float dubGOut_ = 1.0f;
    float sr_ = 48000.0f;
    int ctlCount_ = 0;
    float vol_ = -1.0f, playGain_ = 0.0f;

    // play head
    double vh_ = 0.0, xPrev_ = 0.0, xfOld_ = 0.0;
    int xfLeft_ = 0;
    float rate_ = 1.0f, rateT_ = 1.0f, grainRate_ = 1.0f, stretch_ = 1.0f, pitch_ = 1.0f;
    bool moving_ = false, granular_ = false, grainsOn_ = false, smoothSpeed_ = false;
    double gPos_[2] = { 0.0, 0.0 };
    int gAge_[2] = { 0, kGrain / 2 };
    int rs_ = 0, re_ = 0;
    float scrAmt_ = 0.0f; bool scrRandom_ = false; int scrSlice_ = -1, scrMap_ = 0;
    bool stutOn_ = false, stutBack_ = false; int stutW_ = 0; double stutA_ = 0.0, stutT_ = 0.0;
    float stopT_ = 0.0f, stopRate_ = 1.0f, stopGainT_ = 1.0f, stopG_ = 1.0f;

    // post modifiers
    float dropTarget_ = 1.0f, dropG_ = 1.0f, dropDepth_ = 0.0f; bool dropOn_ = false, dropFast_ = false; int dropLeft_ = 0;
    Svf svf_[2]; bool filterOn_ = false, filterHp_ = false;
    bool swapOn_ = false; float swapK_ = 0.0f, swapG_ = 1.0f, env_ = 0.0f;

    // stability
    float stab_ = 0.0f, wowPh_ = 0.0f, flPh_ = 0.37f, wowRateDrift_ = 0.0f, hissGain_ = 0.0f;
    OnePole tone_[2], hpf_[2], hiss_[2];
    int tapeDropLeft_ = 0; float tapeDropDepth_ = 0.0f, tapeDropG_ = 1.0f;
    Rng rng_;

    // bends (own random source: stock output never depends on it)
    Rng brng_ = [] { Rng r; r.seed(0xB3D5u); return r; }();
    bool bend_ = false;
    float ghost_ = 0.0f, ghostFlicker_ = 0.5f, addrAmt_ = 0.0f, rot_ = 0.0f, howlFb_ = 0.0f, xtalDrift_ = 0.0f;
    int addrMask_ = 0, howlLen_ = 900, howlPos_ = 0;
    std::vector<float> howl_ = std::vector<float>((size_t)kHowlLen * 2, 0.0f);
    float howlLast_[2] = { 0.0f, 0.0f };
    int skipLeft_ = 0, skipLen_ = 2048; int64_t skipT_ = 0; double skipA_ = 0.0;
};

}  // namespace loopsy
