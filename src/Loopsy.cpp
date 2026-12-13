// Loopsy.cpp - Loopsy: a Blooper-style modifier looper for standalone MPCs.
//
// SPDX-License-Identifier: MIT
//
// The looper itself lives in src/loop_engine.h (shared with the DSP tests), the parameter list, CC map and value curves
// in src/loopsy_params.h. This file:
//   * turns parameters into the engine's controls once per block (with the dip switches' ramping / expression),
//   * turns footswitch parameters into commands. Footswitches, UNDO, REDO, ERASE and ONE-SHOT act on every change of
//     their parameter (a touch flips it), so nothing ever has to reset them, and a Q-Link or MIDI CC fires them by
//     crossing the middle. After a state or program load they are re-read, never fired.
//   * CLOCK SYNC dip (the pedal's CV CLOCK): record / stop / one-shot wait for the next MPC beat while the MPC plays,
//     and fire on that exact frame (the block is split there),
//   * a small screen thread (Live Screen, on by default) shows the loop state, the layer stack and the loop position on
//     the touch screen. It sleeps for the first 1.5 s after loading, sends only values that changed, at most about 16
//     times a second, and never touches the engine. Turn Live Screen off to make Loopsy silent towards the
//     host, except for the report of the knobs after a preset pick (gc_preset_report.h).
//
// Threads: process() is the only code that touches the engine. prepare()/reset() may arrive on another thread while
// process() runs (host contract), so they only raise flags; the work happens at the start of the next block.
//
// The MPC gives effects no MIDI and ignores plugin MIDI output (SDK host contract), so there is no MIDI code. The
// knob values are the pedal's own CC values (docs/CC-MAP.md).

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "loop_engine.h"
#include "loopsy_params.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <condition_variable>
#include <cstdio>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#if defined(__linux__)
#include <sys/resource.h>
#include <sys/syscall.h>
#include <unistd.h>
#endif

using namespace loopsyp;

class Loopsy : public mpc::Plugin
{
public:
    Loopsy() : mpc::Plugin(makeInfo()), engine_(new loopsy::Engine())
    {
        using namespace mpc;
        auto knob = [&](const char* id, const char* name, float def) { addParam(floatParam(id, name, 0.0f, 127.0f, def, "", 0)); };
        auto pick = [&](const char* id, const char* name, std::vector<std::string> c, int def) { addParam(choiceParam(id, name, std::move(c), def)); };
        auto trig = [&](const char* id, const char* name) { addParam(boolParam(id, name, false)); };
        auto flag = [&](const char* id, const char* name, bool def) { addParam(boolParam(id, name, def)); };
        auto ro = [&](Param p) { p.automatable = false; addParam(p); };
        // pedal face
        knob("vol", "Volume", 64);
        knob("layers", "Layers", 127);
        knob("repeats", "Repeats", 127);
        knob("moda", "Mod A", 64);
        knob("stab", "Stability", 0);
        knob("modb", "Mod B", 64);
        pick("slota", "Slot A", { "1", "2", "3" }, 0);
        pick("mode", "Mode", { "Norm", "Add", "Samp" }, 0);
        pick("slotb", "Slot B", { "4", "5", "6" }, 0);
        flag("aon", "Mod A On", true);
        flag("bon", "Mod B On", true);
        knob("ramp", "Ramp", 64);
        // footswitches
        trig("recdub", "Rec/Dub");
        trig("playstop", "Play/Stop");
        trig("oneshot", "One-Shot");
        trig("undo", "Undo");
        trig("redo", "Redo");
        trig("erase", "Erase");
        flag("smploop", "Smp Loop", true);
        // dip switches: EXPRESSION / RAMP PARAMETERS
        flag("dip_layers", "Ramp Layers", false);
        flag("dip_repeats", "Ramp Repeat", false);
        flag("dip_stab", "Ramp Stab", false);
        flag("dip_moda", "Ramp Mod A", false);
        flag("dip_modb", "Ramp Mod B", false);
        flag("dip_bounce", "Bounce", false);
        flag("dip_random", "Random", false);
        flag("dip_wiggle", "Wiggle", false);
        // dip switches: customise
        flag("dip_drykill", "Dry Kill", false);
        flag("dip_clock", "Clock Sync", false);
        flag("dip_playdub", "Play/Dub", false);
        flag("dip_banka", "Bank A", false);
        flag("dip_bankb", "Bank B", false);
        flag("dip_sync", "Sync", false);
        pick("dip_sweep", "Sweep", { "Bottom", "Top" }, 0);
        pick("dip_polarity", "Polarity", { "Rise", "Fall" }, 0);
        // hidden options
        knob("expr", "Expression", 0);
        flag("expon", "Exp Active", false);
        knob("noise", "Stab Noise", 64);
        flag("assist", "Add Assist", true);
        flag("screen", "Live Screen", true);
        // read-only screen values
        ro(choiceParam("st_loop", "Loop State", { "Empty", "Rec", "Play", "Dub", "Stop", "1-Shot" }, 0));
        ro(intParam("st_layers", "Layer View", 0, kLayerViews - 1, 0));
        ro(floatParam("st_pos", "Loop Pos", 0.0f, 1.0f, 0.0f, "", 2));
        // BENT page: circuit bends. Plugin-only (no pedal CC); every one is inert while Bend is down.
        knob("b_xtal", "Xtal", 0);
        knob("b_rot", "Rot", 0);
        knob("b_addr", "Addr XOR", 0);
        knob("b_skip", "Skip", 0);
        knob("b_ghost", "Ghosts", 0);
        knob("b_howl", "Howl", 0);
        pick("b_ram", "RAM", { "16", "12", "8" }, 0);
        flag("b_bend", "Bend", false);
        if (numParams() != kNumParams) mpc::log("Loopsy: parameter count mismatch");

        addPrograms();
        for (int i = 0; i < kNumParams; ++i) last_[i] = getBool(i);
        start_ = std::chrono::steady_clock::now();
        worker_ = std::thread([this] { screenLoop(); });
    }

