"""bent_spec.py - Loopsy's BENT page: what goes on the mustard board (drawn by tools/bent_board.py).

The board is the looper's brain: U1 (the loop DSP) on its crystal Y1, the two loop RAMs U2 / U3 that hold the layers,
the codec U4 and the play-head counter U5. A snail sleeps in the copper (its shell is a loop). The bends:
  XTAL      a pot soldered across the crystal                    -> the play clock sags and wanders off the record clock
  ROT       a data line of the loop RAM bridged                  -> bit flips that get written into the loop and stay
  ADDR XOR  alligator clips across RAM address pins               -> the loop jumps around in blocks
  SKIP      two brass body contacts on the play-head counter      -> the head sticks and repeats, like a scratched disc
  GHOSTS    a resistor across the RAM bank select                 -> undone layers leak back in, flickering
  HOWL      a bodge wire from the codec output to its input       -> the loop howls back into itself
  RAM       how many bits of each memory word survive (16 / 12 / 8)
  BEND      the toggle that switches all of it in (down = the stock pedal, bit for bit)

Mustard solder mask, a snail in the copper, REV GC-19. The mustard mask and the snail are registered here, not in
bent_board.py, so that file stays identical in every plugin (Revolver's way).
"""

import math

import bent_board as bb

bb.MASKS.setdefault("mustard", dict(sub=(44, 34, 6), pour=(146, 112, 20), hi=(166, 130, 30), hi2=(204, 166, 52),
                                    hatch=(192, 154, 44), panel=(26, 20, 6), line=(248, 240, 214), dim=(240, 226, 186),
                                    edge=(30, 22, 2), bevel=(176, 140, 40)))

_mascot_mask = bb.mascot_mask


def _snail_mask(kind, x, y, s=1.0):
    """A snail: a spiral shell (a loop) on a long foot, two eye stalks (Loopsy's mascot)."""
    if kind != "snail":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def ell(cx, cy, rx, ry, fill=255):
        ax, ay = T(cx, cy)
        bb._ell(d, ax, ay, rx * s, ry * s, fill)

    def poly(points, fill=255):
        d.polygon(bb.pts([T(*q) for q in points]), fill=fill)

    # the foot: a long soft body from the tail (left) to the head (right)
    poly([(0, 150), (20, 136), (60, 128), (180, 126), (232, 112), (252, 116), (258, 136), (250, 152), (30, 158)])
    ell(240, 124, 22, 20)                                                # head
    for ex, ey in ((236, 60), (258, 72)):                                # eye stalks
        d.line([T(238, 112), T(ex, ey)], fill=255, width=int(bb.P(6 * s)))
        ell(ex, ey, 7, 7)
    # the shell, then a spiral groove cut into it
    ell(122, 74, 74, 66)
    pts_ = []
    for k in range(0, 3 * 360, 12):
        a = math.radians(k)
        r = 6 + 58 * k / (3 * 360.0)
        pts_.append(T(122 + math.cos(a) * r, 76 + math.sin(a) * r * 0.92))
    for p0, p1 in zip(pts_, pts_[1:]):
        d.line([bb.pts([p0])[0], bb.pts([p1])[0]], fill=0, width=int(bb.P(5 * s)))
    ell(122, 76, 4, 4, 0)
    # gold: the spiral drawn again as a line (it is a loop, after all), and a slime trail of dots
    extras.append((pts_[::2], 1.6))
    for k in range(6):
        dots.append((T(-14 - k * 16, 152 + (k % 2) * 3)[0], T(-14 - k * 16, 152 + (k % 2) * 3)[1], (3.4 - k * 0.4) * s))
    return m, extras, dots


bb.mascot_mask = _snail_mask

Y1 = (190, 240)       # crystal
U1 = (420, 300)       # loop DSP
U2 = (700, 252)       # loop RAM A (layers 1-4)
U3 = (700, 360)       # loop RAM B (layers 5-8)
U4 = (938, 300)       # codec
U5 = (480, 424)       # play-head counter


