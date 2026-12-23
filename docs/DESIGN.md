# Loopsy skin notes

## 3D face (0.2.0, 2026-12-22)

Skin only; `skins/Q-Links.json` is byte-identical to 0.1.2's. PEDAL and HIDDEN are one baked page (`bg_pedal.png`; the old
second background only brightened the HIDDEN OPTIONS title): `tools/face3d.py` holds the artwork and the flat positions,
`tools/stomp3d/` is the family kit (its README has the loop), `tools/chassis/` the checked-in results. Re-bake with
`python tools/stomp3d/bake.py` (Blender 5.1); `build_all.py` never needs Blender.

* Four slabs: the pedal, its front edge, the LOOP WINDOW and the HIDDEN OPTIONS panel. The LOOP WINDOW's glass is printed and
  sunk with the relief map; the live pictures (state, mode, ring, layer stack, modifier names, readouts) are centred on their
  flat places with `ch.centred` and keep the bindings they always had.
* The three LEDs are baked once per colour; `map` in `face_widgets()` says which colour each parameter value shows.
* ONE-SHOT, ERASE, UNDO and REDO are baked keys whose on and off pictures are the same: they act on every touch.
* The small undo / redo switch never moves: it is one baked patch set into the background.
