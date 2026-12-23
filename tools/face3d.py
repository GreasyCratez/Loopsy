"""Loopsy's PEDAL / HIDDEN page as a stomp3d scene (0.2.0): the artwork, the hardware, in the flat page's own positions.
Four things on the desk: the baby-blue pedal, its slim front edge, the LOOP WINDOW (a glass display in a navy frame) and the
HIDDEN OPTIONS panel. make_skin.py --scene exports it, tools/stomp3d/bake.py bakes it into tools/chassis/.
MIT, (c) 2026 GreasyCratez.
"""
import math
import os
import random
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "stomp3d"))
import stomp3d  # noqa: E402
import gc_mark  # noqa: E402
import skin  # noqa: E402

SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
K = stomp3d.K
SCALE = .945                             # screen px per flat px (the camera), for live pictures laid over the page

FACE = (12, 6, 472, 616)
EDGE = (500, 6, 126, 616)
WIN = (642, 6, 628, 322)
HID = (642, 342, 628, 280)
STRIP = 156
K1Y, K2Y = 74, 236
KNOB, SMALL = 80, 70
NAME_DY, WIN_DY = 60, 86                 # printed name / value window centres below a big knob's centre
SNAME_DY, SWIN_DY = 48, 74               # the same for a small one
WIN_W, WIN_H = 102, 26
TOG_Y, LEG_Y = 377, 418
LOGO_Y, LED_Y, FS_Y, FS = 469, 511, 566, 72
ECX = EDGE[0] + EDGE[2] // 2
MOD_Y = 196
A_Y, B_Y, AB = 246, 378, 68
SMP_Y = 548
SCR = (WIN[0] + 11, WIN[1] + 11, WIN[0] + WIN[2] - 11, WIN[1] + WIN[3] - 11)       # the glass
RING_C = (SCR[0] + 84, 162)
CARD_Y, CARD_H, CARD_W = 245, 67, 294
CARD_X = (SCR[0] + 6, SCR[2] - 6 - CARD_W)
HCOL = [HID[0] + 80 + 153 * c for c in range(4)]
H1, H2 = 445, 556

BODY, BODY_LO = (178, 212, 226), (150, 190, 208)
EDGE_C, EDGE_LO = (152, 190, 208), (134, 174, 193)
PRINT = (17, 43, 63)
WHITE = (252, 253, 253)
NAVY, NAVY_LO = (40, 68, 90), (28, 50, 68)
FRAME = (54, 84, 106)
HLINE = (160, 204, 222)
HTEXT = (234, 246, 251)
GLASS_T, GLASS_B = (24, 44, 58), (10, 21, 30)
SDIM = (138, 178, 198)
STEXT = (228, 241, 247)
AMBER = (255, 176, 54)
BLUE, PINK = (150, 206, 240), (246, 170, 182)


def rr_mask(size, box, radius):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).rounded_rectangle([v * K for v in box], radius=radius * K, fill=255)
    return m


def logo_mask(size, cx, cy, px, fat):
    """'loopsy' in fat, soft lowercase: the font with a round pen run along its outline."""
    f = ImageFont.truetype(SEMI, int(px * K))
    m = Image.new("L", size, 0)
    d = ImageDraw.Draw(m)
    ws = [f.getlength(c) for c in "loopsy"]
    tr = 2.6 * K
    x = cx * K - (sum(ws) + tr * 5) / 2
    base = cy * K + px * K * .27
    for c, w in zip("loopsy", ws):
        d.text((x, base), c, font=f, fill=255, anchor="ls", stroke_width=int(fat * K), stroke_fill=255)
        x += w + tr
    return m, (sum(ws) + tr * 5) / K


