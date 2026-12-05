// loopsy_params.h - Loopsy's parameter list, its map onto the pedal's MIDI CCs, and the value curves.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN once released (saved projects, the skin, Q-Links and the MPC Sample Knob FX mapping depend
// on it). Only ever append.
//
// Every knob holds the pedal's own MIDI value (0..127, noon = 64), so a plugin value is the CC value the real pedal
// uses (the pedal's MIDI manual: CC 14 Volume, 15 Layers, 16 Repeats, 17 Mod A, 18 Stability, 19 Mod B, 20 Ramp,
// 21-23 the three toggles). docs/CC-MAP.md lists them.

#pragma once

#include <cmath>

namespace loopsyp {

enum P
{
    // --- pedal face ---------------------------------------------------------------------------------------------
    kVolume, kLayers, kRepeats,             // top row of knobs
    kModA, kStability, kModB,               // middle row
    kSlotA, kMode, kSlotB,                  // toggles: 1 2 3 / NORM ADD SAMP / 4 5 6
    kAOn, kBOn,                             // the A / B arcade buttons on the front edge (modifier on/off)
    kRamp,                                  // RAMP (the pedal's VOLUME knob doubles as it; here it has its own knob)
    // --- footswitches and the undo/redo toggle: act on every change of the parameter -----------------------------
    kRecDub, kPlayStop, kOneShot, kUndo, kRedo, kErase,
    kSmpLoop,                               // SAMP: looping on (else one-shot sample player)
    // --- dip switches: EXPRESSION / RAMP PARAMETERS bank (1..8), then the customise bank (1..8) ------------------
    kDipLayers, kDipRepeats, kDipStab, kDipModA, kDipModB, kDipBounce, kDipRandom, kDipWiggle,
    kDipDryKill, kDipClock, kDipPlayDub, kDipBankA, kDipBankB, kDipSync, kDipSweep, kDipPolarity,
    // --- hidden options ---------------------------------------------------------------------------------------------
    kExpression, kExpActive, kStabNoise, kAssist, kLiveScreen,
    // --- read-only, for the screen (written by the screen thread) -------------------------------------------------
    kStLoop, kStLayers, kStPos,
    // --- BENT page: circuit bends, all inert while Bend is down ----------------------------------------------------
    kBXtal, kBRot, kBAddr, kBSkip, kBGhost, kBHowl, kBRam, kBend,
    kNumParams
};

// pedal CC per parameter (-1 = plugin only)
constexpr int kCC[kNumParams] = {
    14, 15, 16, 17, 18, 19, 21, 22, 23, -1, -1, 20,
    -1, -1, -1, -1, -1, -1, -1,
    -1, -1, -1, -1, -1, -1, -1, -1,
    -1, -1, -1, -1, -1, -1, -1, -1,
    100, -1, -1, -1, -1,
    -1, -1, -1,
    -1, -1, -1, -1, -1, -1, -1, -1,
};

enum LoopState { kStEmpty = 0, kStRec, kStPlay, kStDub, kStStop, kStOneShot, kNumLoopStates };
constexpr int kPosFrames = 48;          // Loop Pos is quantised to this many steps (the skin's film strips)
constexpr int kLayerViews = 45;         // n (0..8) layers, k (0..n) playing: index n(n+1)/2 + k

// VOLUME: noon = unity, max about 2x (+6 dB), quieter below noon
inline float volumeGain(float v)
{
    if (v <= 64.0f) { const float t = v / 64.0f; return t * t; }
    return 1.0f + (v - 64.0f) / 63.0f;
}
// REPEATS: how much of the loop survives each pass while overdubbing; max = infinite
inline float repeatsGain(float v)
{
    if (v >= 126.5f) return 1.0f;
    return std::pow(v < 0.0f ? 0.0f : v / 127.0f, 0.4f);
}
// MOD knobs: -1 .. 1 with noon (64) = 0
inline float bipolar(float v)
{
    const float k = (v - 64.0f) / 63.0f;
    return k < -1.0f ? -1.0f : (k > 1.0f ? 1.0f : k);
}
// RAMP with SYNC: multiples / divisions of the loop, as printed round the pedal's VOLUME knob (x32 .. 1 .. /4)
constexpr int kSyncSteps = 11;
constexpr float kSyncMult[kSyncSteps] = { 32, 16, 8, 6, 4, 3, 2, 1, 0.5f, 1.0f / 3.0f, 0.25f };
static const char* const kSyncName[kSyncSteps] = { "x32", "x16", "x8", "x6", "x4", "x3", "x2", "x1", "/2", "/3", "/4" };
inline int syncStep(float v) { int i = (int)std::floor(v / 127.0f * (kSyncSteps - 1) + 0.5f); return i < 0 ? 0 : (i >= kSyncSteps ? kSyncSteps - 1 : i); }
// RAMP free-running: one ramp (or half a bounce) takes 30 s fully counter-clockwise, 0.12 s fully clockwise
inline float rampSeconds(float v) { return 30.0f * std::pow(0.004f, v / 127.0f); }

}  // namespace loopsyp
