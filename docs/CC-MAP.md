# Loopsy pedal CC map

Each Loopsy knob holds the MIDI value that the original pedal uses on the same CC (0-127, noon = 64). The source is
the pedal's MIDI manual (default MIDI channel 2). You can send a value from Loopsy to the pedal with no change.

The MPC gives effect plugins no MIDI input and does not send plugin MIDI output. Thus Loopsy cannot control the pedal,
and the pedal cannot control Loopsy. Use this map to make a MIDI track that controls the real pedal with the same
layout, or to map Loopsy's parameters to a controller with MIDI Learn.

| Loopsy parameter | Pedal CC | Values the pedal reads | Loopsy value |
|---|---|---|---|
| Volume | 14 | 0-127 | value |
| Layers | 15 | 0-127 | value |
| Repeats | 16 | 0-127 | value |
| Mod A | 17 | 0-127 | value |
| Stability | 18 | 0-127 | value |
| Mod B | 19 | 0-127 | value |
| Ramp | 20 | 0-127 | value |
| Slot A (1 2 3) | 21 | 1 / 2 / 3 = left / centre / right | 0 / 1 / 2 (send value + 1) |
| Mode (NORM ADD SAMP) | 22 | 1 / 2 / 3 | 0 / 1 / 2 (send value + 1) |
| Slot B (4 5 6) | 23 | 1 / 2 / 3 | 0 / 1 / 2 (send value + 1) |
| Expression | 100 | 0-127 | value |

Pedal transport CCs: 1 Record, 2 Play, 3 Overdub, 4 Stop, 5 Undo, 6 Redo, 7 Erase, 9 One-shot dub. CC 11 values 1-7
do the same. Loopsy's footswitch parameters (Rec/Dub, Play/Stop, One-Shot, Undo, Redo, Erase) act on each change of
value. A button or a Q-Link mapped with MIDI Learn operates them.

These parameters are plugin only and have no pedal CC: Mod A On, Mod B On, Smp Loop, the 16 dip switches, Exp Active,
Stab Noise, Add Assist, Live Screen and the BENT page. Loopsy does not use the pedal's CCs 30 and 31 (save / load and
modifier toggles).