    ~Loopsy() override
    {
        { std::lock_guard<std::mutex> lk(wm_); quit_ = true; }
        wcv_.notify_all();
        if (worker_.joinable()) worker_.join();
    }

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo info;
        info.name = "Loopsy";
        info.vendor = "GreasyCratez";
        info.uniqueId = MPC_FOURCC('L', 'p', 's', 'y');
        info.version = 1010;
        info.isInstrument = false;
        info.numInputs = 2;
        info.numOutputs = 2;
        return info;
    }

    void prepare(double sampleRate, int maxBlockSize) override
    {
        (void)maxBlockSize;
        if (sampleRate != preparedSr_) { preparedSr_ = sampleRate; wantPrepare_.store(true, std::memory_order_release); }
        wantReset_.store(true, std::memory_order_release);
    }
    void reset() override { wantReset_.store(true, std::memory_order_release); }

    // =================================================================================================================
    void process(mpc::ProcessContext& ctx) override
    {
        loopsy::Engine& e = *engine_;
        const int n = ctx.numFrames;
        if (wantPrepare_.exchange(false, std::memory_order_acq_rel)) { sr_ = (float)(preparedSr_ > 0 ? preparedSr_ : 48000.0); e.prepare(sr_); }
        if (wantReset_.exchange(false, std::memory_order_acq_rel)) audioReset();

        const loopsy::Status s0 = e.status();
        // ---- controls -------------------------------------------------------------------------------------------
        loopsy::Controls c;
        const float m = rampValue(n, s0);
        c.volume = volumeGain(get(kVolume));
        c.repeats = repeatsGain(eff(kRepeats, kDipRepeats, m));
        c.knobA = bipolar(eff(kModA, kDipModA, m));
        c.knobB = bipolar(eff(kModB, kDipModB, m));
        c.stability = eff(kStability, kDipStab, m) / 127.0f;
        c.noise = get(kStabNoise) / 127.0f;
        c.mode = getInt(kMode);
        c.modA = loopsy::modFor(false, getBool(kDipBankA), getInt(kSlotA));
        c.modB = loopsy::modFor(true, getBool(kDipBankB), getInt(kSlotB));
        c.dryKill = getBool(kDipDryKill);
        c.assist = getBool(kAssist);
        c.sampleLoop = getBool(kSmpLoop);
        c.playDub = getBool(kDipPlayDub);
        // the A / B buttons; after a one-shot print in ADD the modifiers stay off until a button is touched again
        const bool aOn = getBool(kAOn), bOn = getBool(kBOn);
        if (modsHold_ && (aOn != holdA_ || bOn != holdB_)) modsHold_ = false;
        c.onA = aOn && !modsHold_;
        c.onB = bOn && !modsHold_;
        c.bend = getBool(kBend);
        if (c.bend)
        {
            c.bXtal = get(kBXtal) / 127.0f; c.bRot = get(kBRot) / 127.0f; c.bAddr = get(kBAddr) / 127.0f;
            c.bSkip = get(kBSkip) / 127.0f; c.bGhost = get(kBGhost) / 127.0f; c.bHowl = get(kBHowl) / 127.0f;
            c.bRam = getInt(kBRam);
        }

        // ---- footswitches -----------------------------------------------------------------------------------------
        const bool clockSync = getBool(kDipClock);
        for (int p : { (int)kRecDub, (int)kPlayStop, (int)kOneShot, (int)kUndo, (int)kRedo, (int)kErase })
        {
            const bool v = getBool(p);
            if (v == last_[p]) continue;
            last_[p] = v;
            if (p == kErase)
            {
                // ERASE wants two touches within 1.5 s (the pedal wants both footswitches at once)
                if (eraseArmed_ > 0) { e.cmdErase(); eraseArmed_ = 0; pending_ = -1; }
                else eraseArmed_ = (int)(1.5f * sr_);
                continue;
            }
            if (p == kUndo) { e.cmdUndo(); continue; }
            if (p == kRedo) { e.cmdRedo(); continue; }
            if (clockSync && ctx.transport.playing && ctx.transport.tempoValid && ctx.transport.ppqValid) pending_ = p;
            else command(p, c);
        }
        if (eraseArmed_ > 0) eraseArmed_ = std::max(0, eraseArmed_ - n);

        // ---- LAYERS: the knob sleeps after every change of layers, and wakes when it is moved ------------------------
        if (s0.layers != lastN_) { lastN_ = s0.layers; sleepLayers(); }
        const float lk = get(kLayers);
        if (!layersAwake_ && (std::fabs(lk - layersSleepAt_) >= 1.0f || (getBool(kDipLayers) && rampLive_))) layersAwake_ = true;
        if (layersAwake_ && s0.layers > 0)
        {
            const float v = eff(kLayers, kDipLayers, m);
            e.setActive(1 + (int)std::floor(v / 127.0f * (float)(s0.layers - 1) + 0.5f));
        }

        // ---- audio, split at a beat when CLOCK SYNC waits for one ------------------------------------------------------
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        const float* inL = (ctx.inputs && ctx.numInputs > 0) ? ctx.inputs[0] : nullptr;
        const float* inR = (ctx.inputs && ctx.numInputs > 1) ? ctx.inputs[1] : inL;
        int done = 0;
        if (pending_ >= 0)
        {
            if (!(ctx.transport.playing && ctx.transport.tempoValid && ctx.transport.ppqValid)) { command(pending_, c); pending_ = -1; }
            else
            {
                const double spb = (double)sr_ * 60.0 / std::max(20.0, ctx.transport.bpm);
                const double frac = ctx.transport.ppqPos - std::floor(ctx.transport.ppqPos);
                const int off = frac < 1e-9 ? 0 : (int)std::ceil((1.0 - frac) * spb);
                if (off < n)
                {
                    if (off > 0) e.process(inL, inR, outL, outR, off, c);
                    done = off;
                    command(pending_, c);
                    pending_ = -1;
                }
            }
        }
        if (done < n)
            e.process(inL ? inL + done : nullptr, inR ? inR + done : nullptr, outL + done, outR + done, n - done, c);

        if (e.takeModsOffRequest()) { modsHold_ = true; holdA_ = aOn; holdB_ = bOn; modsOffPending_.store(true); }
        publish(e.status());
    }

    // =================================================================================================================
    bool formatValue(int index, float v, std::string& out) override
    {
        char b[48];
        switch (index)
        {
            case kVolume:
            {
                const float g = volumeGain(v);
                if (g < 1e-4f) out = "-inf dB";
                else { std::snprintf(b, sizeof b, "%+.1f dB", 20.0f * std::log10(g)); out = b; }
                return true;
            }
            case kLayers:
                std::snprintf(b, sizeof b, "%d%%", (int)std::lround(v / 127.0f * 100.0f)); out = b; return true;
            case kRepeats:
                if (v >= 126.5f) { out = "inf"; return true; }
                std::snprintf(b, sizeof b, "%d%%", (int)std::lround(repeatsGain(v) * 100.0f)); out = b; return true;
            case kModA: case kModB:
            {
                const bool chB = index == kModB;
                const int mod = loopsy::modFor(chB, getBool(chB ? kDipBankB : kDipBankA), getInt(chB ? kSlotB : kSlotA));
                out = modText(mod, bipolar(v));
                return true;
            }
            case kStability: case kStabNoise: case kExpression:
                std::snprintf(b, sizeof b, "%d%%", (int)std::lround(v / 127.0f * 100.0f)); out = b; return true;
            case kRamp:
                if (getBool(kDipSync)) { out = kSyncName[syncStep(v)]; return true; }
                std::snprintf(b, sizeof b, rampSeconds(v) < 1.0f ? "%.2f s" : "%.1f s", rampSeconds(v)); out = b; return true;
            case kRecDub: case kPlayStop: case kOneShot: case kUndo: case kRedo: case kErase:
                out = "Tap"; return true;
            case kBXtal: case kBRot: case kBAddr: case kBSkip: case kBGhost: case kBHowl:
                if (v < 0.5f) { out = "Off"; return true; }
                std::snprintf(b, sizeof b, "%d%%", (int)std::lround(v / 127.0f * 100.0f)); out = b; return true;
            default: return false;
        }
    }

