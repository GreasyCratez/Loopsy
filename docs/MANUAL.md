# Loopsy manual

Loopsy is a Blooper-style modifier looper insert effect for standalone MPCs. This manual is for version 0.1.0.

Not affiliated with or endorsed by the makers of the original hardware.

## 1. How Loopsy works

Loopsy records the input into a loop. Each overdub is a new layer. Loopsy keeps eight layers, so you can undo and
redo them. When you make a ninth layer, Loopsy merges the two oldest layers into one.

The record head always moves forward at normal speed. Two modifiers (Mod A and Mod B) change the play head or the
sound of the loop. Stability adds tape wear. Volume sets the loop level. The dry input goes to the output with no
change, unless the Dry Kill dip switch is on.

```
input --+------------------------------------------------------------ dry (Dry Kill removes it) --+
        |                                                                                         +-- output
        |  loop memory -> play head (speed, trim, scramble, stutter, stretch, pitch)               |
        |      -> Mod A, then Mod B (drop, filter, swap, stop) -> Stability -> Volume -------------+
        |
        +-> record head -> NORM: layer = old layers x Repeats + input
                           ADD:  layer = what you hear x Repeats + input (the modifiers print into the loop)
```

Loopsy has three modes:

| Mode | What it does |
|---|---|
| NORM | Normal overdub. The modifiers change only what you hear. |
| ADD | Each pass of the overdub records what you hear as a new layer. The modifiers print into the loop. |
| SAMP | Sample player. Rec/Dub records a new sample. Play/Stop plays it again from the start. |

## 2. Pages

| Page | Function key | Contents |
|---|---|---|
| PEDAL | 1 | The pedal face, its front edge, the loop window and the hidden options panel |
| HIDDEN | 2 | The same screen. The Q-Links control the hidden options panel. |
| DIPS | 3 | The two dip switch banks of the pedal's rear edge, with a note for each switch |
| GUIDE | 4 | The twelve modifiers (counter-clockwise, noon, clockwise) and the pedal CC map |
| BENT | 5 | Circuit bends on the looper's board |

Touch and drag a knob to change it. Double-tap a knob to open the large editor. Tap a legend (for example 1 2 3 or
NORM ADD SAMP) to set a toggle, or drag the toggle lever.

### Q-Links

PEDAL and HIDDEN use Q-Link columns: each bank is one column of four controls, and Q-Link 1 is the top control.
DIPS, GUIDE and BENT use Q-Link rows: each bank is one row of controls, left to right. Touch a control to select its
bank.

| Page | Direction | Bank 1 | Bank 2 | Bank 3 | Bank 4 |
|---|---|---|---|---|---|
| PEDAL | Columns | Volume, Mod A, Slot A, Rec/Dub | Layers, Stability, Mode | Repeats, Mod B, Slot B, Play/Stop | Ramp, Mod A On, Mod B On, Smp Loop |
| HIDDEN | Columns | Expression, Exp Active | Stab Noise, Add Assist | One-Shot, Erase | Undo, Redo |
| DIPS | Rows | Polarity, Sweep, Sync, Bank B | Bank A, Play/Dub, Clock Sync, Dry Kill | Wiggle, Random, Bounce, Ramp Mod B | Ramp Mod A, Ramp Stab, Ramp Repeat, Ramp Layers |
| GUIDE | Rows | Mod A, Stability, Mod B, Ramp | | | |
| BENT | Rows | Xtal, Rot, Addr XOR, Skip (top row) | Ghosts, Howl, RAM, Bend (bottom row) | | |

Program Mode Q-Links:

| Q-Links | Controls |
|---|---|
| 13-16 | Volume, Layers, Repeats, Ramp |
| 9-12 | Mod A, Stability, Mod B, Stab Noise |
| 5-8 | Slot A, Mode, Slot B, Expression |
| 1-4 | Rec/Dub, Play/Stop, Mod A On, Mod B On |

## 3. Controls

The knobs have the range 0 to 127. The value is the pedal's MIDI CC value (see [CC-MAP.md](CC-MAP.md)). Noon is 64.

### Pedal face and front edge