def parts(d, lyr):
    _ = lyr
    bb.dip(d, U1[0], U1[1], 40, 236, 62, ["LOOP DSP", "2 HEADS"], print_size=15)
    bb.silk_text(d, (U1[0] - 118, U1[1] + 36), "U1", 15)
    bb.crystal(d, Y1[0], Y1[1], "24.576")
    bb.silk_text(d, (Y1[0] - 30, Y1[1] - 32), "Y1", 15)
    bb.ceramic(d, Y1[0] - 52, Y1[1] + 40, 10, "22p")
    bb.ceramic(d, Y1[0] + 52, Y1[1] + 40, 10, "22p")
    bb.pot(d, 92, 262, 24, "XTAL")
    bb.dip(d, U2[0], U2[1], 28, 186, 50, ["LOOP RAM A", "LAYERS 1-4"], print_size=13)
    bb.dip(d, U3[0], U3[1], 28, 186, 50, ["LOOP RAM B", "LAYERS 5-8"], print_size=13)
    bb.silk_text(d, (U2[0] - 93, U2[1] - 46), "U2  D0-D15", 13)
    bb.silk_text(d, (U3[0] - 93, U3[1] + 30), "U3  A0-A21  /CS", 13)
    bb.dip(d, U4[0], U4[1], 16, 120, 50, ["CODEC"], print_size=14)
    bb.silk_text(d, (U4[0] - 60, U4[1] + 30), "U4  IN  OUT", 13)
    bb.dip(d, U5[0], U5[1], 14, 124, 38, ["HEAD CNT"], print_size=13)
    bb.silk_text(d, (U5[0] - 62, U5[1] + 24), "U5", 13)
    bb.body_contact(d, 572, 412)
    bb.body_contact(d, 622, 412)
    bb.resistor(d, 800, 880, 306)                      # GHOSTS: across the bank select
    bb.silk_text(d, (822, 284), "R13", 13)
    bb.electrolytic(d, 1086, 410, 16, "C4 220u")
    bb.film_box(d, 560, 210, 46, 20, "100n")


def on_tape(d, lyr):
    _ = lyr
    for x in (717, 801, 885):                          # RAM: three bits of wire taped over the data lines
        bb.leads(d, (x - 16, 448), (x + 16, 448), 2.4)
        bb.solder_joint(d, x - 16, 448, 4)
        bb.solder_joint(d, x + 16, 448, 4)


PRODUCT = "Loopsy"
TABS = ["PEDAL", "HIDDEN", "DIPS", "GUIDE", "BENT"]
ACTIVE = 4
DEMO = {"Xtal": (0.3, "30 %"), "Rot": (0.45, "45 %"), "Addr XOR": (0.0, "Off"), "Skip": (0.25, "25 %"),
        "Ghosts": (0.6, "60 %"), "Howl": (0.2, "20 %"), "RAM": (1, ""), "Bend": (1, "")}

SPEC = dict(
    mask="mustard",
    title="LOOPSY",
    rev="REV GC-19",
    mascot=("snail", 1012, 162, 0.6),
    seed=19,
    top=[
        dict(kind="knob", param="Xtal", name="Xtal", to=(92, 238), pad_dx=139),
        dict(kind="knob", param="Rot", name="Rot", to=(640, 226)),
        dict(kind="knob", param="Addr XOR", name="Addr XOR", to=(760, 226)),
        dict(kind="knob", param="Skip", name="Skip", to=(597, 392), path=[(1122, 152), (1122, 180), (624, 180), (597, 207), (597, 392)]),
    ],
    bottom=[
        dict(kind="knob", param="Ghosts", name="Ghosts", to=(840, 330), path=[(162, 476), (162, 470), (800, 470), (840, 430), (840, 330)]),
        dict(kind="knob", param="Howl", name="Howl", to=(938, 330), path=[(482, 476), (482, 462), (938, 462), (938, 330)]),
        dict(kind="seg", param="RAM", name="RAM", options=["16", "12", "8"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(Y1[0] + 30, Y1[1]), (270, 240), (290, 260), (300, 280)],          # Y1 -> U1
        [(540, 284), (580, 284), (600, 264), (606, 264)],                    # U1 <-> RAM A
        [(540, 316), (580, 316), (600, 352), (606, 352)],                    # U1 <-> RAM B
        [(794, 252), (840, 252), (878, 290)],                                # RAM -> codec
        [(470, 332), (470, 404)],                                            # U1 -> head counter
    ],
    parts=parts,
    tape=[(815, 446, 236, 40, 0.6, 31)],
    on_tape=on_tape,
    wires=[
        ((108, 262), (140, 214), (164, 210), (Y1[0] - 28, Y1[1]), (240, 200, 40)),       # XTAL pot across Y1
        ((584, 412), (584, 380), (530, 380), (U5[0] + 40, U5[1] - 18), (236, 236, 236)),   # skip contacts -> counter
        ((996, 300), (1060, 300), (1060, 330), (U4[0] + 40, U4[1] + 26), (60, 160, 236)),  # HOWL: codec out -> in
    ],
    leads=[((620, 228), (780, 228), -60, -120, (220, 40, 40), 60)],
    glue=[(560, 208, 18, 12)],
    kapton=[(420, 360, 34, 16, 18, 21)],
    sticker=(1176, 330),
    notes=[
        (40, 170, "lick the crystal", 19, -3),
        (560, 156, "rotten bits", 19, -2),
        (760, 172, "jumpy", 18, 4),
        (520, 452, "stuck head", 19, -3),
        (790, 392, "ghosts leak", 19, 3),
        (1000, 360, "howl-round", 19, -4),
        (1120, 448, "flip it", 20, -5),
    ],
    arrows=[[(150, 186), (130, 214), (108, 240)]],
    skulls=[(1238, 408, 9)],
    stars=[(40, 230), (1244, 446)],
    tag=(1000, 436),
    legend=(72, 404),  mark_w=90,
)