private:
    static std::string modText(int mod, float k)
    {
        char b[48];
        const float a = std::fabs(k);
        if (a <= 0.03f) return mod == loopsy::kSwapper ? "dub mute" : "noon";
        switch (mod)
        {
            case loopsy::kSmoothSpeed: case loopsy::kSteppedSpeed: case loopsy::kChromaSpeed:
            {
                const float s = loopsy::speedOf(mod, k);
                if (mod == loopsy::kChromaSpeed) { std::snprintf(b, sizeof b, "%+d st", (int)std::floor(k * 12.0f + 0.5f)); return b; }
                if (std::fabs(s) < 0.005f) return "stop";
                std::snprintf(b, sizeof b, s < 0.0f ? "rev %.2fx" : "%.2fx", std::fabs(s)); return b;
            }
            case loopsy::kDropper:
                if (a > 0.85f) return "crumble";
                std::snprintf(b, sizeof b, k < 0.0f ? "rand %d%%" : "pattern %d%%", (int)std::lround(a * 100.0f)); return b;
            case loopsy::kTrimmer:
            {
                const int steps = (int)std::floor(a * 5.0f + 0.5f);
                if (steps == 0) return "full";
                std::snprintf(b, sizeof b, k < 0.0f ? "1/%d start" : "1/%d end", 1 << steps); return b;
            }
            case loopsy::kScrambler:
                std::snprintf(b, sizeof b, k < 0.0f ? "rand %d%%" : "seq %d%%", (int)std::lround(a * 100.0f)); return b;
            case loopsy::kFilter:
            {
                const float hz = k > 0.0f ? 20.0f * std::pow(300.0f, a) : 20000.0f * std::pow(0.0075f, a);
                if (hz >= 1000.0f) std::snprintf(b, sizeof b, k > 0.0f ? "HP %.1fk" : "LP %.1fk", hz / 1000.0f);
                else std::snprintf(b, sizeof b, k > 0.0f ? "HP %d" : "LP %d", (int)hz);
                return b;
            }
            case loopsy::kPitcher: std::snprintf(b, sizeof b, "%+.1f st", k * 36.0f); return b;
            case loopsy::kStutter:
            {
                const int d = 2 << (int)std::floor(a * 6.0f);
                std::snprintf(b, sizeof b, k < 0.0f ? "1/%d back" : "1/%d next", d); return b;
            }
            case loopsy::kStretcher: std::snprintf(b, sizeof b, "%.2fx", std::pow(2.0f, k * 2.0f)); return b;
            case loopsy::kStopper:
            {
                const float T = 0.15f + 6.0f * (1.0f - a) * (1.0f - a);
                std::snprintf(b, sizeof b, k < 0.0f ? "tape %.1fs" : "fade %.1fs", T); return b;
            }
            case loopsy::kSwapper: return k < 0.0f ? "instant" : "fade";
        }
        return "";
    }

    void command(int p, const loopsy::Controls& c)
    {
        loopsy::Engine& e = *engine_;
        if (p == kRecDub) e.cmdRec(c);
        else if (p == kPlayStop) e.cmdPlayStop(c);
        else if (p == kOneShot) e.cmdOneShot(c);
    }

    void audioReset()
    {
        engine_->resetDsp();
        for (int i = 0; i < kNumParams; ++i) last_[i] = getBool(i);    // a loaded or restored switch fires nothing
        pending_ = -1;
        eraseArmed_ = 0;
        rampPhase_ = 0.0;
        rampMask_ = -1;
        sleepLayers();
    }
    void sleepLayers() { layersAwake_ = false; layersSleepAt_ = get(kLayers); }

    // ---- ramping / expression (the RAMP PARAMETERS dips) -------------------------------------------------------------
    float rampValue(int n, const loopsy::Status& s)
    {
        const int mask = (getBool(kDipLayers) ? 1 : 0) | (getBool(kDipRepeats) ? 2 : 0) | (getBool(kDipStab) ? 4 : 0) |
                         (getBool(kDipModA) ? 8 : 0) | (getBool(kDipModB) ? 16 : 0);
        rampLive_ = mask != 0;
        if (mask != rampMask_) { rampMask_ = mask; rampPhase_ = 0.0; rampHeld_ = -1.0f; }
        if (!rampLive_) return 0.0f;
        float m;
        if (getBool(kExpActive)) m = get(kExpression) / 127.0f;
        else
        {
            double period = rampSeconds(get(kRamp));
            if (getBool(kDipSync) && s.length > 0) period = (double)s.length / sr_ * kSyncMult[syncStep(get(kRamp))];
            const double before = rampPhase_;
            rampPhase_ += (double)n / (double)sr_ / std::max(0.01, period);
            if (rampPhase_ > 1e6) rampPhase_ = std::fmod(rampPhase_, 2.0);
            const bool bounce = getBool(kDipBounce);
            if (getBool(kDipRandom))
            {
                if (std::floor(rampPhase_) != std::floor(before) || rampHeld_ < 0.0f) rampHeld_ = rng_.uni();
                m = rampHeld_;                                          // random steps instead of a smooth line
            }
            else if (bounce)
            {
                const double f = std::fmod(rampPhase_, 2.0);
                m = (float)(f < 1.0 ? f : 2.0 - f);
            }
            else m = (float)std::min(1.0, rampPhase_);
        }
        if (getInt(kDipPolarity) == 1) m = 1.0f - m;
        return m;
    }
    // a knob as the engine sees it: the knob, moved by the ramp / expression when its dip is on
    float eff(int knob, int dip, float m) const
    {
        const float v = get(knob);
        if (!rampLive_ || !getBool(dip)) return v;
        const bool top = getInt(kDipSweep) == 1;
        float end = top ? 127.0f : 0.0f;
        if (getBool(kDipWiggle)) end = top ? std::min(127.0f, v + 14.0f) : std::max(0.0f, v - 14.0f);
        return v + (end - v) * m;
    }

    // ---- screen ---------------------------------------------------------------------------------------------------------
    void publish(const loopsy::Status& s)
    {
        int st = kStEmpty;
        switch (s.state)
        {
            case loopsy::kRecording: st = kStRec; break;
            case loopsy::kPlaying: st = kStPlay; break;
            case loopsy::kDubbing: st = s.oneShot ? kStOneShot : kStDub; break;
            case loopsy::kStopped: st = kStStop; break;
            default: st = kStEmpty;
        }
        const int nl = std::min(8, s.layers), ac = std::min(nl, s.active);
        const int view = nl * (nl + 1) / 2 + ac;
        const int pos = s.length > 0 ? std::min(kPosFrames - 1, (int)((int64_t)s.pos * kPosFrames / s.length)) : 0;
        pubLoop_.store(st, std::memory_order_relaxed);
        pubView_.store(view, std::memory_order_relaxed);
        pubPos_.store(pos, std::memory_order_relaxed);
    }

    void screenLoop()
    {
#if defined(__linux__)
        setpriority(PRIO_PROCESS, (id_t)syscall(SYS_gettid), 10);
#endif
        std::unique_lock<std::mutex> lk(wm_);
        while (!quit_)
        {
            wcv_.wait_for(lk, std::chrono::milliseconds(60));
            if (quit_) break;
            lk.unlock();
            screenTick();
            lk.lock();
        }
    }
    void screenTick()
    {
        const auto age = std::chrono::steady_clock::now() - start_;
        if (age < std::chrono::milliseconds(1500) || !getBool(kLiveScreen)) return;
        auto push = [&](int p, float plain) {
            if (std::fabs(get(p) - plain) < 1e-4f) return;
            set(p, plain);
            notifyHostParameterChanged(p);
        };
        if (modsOffPending_.exchange(false)) { push(kAOn, 0.0f); push(kBOn, 0.0f); }
        push(kStLoop, (float)pubLoop_.load(std::memory_order_relaxed));
        push(kStLayers, (float)pubView_.load(std::memory_order_relaxed));
        push(kStPos, (float)pubPos_.load(std::memory_order_relaxed) / (float)(kPosFrames - 1));
    }

    // ---- programs -----------------------------------------------------------------------------------------------------
    void addPrograms()
    {
        std::vector<float> base((size_t)kNumParams);
        for (int i = 0; i < kNumParams; ++i) base[(size_t)i] = param(i).def;
        auto prog = [&](const char* name, std::initializer_list<std::pair<int, float>> v) {
            std::vector<float> p = base;
            for (auto& kv : v) p[(size_t)kv.first] = kv.second;
            addProgram(name, p);
        };
        prog("Init", {});
        prog("Half-Speed Dubs", { { kModA, 32 }, { kRepeats, 127 } });                       // smooth speed 0.5x
        prog("Tape Ager", { { kMode, 1 }, { kStability, 70 }, { kStabNoise, 50 }, { kRepeats, 118 } });
        prog("Delay Loop", { { kRepeats, 82 }, { kStability, 18 }, { kDipPlayDub, 1 } });
        prog("Pattern Chop", { { kSlotB, 1 }, { kModB, 116 }, { kStability, 10 } });         // scrambler, sequence
        prog("Octave Prints", { { kMode, 1 }, { kDipBankA, 1 }, { kSlotA, 1 }, { kModA, 85 }, { kRepeats, 110 } });
        prog("Dusty Sampler", { { kMode, 2 }, { kSlotB, 2 }, { kModB, 30 }, { kStability, 45 }, { kSmpLoop, 0 } });
        prog("Breathing Layers", { { kDipLayers, 1 }, { kDipBounce, 1 }, { kDipSync, 1 }, { kRamp, 76 } });
        prog("Bent: Ghost Choir", { { kBend, 1 }, { kBGhost, 90 }, { kBXtal, 30 }, { kStability, 30 } });
        prog("Bent: Rotten RAM", { { kBend, 1 }, { kBRot, 80 }, { kBRam, 1 }, { kBAddr, 40 } });
        prog("Bent: Feedback Pet", { { kBend, 1 }, { kBHowl, 70 }, { kBSkip, 35 }, { kSlotB, 2 }, { kModB, 40 } });
    }

    // ---- state ---------------------------------------------------------------------------------------------------------
    std::unique_ptr<loopsy::Engine> engine_;
    std::atomic<bool> wantPrepare_{ true }, wantReset_{ true };
    double preparedSr_ = 48000.0;
    float sr_ = 48000.0f;
    bool last_[kNumParams] = {};
    int pending_ = -1, eraseArmed_ = 0, lastN_ = -1;
    bool layersAwake_ = false;
    float layersSleepAt_ = 127.0f;
    bool modsHold_ = false, holdA_ = false, holdB_ = false;
    // ramp
    double rampPhase_ = 0.0;
    int rampMask_ = -1;
    bool rampLive_ = false;
    float rampHeld_ = -1.0f;
    loopsy::Rng rng_;
    // screen
    std::atomic<int> pubLoop_{ 0 }, pubView_{ 0 }, pubPos_{ 0 };
    std::atomic<bool> modsOffPending_{ false };
    std::chrono::steady_clock::time_point start_;
    std::thread worker_;
    std::mutex wm_;
    std::condition_variable wcv_;
    bool quit_ = false;
};

GC_PLUGIN_ENTRY(Loopsy)