| Control | Range | Default | What it does |
|---|---|---|---|
| Volume | 0-127 (-inf to +6 dB) | 64 (0 dB) | Sets the loop level. Noon is unity gain. The dry signal does not change. |
| Layers | 0-127 (%) | 127 | Sets how many layers play, from the bottom layer only (0) to all layers (127). After each new layer, the knob has no effect until you move it. |
| Repeats | 0-127 (%) | 127 (inf) | Sets how much of the loop stays after each overdub pass. 127 keeps all of it. |
| Mod A | 0-127 | 64 | Controls the modifier selected by Slot A. Noon is neutral. |
| Stability | 0-127 (%) | 0 | Adds tape wear: wow, flutter, a darker tone, grit, hiss and drop-outs. |
| Mod B | 0-127 | 64 | Controls the modifier selected by Slot B. Noon is neutral. |
| Slot A | 1, 2, 3 | 1 | Selects the Mod A modifier. |
| Mode | Norm, Add, Samp | Norm | Selects the mode (see section 1). |
| Slot B | 4, 5, 6 | 4 | Selects the Mod B modifier. |
| Mod A On | Off, On | On | Turns Mod A on and off (button A on the front edge). |
| Mod B On | Off, On | On | Turns Mod B on and off (button B on the front edge). |
| Ramp | 0-127 | 64 | Sets the ramp time: 30 s (0) to 0.12 s (127). With the Sync dip on: x32 to /4 loops per ramp. |
| Rec/Dub | footswitch | - | Records, overdubs and plays (table below). |
| Play/Stop | footswitch | - | Plays and stops (table below). |
| Smp Loop | Off (1-SHOT), On (LOOP) | On | In SAMP mode: On plays the sample in a loop, Off plays it one time. |

The footswitches, One-Shot, Undo, Redo and Erase act each time their value changes. A touch, a Q-Link that crosses
the middle or a MIDI CC that crosses the middle presses them one time.

| Loop state | Rec/Dub (NORM, ADD) | Play/Stop (NORM, ADD) |
|---|---|---|
| Empty | Starts recording | No effect |
| Recording | Closes the loop and plays it (or overdubs, with the Play/Dub dip on) | Closes the loop and stops |
| Playing | Starts an overdub | Stops |
| Overdubbing | Ends the overdub and plays | Ends the overdub and stops |
| Stopped | Plays from the start | Plays from the start |

In SAMP mode, Rec/Dub erases the old sample and records a new one. Push Rec/Dub again to close the sample and play
it. Play/Stop plays the sample again from the start.

### Hidden options

| Control | Range | Default | What it does |
|---|---|---|---|
| Expression | 0-127 (%) | 0 | Moves the ramped knobs by hand when Exp Active is on. |
| Exp Active | Off, On | Off | On: Expression controls the ramp, not the ramp clock. |
| Stab Noise | 0-127 (%) | 64 | Sets the hiss level of Stability. |
| Add Assist | Off, On | On | In ADD mode, the print starts from the play head position, so the layers line up. |
| One-Shot | pad | - | Overdubs one pass, then plays. From Stop, it starts the loop first. In ADD mode, the modifiers turn off after the pass. No effect in SAMP mode. |
| Erase | pad | - | Erases the loop. Touch it two times in 1.5 s. |
| Undo | pad | - | During an overdub: cancels the overdub. Else: removes the top layer from playback. |
| Redo | pad | - | Puts back the last layer that Undo removed. A new overdub deletes the removed layers. |
| Live Screen | Off, On | On | On: the loop window and the LEDs show the loop state (about 16 updates per second). Off: no screen updates. |

The pedal face also has UNDO and REDO touch labels beside the mini toggle. They do the same as the pads.

### Loop window (read only)

| Display | What it shows |
|---|---|
| State word | Empty, Rec, Play, Dub, Stop or 1-Shot |
| Ring | The play head position in the loop |
| Layer stack | The number of layers and how many play |
| MOD A / MOD B cards | The selected modifier, its value and if it is on |

The parameters Loop State, Layer View and Loop Pos drive these displays. Do not map them to controls.