def ink(mask, col, a=255):
    im = Image.new("RGBA", mask.size, tuple(col) + (255,))
    im.putalpha(mask.point(lambda v: v * a // 255))
    return im


def build(widgets):
    sc = stomp3d.Scene(
        slabs=[dict(id="face", rect=list(FACE), height=.95, radius=30, color=BODY, color2=BODY_LO, finish="gloss", bevel=.075,
                    jacks=[[-1, 150], [-1, 300], [1, 150], [1, 300]], dips=[[130, 232], [264, 366]]),
               dict(id="edge", rect=list(EDGE), height=.60, radius=18, color=EDGE_C, color2=EDGE_LO, finish="gloss", bevel=.07),
               dict(id="window", rect=list(WIN), height=.42, radius=22, color=FRAME, color2=(44, 70, 90), finish="satin", bevel=.06),
               dict(id="hidden", rect=list(HID), height=.42, radius=22, color=NAVY, color2=NAVY_LO, finish="satin", bevel=.07)],
        styles={"white": dict(shape="dome", height=.29, skirt=(214, 220, 225), cap_color=(238, 241, 243), cap=.76)},
        lens_off=(46, 60, 72))
    pr = sc.print
    d = pr.d
    cols = [FACE[0] + 80 + STRIP * c for c in range(3)]
    # ---- the pedal
    for col, names in enumerate((("VOLUME", "MOD A"), ("LAYERS", "STABILITY"), ("REPEATS", "MOD B"))):
        for name, ky in zip(names, (K1Y, K2Y)):
            pr.text((cols[col], ky + NAME_DY), name, SEMI, 20, PRINT, track=2.2)
            for k in range(11):                                              # the knob's scale
                a, r = math.radians(-150 + 30 * k), 2.8 if k in (0, 5, 10) else 1.9
                x, y = cols[col] + math.sin(a) * 56, ky - math.cos(a) * 55
                d.ellipse([x - r, y - r, x + r, y + r], fill=PRINT)
    pr.text((cols[2] + 53, K1Y + 39), "\u221e", SEMI, 29, PRINT)
    for c in (0, 2):
        for s, t in ((-1, "minus"), (1, "plus")):
            x, y = cols[c] + s * 50, K2Y - 49
            d.line([(x - 5, y), (x + 5, y)], fill=PRINT, width=3)
            if s > 0:
                d.line([(x, y - 5), (x, y + 5)], fill=PRINT, width=3)
            pr.note("%s sign" % t, (x - 6, y - 6, x + 6, y + 6), None, PRINT)
    x0 = cols[1] + 50
    d.line([(x0 + i * .5, K2Y - 47 + math.sin(i * .5 / 24 * math.tau * 1.5) * 3.6) for i in range(49)], fill=PRINT, width=2.4)
    pr.note("stability wave", (x0 - 1, K2Y - 52, x0 + 25, K2Y - 42), None, PRINT)
    for c in (0, 2):                                                         # rails from each MOD knob's slot toggle
        for s in (-1, 1):
            d.line([(cols[c] + s * 40, TOG_Y), (cols[c] + s * 56, TOG_Y)], fill=(58, 96, 120), width=2.2)
    # the doodles: white hand-drawn print round the word
    lx, ly = cols[0] - 22, LOGO_Y + 2
    pts = []
    for i in range(241):
        t = math.tau * i / 240
        den = 1 + math.sin(t) ** 2
        pts.append((lx + 29 * math.cos(t) / den, ly + 29 * math.sin(t) * math.cos(t) / den - 2 * math.sin(3 * t)))
    d.line(pts, fill=WHITE, width=3.2)
    sx, sy = cols[2] + 22, LOGO_Y - 1
    d.ellipse([sx - 10, sy - 10, sx + 10, sy + 10], outline=WHITE, width=3)
    for k in range(8):
        a = math.tau * k / 8
        d.line([(sx + math.cos(a) * 15.5, sy + math.sin(a) * 15.5), (sx + math.cos(a) * 21.5, sy + math.sin(a) * 21.5)], fill=WHITE, width=3)
    for x, y, s in ((cols[2] - 18, LOGO_Y - 20, 6.5), (cols[2] + 54, LOGO_Y + 20, 5), (cols[0] + 16, LOGO_Y - 20, 5)):
        d.line([(x - s, y), (x + s, y)], fill=WHITE, width=2.4)
        d.line([(x, y - s), (x, y + s)], fill=WHITE, width=2.4)
    rnd = random.Random(19)
    n = 0
    while n < 22:
        x, y, r = FACE[0] + 24 + rnd.random() * 424, LOGO_Y - 28 + rnd.random() * 58, 1.5 + rnd.random() * 1.7
        n += 1
        if abs(x - cols[1]) < 96 or math.hypot(x - sx, y - sy) < 28 or (abs(x - lx) < 36 and abs(y - ly) < 18):
            continue
        d.ellipse([x - r, y - r, x + r, y + r], fill=(236, 245, 249))
    # the word: navy, soft and fat, over its white offset print, raised like a sticker
    m, w = logo_mask(pr.im.size, cols[1], LOGO_Y, 55, 1.2)
    white = Image.new("L", m.size, 0)
    for i in range(9):
        white = ImageChops.lighter(white, ImageChops.offset(m, int((i + 1) * .42 * K), int((i + 1) * .42 * K)))
    pr.im.alpha_composite(ink(white, WHITE))
    pr.im.alpha_composite(ink(m, PRINT))
    pr.raise_mask(ImageChops.lighter(m, white), 60)
    pr.note("loopsy", (cols[1] - w / 2, LOGO_Y - 14, cols[1] + w / 2, LOGO_Y + 15), None, PRINT)
    pr.text((cols[0] - 21, LED_Y), "REC / DUB", SEMI, 17.5, PRINT, track=1, anchor="lm")
    pr.text((cols[2] - 24, LED_Y), "PLAY / STOP", SEMI, 17.5, PRINT, track=.6, anchor="lm")
    pr.text((cols[1], LED_Y + 23), "LOOP", SEMI, 17.5, PRINT, track=2)
    pr.mark(gc_mark, cols[1], 600, 60, PRINT)
    # ---- its front edge
    pr.text((ECX, K1Y + SNAME_DY), "RAMP", SEMI, 19, PRINT, track=2.4)
    pr.text((ECX, MOD_Y), "MODIFIERS", SEMI, 17.5, PRINT, track=1.2)
    pr.text((ECX, A_Y + 49), "MOD A ON", SEMI, 17.5, PRINT, track=1)
    pr.text((ECX, B_Y + 49), "MOD B ON", SEMI, 17.5, PRINT, track=1)
    pr.text((ECX, SMP_Y - 40), "SAMP", SEMI, 18, PRINT, track=2.6)
    for y in (A_Y, B_Y):                                                     # the line from each MOD knob to its button
        d.line([(EDGE[0] + 10, y), (EDGE[0] + 22, y)], fill=(40, 76, 100), width=2.4)
        d.polygon([(EDGE[0] + 28, y), (EDGE[0] + 20, y - 4.5), (EDGE[0] + 20, y + 4.5)], fill=(40, 76, 100))
    # ---- the loop window: glass sunk in its frame
    glass = rr_mask(pr.im.size, SCR, 13)
    grad = Image.new("RGBA", (1, pr.im.height), (0, 0, 0, 255))
    for y in range(pr.im.height):
        t = min(1, max(0, (y / K - SCR[1]) / (SCR[3] - SCR[1])))
        grad.putpixel((0, y), tuple(int(a + (b - a) * t) for a, b in zip(GLASS_T, GLASS_B)) + (255,))
    grad = grad.resize(pr.im.size)
    grad.putalpha(glass)
    pr.im.alpha_composite(grad)
    pr.raise_mask(ImageChops.subtract(rr_mask(pr.im.size, (SCR[0] - 5, SCR[1] - 5, SCR[2] + 5, SCR[3] + 5), 17), glass), 80)
    pr.raise_mask(glass, -90)
    with pr.layer(opacity=.9, blur=3.5, mask=glass) as s:                    # the frame's own shadow on the glass
        s.rounded_rectangle([SCR[0] - 6, SCR[1] - 6, SCR[2] + 6, SCR[3] + 6], radius=18, outline=(2, 6, 10, 255), width=10)
    with pr.layer(opacity=.05, mask=glass) as s:                             # a faint sky in the glass
        s.polygon([(SCR[0] + 250, SCR[1]), (SCR[0] + 400, SCR[1]), (SCR[0] + 210, SCR[3]), (SCR[0] + 60, SCR[3])], fill=(255, 255, 255, 255))
        s.polygon([(SCR[0] + 430, SCR[1]), (SCR[0] + 465, SCR[1]), (SCR[0] + 275, SCR[3]), (SCR[0] + 240, SCR[3])], fill=(255, 255, 255, 255))
    d.rounded_rectangle([SCR[0], SCR[1], SCR[2], SCR[3]], radius=13, outline=(104, 152, 176), width=1.3)
    pr.text((SCR[0] + 16, 38), "LOOP WINDOW", SEMI, 17.5, SDIM, track=2.4, anchor="lm")
    pr.text((SCR[2] - 92, 38), "LIVE SCREEN", SEMI, 17.5, SDIM, track=1.6, anchor="rm")
    pr.text((RING_C[0], RING_C[1] - 11), "loop", SEMI, 25, STEXT, track=1)
    pr.text((RING_C[0], RING_C[1] + 13), "PLAY HEAD", SEMI, 17.5, SDIM, track=.6)
    for x, t, c in zip(CARD_X, ("MOD A", "MOD B"), (BLUE, PINK)):
        with pr.layer(opacity=.09) as s:
            s.rounded_rectangle([x, CARD_Y, x + CARD_W, CARD_Y + CARD_H], radius=11, fill=c + (255,))
        d.rounded_rectangle([x, CARD_Y, x + CARD_W, CARD_Y + CARD_H], radius=11, outline=tuple(int(v * .72) for v in c), width=1.8)
        pr.text((x + 13, CARD_Y + 18), t, SEMI, 17.5, c, track=1.6, anchor="lm")
    # ---- the hidden options
    d.rounded_rectangle([HID[0] + 9, HID[1] + 9, HID[0] + HID[2] - 9, HID[1] + HID[3] - 9], radius=15, outline=(112, 154, 176), width=1.3)
    mid = HID[0] + HID[2] / 2
    pr.text((mid, HID[1] + 21), "HIDDEN OPTIONS", SEMI, 18.5, HTEXT, track=4)
    d.line([(mid - 104, HID[1] + 34), (mid + 104, HID[1] + 34)], fill=AMBER, width=2)
    for c in range(3):
        x = (HCOL[c] + HCOL[c + 1]) / 2
        for y in range(HID[1] + 46, HID[1] + HID[3] - 16, 9):
            d.ellipse([x - 1.1, y, x + 1.1, y + 2.2], fill=(98, 138, 160))
    for c, (t, s) in enumerate((("EXPRESSION", "knobs follow it"), ("STAB NOISE", "ADD lines up layers"),
                                ("TRIGGERS", "tap twice to erase"), ("LAYERS", "8 kept, older merge"))):
        pr.text((HCOL[c], HID[1] + 48), t, SEMI, 18, HTEXT, track=1.6)
        pr.text((HCOL[c], H2 + 46), s, MED, 17.5, HLINE, track=.2)
    # ---- hardware from the live table
    dark = lambda w: w["cx"] > 640  # noqa: E731
    skin.scene(sc, widgets, SEMI, window=lambda w: (18, 34, 46) if dark(w) else (34, 66, 88),
               rim=lambda w: (92, 130, 152) if dark(w) else (226, 238, 243), key=(60, 90, 112))
    sc.toggle("mini", cols[1], FS_Y, (0,), .72)                               # the undo / redo switch springs back to the middle
    for w in widgets:
        k = w["kind"]
        x, y = w.get("x"), w.get("y")
        if k == "pad":
            sc.key(w["param"] + " pad", w["cx"], w["cy"], w["colour"], w["colour"], w=w["w"], h=w["h"], glow=.6, radius=12)
        elif k == "trig":
            sc.live(w["param"] + " legend", x, y, w["w"], w["h"], w["size"], need=stomp3d.text_width(SEMI, w["size"], w["text"], 1.2))
        elif k == "readout":
            sc.live(w["param"] + " readout", x, y, w["w"], w["h"], 21)
    return sc