### Modifiers

Slot A and Slot B select the modifier. The Bank A and Bank B dip switches select the alternative set.

| Slot | Modifier | Counter-clockwise | Noon | Clockwise |
|---|---|---|---|---|
| 1 | Smooth Speed | Slower, then stop, then reverse to -1x | 1x | Faster, to 2x |
| 2 | Dropper | Random drop-outs | No drop-outs | Drop-outs in a pattern; at maximum the loop crumbles |
| 3 | Trimmer | Plays the start only: 1/2 to 1/32 of the loop | Full loop | Plays the end only: 1/2 to 1/32 |
| 4 | Stepped Speed | 2/3, 1/2, 1/4, then reverse | 1x | 1.5x, 2x, 3x, 4x |
| 5 | Scrambler | Slices in a random order | In order | Slices in a repeated sequence |
| 6 | Filter | Low-pass, 20 kHz down to 150 Hz | Open | High-pass, 20 Hz up to 6 kHz |
| 1 alt | Chroma Speed | Down to -12 semitones (speed and pitch) | Normal | Up to +12 semitones |
| 2 alt | Pitcher | Down to -36 semitones, same length | Normal | Up to +36 semitones, same length |
| 3 alt | Stutter | Repeats what just played (1/2 to 1/128) | Off | Repeats what comes next |
| 4 alt | Stretcher | Slower to 0.25x, same pitch | Normal | Faster to 4x, same pitch |
| 5 alt | Stopper | Tape stop (6 s to 0.15 s) | Off | Fade out (6 s to 0.15 s) |
| 6 alt | Swapper | The loop ducks at once when you overdub | The loop mutes while you overdub | The loop fades out while you overdub |

### Dip switches

| Switch | Bank | What it does when on |
|---|---|---|
| Dry Kill | Customize | Removes the dry signal. Only the loop goes to the output. |
| Clock Sync | Customize | Rec/Dub, Play/Stop and One-Shot wait for the next MPC beat while the MPC plays. |
| Play/Dub | Customize | Closing a recording starts an overdub, not playback. |
| Bank A | Customize | Mod A uses the alternative modifiers (1 alt, 2 alt, 3 alt). |
| Bank B | Customize | Mod B uses the alternative modifiers (4 alt, 5 alt, 6 alt). |
| Sync | Customize | The ramp follows the loop length. Ramp sets x32, x16, x8, x6, x4, x3, x2, x1, /2, /3 or /4 loops per ramp. |
| Sweep | Customize | Bottom: the ramp moves each knob from its value to 0. Top: to 127. |
| Polarity | Customize | Rise: the ramp moves toward the Sweep end. Fall: the ramp moves the other way. |
| Ramp Layers | Expression / Ramp | The ramp moves Layers. |
| Ramp Repeat | Expression / Ramp | The ramp moves Repeats. |
| Ramp Stab | Expression / Ramp | The ramp moves Stability. |
| Ramp Mod A | Expression / Ramp | The ramp moves Mod A. |
| Ramp Mod B | Expression / Ramp | The ramp moves Mod B. |
| Bounce | Expression / Ramp | On: the ramp goes up and down without stopping. Off: one ramp, then it holds. |
| Random | Expression / Ramp | Each ramp period goes to a new random position. |
| Wiggle | Expression / Ramp | The ramp moves each knob by 14 steps only, a small movement. |

The dip switches are plugin parameters. The project and the programs save them.

### BENT page

All bends are off while Bend is down. With Bend down, the output is the same as the stock looper, sample for sample.
The bends are plugin parameters only. They have no pedal CC.

| Control | Range | Default | What it does |
|---|---|---|---|
| Xtal | 0-127 (Off, %) | 0 | The play clock sags and drifts away from the record clock. |
| Rot | 0-127 (Off, %) | 0 | Bit flips go into the loop and stay there. |
| Addr XOR | 0-127 (Off, %) | 0 | The loop jumps around in blocks. |
| Skip | 0-127 (Off, %) | 0 | The play head sticks and repeats. |
| Ghosts | 0-127 (Off, %) | 0 | Layers that you removed with Undo come back in at a low level. |
| Howl | 0-127 (Off, %) | 0 | The output goes back into the loop. |
| RAM | 16, 12, 8 | 16 | Sets how many bits of each loop sample stay. 16 is stock. |
| Bend | Off, On | Off | Turns all bends on. |

## 4. Programs

| Program | Settings |
|---|---|
| Init | All defaults |
| Half-Speed Dubs | Smooth Speed at 0.5x, Repeats at maximum |
| Tape Ager | ADD mode, Stability 55 %, Stab Noise 39 % |
| Delay Loop | Repeats 82 (the loop fades), Stability 14 %, Play/Dub dip on |
| Pattern Chop | Scrambler (slot 5) in a sequence |
| Octave Prints | ADD mode, Pitcher (slot 2 alt) at +12 semitones |
| Dusty Sampler | SAMP mode, one-shot, Filter low-pass, Stability 35 % |
| Breathing Layers | The ramp moves Layers, Bounce and Sync on, x2 loops per ramp |
| Bent: Ghost Choir | Bend on, Ghosts and Xtal |
| Bent: Rotten RAM | Bend on, Rot, Addr XOR and 12-bit RAM |
| Bent: Feedback Pet | Bend on, Howl and Skip, with Filter low-pass |

## 5. Procedures

**Record a loop**

1. Set Mode to NORM.
2. Push Rec/Dub. Recording starts.
3. Push Rec/Dub again at the end of the phrase. The loop closes and plays.

**Add a layer**

1. While the loop plays, push Rec/Dub. The overdub starts.
2. Play the new part.
3. Push Rec/Dub. The overdub ends and the loop plays.
4. To remove the new layer, touch Undo. To put it back, touch Redo.

**Print an octave into the loop**

1. Set Mode to ADD.
2. Set the Bank A dip switch to on. Set Slot A to 2 (Pitcher).
3. Turn Mod A to +12 st.
4. Touch One-Shot. Loopsy records one pass with the octave, then turns the modifiers off.

**Use Loopsy as a sampler**

1. Set Mode to SAMP.
2. Set Smp Loop to 1-SHOT or LOOP.
3. Push Rec/Dub to record. Push Rec/Dub again to stop.
4. Push Play/Stop to play the sample from the start.

**Start and stop on the beat**

1. Set the Clock Sync dip switch to on.
2. Start the MPC sequencer.
3. Push Rec/Dub. Recording starts on the next beat.

**Ramp a knob**

1. Set the Ramp Mod B dip switch to on.
2. Set Sweep to Bottom or Top.
3. Set Bounce to on.
4. Turn Ramp to set the speed. Mod B now moves between its own value and the Sweep end.

**Erase the loop**

1. Touch Erase two times in 1.5 s.

## 6. Limits

* Maximum loop length: 32.8 s at 48 kHz, 35.7 s at 44.1 kHz. The loop is 16-bit stereo.
* Loopsy reserves 20 MB of memory when it loads. When the memory is full, recording stops and the loop closes.
* The project does not save the loop audio. The loop stays in memory until you erase it or remove the plugin.
* No MIDI: the MPC gives effect plugins no MIDI. Map any parameter with MPC MIDI Learn.
* Not done: the pedal's loop save and load slots, CV input and the hold functions of the footswitches.
* The pedal is mono. Loopsy is stereo in and stereo out.
* The pedal uses its Volume knob for Ramp. Loopsy has a separate Ramp knob.
* With Live Screen on, a low-priority thread sends the loop state to the MPC screen. If the MPC becomes unstable,
  set Live Screen to Off first.

## 7. CPU

On a desktop PC, the DSP test runs 78 times faster than real time. The host simulator measured 0.04 % of a 128-frame
block on average. Pitcher and Stretcher use the most CPU. CPU is not measured on an MPC: look at the MPC's CPU meter
when you first use Loopsy.

## 8. Credits

The DSP is original. The Filter modifier uses a TPT state-variable filter, from Andrew Simper's (Cytomic) published
technical papers. Blooper is a trademark of its owner.
