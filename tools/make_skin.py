#!/usr/bin/env python3
"""Loopsy skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

Five tabs (function keys):
  PEDAL   the powder-blue pedal drawn upright, as it sits on the floor: three strips (VOLUME / MOD A / 1 2 3 / REC-DUB,
          LAYERS / STABILITY / NORM ADD SAMP, REPEATS / MOD B / 4 5 6 / PLAY-STOP) and its front edge (RAMP, the A and B
          modifier buttons, SAMP looping). Each strip is one Q-Link column, top to bottom (the house rule for pedal
          recreations). To the right the LOOP WINDOW (state, play-head ring, layer stack, the two modifiers) and under it
          the HIDDEN OPTIONS panel.
          Since 0.2.0 this page is a 3D render: tools/face3d.py holds the artwork and the flat positions, tools/stomp3d/
          bakes them into tools/chassis/, and this script lays the live controls and the live screen over it.
  HIDDEN  the same screen; the Q-Links now drive the hidden panel's four columns.
  DIPS    the rear edge: two red 8-way dip switch banks (CUSTOMIZE, EXPRESSION / RAMP PARAMETERS), four Q-Link rows of
          four adjacent switches.
  GUIDE   the twelve modifiers as clay cards (what each does counter-clockwise, at noon and clockwise), the CC map,
          and one Q-Link row (MOD A, STABILITY, MOD B, RAMP) to play with while reading.
  BENT    the circuit-bent board (tools/bent_board.py + tools/bent_spec.py), shared look across GreasyCratez.

One layout table per page drives both TUI.json and the preview renders, so the previews show the geometry the MPC gets
(text is approximate: the MPC draws labels in Titillium Web).

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>]
"""
import argparse
import json
import math
import os
import random
import shutil
import sys
from contextlib import contextmanager

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import bent_board  # noqa: E402
import bent_spec   # noqa: E402
import face3d      # noqa: E402  the PEDAL / HIDDEN page as a 3D scene (tools/stomp3d)
import stomp3d     # noqa: E402
import skin        # noqa: E402  (tools/stomp3d/skin.py)

CHASSIS = os.path.join(HERE, "chassis")
CH = None           # stomp3d.Chassis, loaded in main()

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/loopsy_params.h (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Volume", "Layers", "Repeats", "Mod A", "Stability", "Mod B", "Slot A", "Mode", "Slot B", "Mod A On", "Mod B On",
          "Ramp",
          "Rec/Dub", "Play/Stop", "One-Shot", "Undo", "Redo", "Erase", "Smp Loop",
          "Ramp Layers", "Ramp Repeat", "Ramp Stab", "Ramp Mod A", "Ramp Mod B", "Bounce", "Random", "Wiggle",
          "Dry Kill", "Clock Sync", "Play/Dub", "Bank A", "Bank B", "Sync", "Sweep", "Polarity",
          "Expression", "Exp Active", "Stab Noise", "Add Assist", "Live Screen",
          "Loop State", "Layer View", "Loop Pos",
          "Xtal", "Rot", "Addr XOR", "Skip", "Ghosts", "Howl", "RAM", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
CHOICES = {"Slot A": ["1", "2", "3"], "Mode": ["Norm", "Add", "Samp"], "Slot B": ["4", "5", "6"],
           "Sweep": ["Bottom", "Top"], "Polarity": ["Rise", "Fall"],
           "Loop State": ["Empty", "Rec", "Play", "Dub", "Stop", "1-Shot"], "RAM": ["16", "12", "8"]}
BOOLS = ["Mod A On", "Mod B On", "Smp Loop", "Ramp Layers", "Ramp Repeat", "Ramp Stab", "Ramp Mod A", "Ramp Mod B",
         "Bounce", "Random", "Wiggle", "Dry Kill", "Clock Sync", "Play/Dub", "Bank A", "Bank B", "Sync",
         "Exp Active", "Add Assist", "Live Screen", "Bend"]
TRIGGERS = ["Rec/Dub", "Play/Stop", "One-Shot", "Undo", "Redo", "Erase"]   # act on every touch: both images the same
POS_FRAMES, LAYER_VIEWS, STATES = 48, 45, 6

# the modifiers, as the engine numbers them: (channel B ? 3 : 0) + (alt bank ? 6 : 0) + slot
MODS = ["SMOOTH SPEED", "DROPPER", "TRIMMER", "STEPPED SPEED", "SCRAMBLER", "FILTER",
        "CHROMA SPEED", "PITCHER", "STUTTER", "STRETCHER", "STOPPER", "SWAPPER"]


def H(name):
    return "Parameter %d" % P[name]


# ------------------------------------------------------------------------------------------------------------------
# Palette (from photos of the pedal: powder-blue box, navy print, white knobs, red dips)
# ------------------------------------------------------------------------------------------------------------------
BODY_HI = (196, 224, 236)
BODY = (174, 208, 222)
BODY_LO = (148, 186, 204)
PRINT = (34, 66, 88)          # navy print
PRINT_SOFT = (58, 96, 120)
WHITE_PRINT = (250, 252, 252)
SCREEN_TOP, SCREEN_BOT = (22, 40, 54), (12, 24, 34)
SCREEN_LINE = (92, 140, 166)
SCREEN_TEXT = (226, 240, 246)
SCREEN_DIM = (138, 178, 198)
HID_TOP, HID_BOT = (40, 70, 92), (26, 48, 66)
HID_LINE = (150, 196, 216)
HID_TEXT = (230, 244, 250)
DIP_RED = (195, 73, 62)
DIP_RED_HI = (220, 100, 86)
DIP_RED_LO = (140, 40, 36)
REC_RED = (255, 72, 58)
PLAY_GREEN = (96, 236, 140)
DUB_AMBER = (255, 176, 54)
SHOT_CYAN = (110, 220, 255)
BG_TOP, BG_BOT = (30, 48, 60), (12, 20, 28)
# clay-toy pastels, one per layer / modifier card
CLAY = [(246, 170, 182), (250, 200, 150), (246, 226, 140), (164, 224, 190), (150, 206, 240), (198, 176, 236),
        (240, 146, 128), (194, 214, 160), (255, 214, 214), (176, 230, 226), (232, 196, 232), (250, 236, 190)]
W, HT = 1280, 628
SS = 4

# ------------------------------------------------------------------------------------------------------------------
# Geometry
# ------------------------------------------------------------------------------------------------------------------
# (the PEDAL / HIDDEN page lives in tools/face3d.py)
EDGE_KNOB = 70                                # the flat knobs of the GUIDE page
VAL_H = 22


def font(path, size):
    return ImageFont.truetype(path, size)


def rgba(rgb, a=255):
    return tuple(rgb[:3]) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """Text with letter spacing. anchor 'mm' = centred on xy, 'lm' = left, 'rm' = right."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35 if anchor[1] == "m" else xy[1]
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def rotated_text(text, fnt, fill, track=1.5, pad=4):
    """Text rotated 90 degrees counter-clockwise (reads bottom to top), as an RGBA image."""
    tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    widths = [tmp.textlength(ch, font=fnt) for ch in text]
    total = int(sum(widths) + track * (len(text) - 1)) + 2 * pad
    asc, desc = fnt.getmetrics()
    im = Image.new("RGBA", (total, asc + desc + 2 * pad), (0, 0, 0, 0))
    tracked(ImageDraw.Draw(im), (pad, pad), text, fnt, fill, track, anchor="lt")
    return im.rotate(90, expand=True, resample=Image.BICUBIC)


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def radial(size, inner, outer, centre=(0.5, 0.5), power=1.0):
    im = Image.new("RGB", (size, size))
    px = im.load()
    cx, cy = centre[0] * size, centre[1] * size
    r = size / 2
    for y in range(size):
        for x in range(size):
            px[x, y] = mix(inner, outer, min(1.0, math.hypot(x - cx, y - cy) / r) ** power)
    return im


def linear(w, h, c1, c2, angle_deg=90):
    """Linear gradient; 90 = top to bottom, 0 = left to right."""
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    proj = [x * dx + y * dy for x, y in ((0, 0), (w, 0), (0, h), (w, h))]
    lo, hi = min(proj), max(proj)
    # build with a 1-D ramp and resize: fast enough for full-screen gradients
    if abs(dx) < 1e-6 or abs(dy) < 1e-6:
        n = h if abs(dx) < 1e-6 else w
        ramp = Image.new("RGB", (1, n) if abs(dx) < 1e-6 else (n, 1))
        px = ramp.load()
        for i in range(n):
            t = i / max(1, n - 1)
            if (dy < 0) or (dx < 0):
                t = 1 - t
            px[(0, i) if abs(dx) < 1e-6 else (i, 0)] = mix(c1, c2, t)
        return ramp.resize((w, h), Image.BILINEAR)
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            px[x, y] = mix(c1, c2, (x * dx + y * dy - lo) / (hi - lo))
    return im


@contextmanager
def soft(im):
    """Translucent drawing that blends (ImageDraw on an RGBA image replaces pixels instead of blending)."""
    layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
    yield ImageDraw.Draw(layer)
    im.alpha_composite(layer)


def circle_mask(size, r, cx=None, cy=None):
    m = Image.new("L", (size, size), 0)
    cx = size / 2 if cx is None else cx
    cy = size / 2 if cy is None else cy
    ImageDraw.Draw(m).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    return m


# ------------------------------------------------------------------------------------------------------------------
# Hardware pieces
# ------------------------------------------------------------------------------------------------------------------
def knob_strip(size, frames=127, sweep=300.0):
    """The pedal's knob: a white knurled cap with a navy-black pointer line, fixed top-left lighting."""
    big = size * SS
    c, cy = big / 2, big * 0.48
    base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([big * 0.06, big * 0.10, big * 0.96, big * 1.0], fill=(10, 30, 44, 130))
    base = Image.alpha_composite(base, sh.filter(ImageFilter.GaussianBlur(big * 0.035)))
    # knurled skirt: light-grey gradient with fine grooves all round
    rim_r = big * 0.46
    base.paste(linear(big, big, (252, 252, 250), (168, 174, 178), 55), (0, 0), circle_mask(big, rim_r, c, cy))
    d = ImageDraw.Draw(base)
    for k in range(72):
        a = 2 * math.pi * k / 72
        r0, r1 = rim_r * 0.80, rim_r * 0.99
        lit = math.cos(a + 2.3)
        col = (250, 252, 252, 255) if lit > 0.2 else ((122, 130, 138, 255) if lit < -0.2 else (186, 192, 196, 255))
        d.line([(c + math.cos(a) * r0, cy + math.sin(a) * r0), (c + math.cos(a) * r1, cy + math.sin(a) * r1)], fill=col, width=SS)
    d.ellipse([c - rim_r, cy - rim_r, c + rim_r, cy + rim_r], outline=(110, 120, 128, 230), width=int(SS * 1.2))
    # top face: soft white dome
    top_r = big * 0.35
    base.paste(radial(big, (255, 255, 255), (214, 220, 224), centre=(0.42, 0.38), power=1.1), (0, 0), circle_mask(big, top_r, c, cy))
    d = ImageDraw.Draw(base)
    d.ellipse([c - top_r, cy - top_r, c + top_r, cy + top_r], outline=(150, 160, 166, 200), width=int(SS * 1.0))
    d.arc([c - top_r - SS * 2, cy - top_r - SS * 2, c + top_r + SS * 2, cy + top_r + SS * 2], 190, 330, fill=(255, 255, 255, 160), width=SS * 2)
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        v = fi / (frames - 1)
        ang = math.radians(-90 - sweep / 2 + sweep * v)
        im = base.copy()
        dd = ImageDraw.Draw(im)
        # the pointer: a navy line running from the centre over the skirt to the edge, like the pedal's knobs
        p0 = (c + math.cos(ang) * top_r * 0.10, cy + math.sin(ang) * top_r * 0.10)
        p1 = (c + math.cos(ang) * rim_r * 0.97, cy + math.sin(ang) * rim_r * 0.97)
        w_ = int(big * 0.045)
        dd.line([p0, p1], fill=rgba(mix(PRINT, (0, 0, 0), 0.45)), width=w_)
        for p in (p0, p1):
            dd.ellipse([p[0] - w_ / 2, p[1] - w_ / 2, p[0] + w_ / 2, p[1] + w_ / 2], fill=rgba(mix(PRINT, (0, 0, 0), 0.45)))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def label_button(text, on, w, h, fg, hi, size=15):
    """A printed legend that lights up when its position is selected (touch to select)."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    if on:
        d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=h * SS // 2 - SS, fill=rgba(hi, 240))
        col = (255, 255, 255, 255)
    else:
        col = rgba(fg)
    tracked(d, (w * SS / 2, h * SS / 2), text, font(FONT_SEMI, size * SS), col, track=1.2 * SS)
    return downsample(big, w, h)


def pill_button(text, on, w, h, colour, ink_off=None, size=None):
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=h * SS / 2 - SS,
                        fill=rgba(colour) if on else (255, 255, 255, 22), outline=rgba(colour), width=int(SS * 2))
    tracked(d, (w * SS / 2, h * SS / 2), text, font(FONT_SEMI, int((size or h * 0.44) * SS)),
            (18, 34, 46, 255) if on else rgba(ink_off or colour), track=SS * 1.2)
    return downsample(big, w, h)


def dip_switch(on, w, h):
    """One slot of a red dip switch bank: a dark recess with a white slider (ON = slider up, as printed on the pedal)."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    bw, bh = w * SS, h * SS
    d.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=SS * 4, fill=rgba(DIP_RED_LO))
    d.rounded_rectangle([SS * 2, SS * 2, bw - SS * 2, bh - SS * 2], radius=SS * 3, fill=(100, 22, 20, 255))
    sh = int(bh * 0.46)
    y0 = SS * 3 if on else bh - SS * 3 - sh
    d.rounded_rectangle([SS * 4, y0 + SS * 2, bw - SS * 4, y0 + sh + SS * 2], radius=SS * 3, fill=(60, 8, 10, 160))
    d.rounded_rectangle([SS * 4, y0, bw - SS * 4, y0 + sh], radius=SS * 3, fill=(248, 246, 244, 255))
    for k in range(3):
        yy = y0 + sh * (0.35 + 0.15 * k)
        d.line([(SS * 8, yy), (bw - SS * 8, yy)], fill=(200, 196, 196, 255), width=SS)
    return downsample(big, w, h)


# ------------------------------------------------------------------------------------------------------------------
# Loop window film strips (bound to the read-only status parameters the plugin's screen thread updates)
# ------------------------------------------------------------------------------------------------------------------
STATE_W, STATE_H = 300, 56
STATE_WORDS = [("EMPTY", SCREEN_DIM, "press REC / DUB"), ("RECORDING", REC_RED, "press again to close the loop"),
               ("PLAYING", PLAY_GREEN, "REC / DUB adds a layer"), ("OVERDUB", DUB_AMBER, "layering on top"),
               ("STOPPED", SCREEN_TEXT, "PLAY / STOP to resume"), ("ONE-SHOT", SHOT_CYAN, "playing it once")]


def state_strip():
    strip = Image.new("RGBA", (STATE_W, STATE_H * STATES), (0, 0, 0, 0))
    for k, (word, col, hint) in enumerate(STATE_WORDS):
        big = Image.new("RGBA", (STATE_W * SS, STATE_H * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(big)
        cy = STATE_H * SS * 0.33
        r = SS * 7
        if k:
            glow = Image.new("RGBA", big.size, (0, 0, 0, 0))
            ImageDraw.Draw(glow).ellipse([SS * 16 - r * 2, cy - r * 2, SS * 16 + r * 2, cy + r * 2], fill=rgba(col, 150))
            big = Image.alpha_composite(big, glow.filter(ImageFilter.GaussianBlur(SS * 4)))
            d = ImageDraw.Draw(big)
        d.ellipse([SS * 16 - r, cy - r, SS * 16 + r, cy + r], fill=rgba(col) if k else None, outline=rgba(col), width=SS * 2)
        tracked(d, (SS * 30, cy), word, font(FONT_SEMI, SS * 30), rgba(col), track=SS * 3, anchor="lm")
        tracked(d, (SS * 31, STATE_H * SS * 0.78), hint, font(FONT_MED, SS * 17), rgba(SCREEN_DIM), track=SS * 0.4, anchor="lm")
        strip.paste(downsample(big, STATE_W, STATE_H), (0, k * STATE_H))
    return strip


MODE_W, MODE_H = 132, 36
MODE_COLS = [(150, 206, 240), (246, 200, 120), (246, 170, 182)]


def mode_strip():
    strip = Image.new("RGBA", (MODE_W, MODE_H * 3), (0, 0, 0, 0))
    for k, t in enumerate(("NORM", "ADD", "SAMP")):
        strip.paste(pill_button(t, True, MODE_W, MODE_H, MODE_COLS[k]), (0, k * MODE_H))
    return strip


RING = 154


def ring_strip():
    """The play head going round the loop: a dim track, a lit arc from the top to the head, a bright head."""
    strip = Image.new("RGBA", (RING, RING * POS_FRAMES), (0, 0, 0, 0))
    big = RING * SS
    c = big / 2
    r = big * 0.40
    base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(base)
    d.ellipse([c - r, c - r, c + r, c + r], outline=rgba(SCREEN_LINE, 90), width=SS * 9)
    for k in range(16):
        a = 2 * math.pi * k / 16 - math.pi / 2
        d.line([(c + math.cos(a) * r * 1.13, c + math.sin(a) * r * 1.13), (c + math.cos(a) * r * 1.20, c + math.sin(a) * r * 1.20)],
               fill=rgba(SCREEN_DIM, 200 if k % 4 == 0 else 90), width=SS * (3 if k % 4 == 0 else 2))
    for fi in range(POS_FRAMES):
        im = base.copy()
        dd = ImageDraw.Draw(im)
        t = fi / POS_FRAMES
        if fi:
            dd.arc([c - r, c - r, c + r, c + r], -90, -90 + 360 * t, fill=rgba(PLAY_GREEN, 230), width=SS * 9)
        a = 2 * math.pi * t - math.pi / 2
        hx, hy = c + math.cos(a) * r, c + math.sin(a) * r
        glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([hx - SS * 18, hy - SS * 18, hx + SS * 18, hy + SS * 18], fill=(255, 255, 255, 170))
        im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(SS * 6)))
        dd = ImageDraw.Draw(im)
        dd.ellipse([hx - SS * 9, hy - SS * 9, hx + SS * 9, hy + SS * 9], fill=(255, 255, 255, 255))
        # loop start flash
        if fi < 2:
            dd.ellipse([c - SS * 12, c - r - SS * 30, c + SS * 12, c - r - SS * 6], fill=rgba(DUB_AMBER, 230))
        strip.paste(downsample(im, RING, RING), (0, fi * RING))
    return strip


STACK_W, STACK_H = 372, 150


def stack_strip():
    """Layer View: n layers kept (0..8), k of them playing (the rest undone): the stack as clay slabs."""
    strip = Image.new("RGBA", (STACK_W, STACK_H * LAYER_VIEWS), (0, 0, 0, 0))
    bw, slab, gap = 236, 12, 3
    x0 = 6
    for n in range(9):
        for k in range(n + 1):
            idx = n * (n + 1) // 2 + k
            big = Image.new("RGBA", (STACK_W * SS, STACK_H * SS), (0, 0, 0, 0))
            d = ImageDraw.Draw(big)
            for i in range(8):
                y1 = (STACK_H - 6 - i * (slab + gap)) * SS
                y0 = y1 - slab * SS
                xa, xb = (x0 + i * 4) * SS, (x0 + bw - i * 4) * SS
                if i < k:
                    col = CLAY[i]
                    d.rounded_rectangle([xa, y0 + SS * 2, xb, y1 + SS * 2], radius=SS * 6, fill=(0, 0, 0, 120))
                    d.rounded_rectangle([xa, y0, xb, y1], radius=SS * 6, fill=rgba(col))
                    d.rounded_rectangle([xa + SS * 3, y0 + SS * 2, xb - SS * 3, y0 + SS * 6], radius=SS * 2, fill=rgba(mix(col, (255, 255, 255), 0.45)))
                elif i < n:
                    # undone: a dashed outline, ready for REDO
                    for xx in range(int(xa), int(xb), SS * 12):
                        d.line([(xx, y0), (min(xb, xx + SS * 6), y0)], fill=rgba(CLAY[i], 200), width=SS * 2)
                        d.line([(xx, y1), (min(xb, xx + SS * 6), y1)], fill=rgba(CLAY[i], 200), width=SS * 2)
                    d.line([(xa, y0), (xa, y1)], fill=rgba(CLAY[i], 200), width=SS * 2)
                    d.line([(xb, y0), (xb, y1)], fill=rgba(CLAY[i], 200), width=SS * 2)
                else:
                    d.rounded_rectangle([xa, y0, xb, y1], radius=SS * 6, fill=rgba(SCREEN_LINE, 26))
            tx = (x0 + bw + 26) * SS
            tracked(d, (tx, STACK_H * SS * 0.34), str(k), font(FONT_SEMI, SS * 64), rgba(SCREEN_TEXT), track=0, anchor="lm")
            tracked(d, (tx + SS * 44, STACK_H * SS * 0.40), "/ 8", font(FONT_SEMI, SS * 22), rgba(SCREEN_DIM), track=SS, anchor="lm")
            tracked(d, (tx, STACK_H * SS * 0.70), "LAYERS", font(FONT_SEMI, SS * 18), rgba(SCREEN_DIM), track=SS * 2.5, anchor="lm")
            undone = n - k
            if undone:
                tracked(d, (tx, STACK_H * SS * 0.87), "%d to redo" % undone, font(FONT_MED, SS * 18), rgba(DUB_AMBER), track=SS * .5, anchor="lm")
            strip.paste(downsample(big, STACK_W, STACK_H), (0, idx * STACK_H))
    return strip


NAME_W, NAME_H = 250, 34


def modname_strip(names, colour):
    strip = Image.new("RGBA", (NAME_W, NAME_H * len(names)), (0, 0, 0, 0))
    for k, t in enumerate(names):
        big = Image.new("RGBA", (NAME_W * SS, NAME_H * SS), (0, 0, 0, 0))
        tracked(ImageDraw.Draw(big), (SS * 2, NAME_H * SS / 2), t, font(FONT_SEMI, SS * 26), rgba(colour), track=SS * 1.6, anchor="lm")
        strip.paste(downsample(big, NAME_W, NAME_H), (0, k * NAME_H))
    return strip


def onoff_strip(colour):
    """2 frames: bypassed / active, for the modifier cards (follows Mod A On / Mod B On)."""
    w, h = 104, 25
    strip = Image.new("RGBA", (w, h * 2), (0, 0, 0, 0))
    for k in range(2):
        strip.paste(pill_button("ACTIVE" if k else "BYPASSED", bool(k), w, h, colour if k else SCREEN_DIM, size=16.5), (0, k * h))
    return strip


# ------------------------------------------------------------------------------------------------------------------
# Backgrounds
# ------------------------------------------------------------------------------------------------------------------
def enclosure(im, x0, y0, w, h, top, bot, outline, radius=28):
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 3, y0 + 6, x0 + w + 3, y0 + h + 6], radius=radius, fill=(0, 0, 0, 130))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(7)))
    body = linear(w, h, top, bot, 90).convert("RGBA")
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    im.paste(body, (x0, y0), m)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([x0, y0, x0 + w - 1, y0 + h - 1], radius=radius, outline=rgba(outline, 200), width=2)
    d.rounded_rectangle([x0 + 3, y0 + 3, x0 + w - 4, y0 + h - 4], radius=radius - 3, outline=(255, 255, 255, 50), width=1)
    return m


def draw_pedal_tab():
    """The baked page, with the undo / redo switch (it never moves) set on it."""
    im = CH.background()
    st, _, box = CH.patch("tog", "mini")
    im.alpha_composite(st, tuple(box[:2]))
    return im


# --- DIPS ---------------------------------------------------------------------------------------------------------
DIP_W, DIP_H, DIP_PITCH = 50, 100, 60
DIP_Y = 232
# the rear edge: left block CUSTOMIZE, right block EXPRESSION / RAMP PARAMETERS, switches 8 .. 1 left to right
DIP_BANKS = [
    ("CUSTOMIZE", ["Polarity", "Sweep", "Sync", "Bank B", "Bank A", "Play/Dub", "Clock Sync", "Dry Kill"],
     ["POLARITY", "SWEEP", "SYNC", "BANK B", "BANK A", "PLAY/DUB", "CLOCK", "DRY KILL"]),
    ("EXPRESSION / RAMP", ["Wiggle", "Random", "Bounce", "Ramp Mod B", "Ramp Mod A", "Ramp Stab", "Ramp Repeat", "Ramp Layers"],
     ["WIGGLE", "RANDOM", "BOUNCE", "MOD B", "MOD A", "STABILITY", "REPEATS", "LAYERS"]),
]
BLOCK_W = 8 * DIP_PITCH + 22
BLOCK_X = [(W - 2 * BLOCK_W - 60) // 2, (W - 2 * BLOCK_W - 60) // 2 + BLOCK_W + 60]


def dip_x(bank, k):
    return BLOCK_X[bank] + 11 + k * DIP_PITCH + (DIP_PITCH - DIP_W) // 2


DIP_NOTES = [
    ("DRY KILL", "No dry signal: the loop only (wet-only send / return use)"),
    ("CLOCK", "REC / DUB and PLAY / STOP wait for the next MPC beat"),
    ("PLAY/DUB", "Closing a recording goes straight into overdub, not play"),
    ("BANK A / B", "Swap MOD A / MOD B to their second bank of three modifiers"),
    ("SYNC", "RAMP follows the loop: x32 .. x1 .. /4 loops per ramp"),
    ("SWEEP / POL", "B / T: the knob sets the bottom or top.  RISE / FALL: direction"),
    ("LAYERS ..", "Knobs that RAMP moves (or EXPRESSION, when EXP ACTIVE is on)"),
    ("MOD A / B", "The modifier knobs ramp too: sweeps, slow-downs, filter moves"),
    ("BOUNCE", "On: up and down forever.  Off: one ramp, then hold"),
    ("RANDOM", "Each ramp lands on a new random value"),
    ("WIGGLE", "A small random wobble on every ramped knob"),
    ("SAVED", "Dips are plugin parameters: saved with the project and presets"),
]


def draw_dips_tab():
    im = linear(W, HT, BODY_HI, BODY_LO, 90).convert("RGBA")
    d = ImageDraw.Draw(im, "RGBA")
    # navy line art: the rear edge as a long rounded panel with its jacks
    d.rounded_rectangle([18, 96, W - 18, 434], radius=26, outline=rgba(PRINT, 200), width=3)
    tracked(d, (W / 2, 32), "DIP SWITCHES", font(FONT_SEMI, 26), rgba(PRINT), track=5)
    tracked(d, (W / 2, 62), "THE PEDAL'S REAR EDGE  •  TOUCH A SWITCH OR TURN A Q-LINK", font(FONT_MED, 14), rgba(PRINT_SOFT), track=2)
    lab = font(FONT_SEMI, 15)
    for b, (bank, _, legends) in enumerate(DIP_BANKS):
        bx = BLOCK_X[b]
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle([bx + 4, DIP_Y - 18 + 8, bx + BLOCK_W + 4, DIP_Y + DIP_H + 26 + 8], radius=8, fill=(20, 0, 0, 120))
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)))
        body = linear(BLOCK_W, DIP_H + 44, DIP_RED_HI, DIP_RED, 90).convert("RGBA")
        m = Image.new("L", body.size, 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, body.size[0] - 1, body.size[1] - 1], radius=8, fill=255)
        im.paste(body, (bx, DIP_Y - 18), m)
        d = ImageDraw.Draw(im, "RGBA")
        d.rounded_rectangle([bx, DIP_Y - 18, bx + BLOCK_W - 1, DIP_Y + DIP_H + 25], radius=8, outline=rgba(DIP_RED_LO), width=2)
        tracked(d, (bx + 12, DIP_Y - 9), "ON", font(FONT_SEMI, 10), (255, 230, 224, 230), track=1, anchor="lm")
        d.polygon([(bx + 31, DIP_Y - 6), (bx + 39, DIP_Y - 6), (bx + 35, DIP_Y - 13)], fill=(255, 230, 224, 230))
        for k in range(8):
            x = dip_x(b, k)
            tracked(d, (x + DIP_W / 2, DIP_Y + DIP_H + 13), str(8 - k), font(FONT_SEMI, 14), (255, 230, 224, 240), track=0)
            t = rotated_text(legends[k], lab, rgba(PRINT), track=1.6)
            im.alpha_composite(t, (int(x + DIP_W / 2 - t.width / 2), DIP_Y - 26 - t.height))
        d = ImageDraw.Draw(im, "RGBA")
        # bank caption with a bracket under the block
        yy = DIP_Y + DIP_H + 58
        d.line([(bx + 8, yy - 8), (bx + 8, yy), (bx + BLOCK_W - 8, yy), (bx + BLOCK_W - 8, yy - 8)], fill=rgba(PRINT), width=2)
        tracked(d, (bx + BLOCK_W / 2, yy + 20), bank, font(FONT_SEMI, 18), rgba(PRINT), track=4)
        if b == 0:
            # the RISE / FALL and B / T boxes, as printed beside the pedal's dips
            for k, txt in ((0, "RISE / FALL"), (1, "B / T")):
                xx = dip_x(b, k) + DIP_W / 2
                d.rounded_rectangle([xx - 28, DIP_Y + DIP_H + 30, xx + 28, DIP_Y + DIP_H + 46], radius=5, fill=rgba(WHITE_PRINT))
                tracked(d, (xx, DIP_Y + DIP_H + 38), txt, font(FONT_SEMI, 10), rgba(PRINT), track=0.5)
    # notes, in two columns
    nf, bf = font(FONT_MED, 14), font(FONT_SEMI, 14)
    y0 = 452
    for i, (k, txt) in enumerate(DIP_NOTES):
        col, row = i // 6, i % 6
        x = 40 + col * 624
        y = y0 + row * 27
        d.rounded_rectangle([x - 6, y - 3, x + 96, y + 19], radius=6, fill=rgba(PRINT, 230))
        tracked(d, (x + 45, y + 8), k, bf, rgba(WHITE_PRINT), track=1)
        d.text((x + 106, y), txt, font=nf, fill=rgba(PRINT))
    return im


# --- GUIDE --------------------------------------------------------------------------------------------------------
GUIDE_KNOB = 70
GUIDE_Y = 84
GUIDE_X = [96, 286, 476, 666]
GUIDE = [
    # (bank caption, name, ccw, noon, cw)
    ("A1", "SMOOTH SPEED", "slower, stop, then reverse", "normal speed", "faster, up to 2x"),
    ("A2", "DROPPER", "random drop-outs", "no drops", "patterned drops; max = crumble"),
    ("A3", "TRIMMER", "keep the start: 1/2 .. 1/32", "the whole loop", "keep the end: 1/2 .. 1/32"),
    ("B4", "STEPPED SPEED", "2/3, 1/2, 1/4, then reverse", "normal speed", "1.5x, 2x, 3x, 4x"),
    ("B5", "SCRAMBLER", "random slice order", "in order", "a repeating sequence"),
    ("B6", "FILTER", "low-pass sweep down", "open", "high-pass sweep up"),
    ("A1 alt", "CHROMA SPEED", "down 12 semitones", "normal", "up 12 semitones (tape)"),
    ("A2 alt", "PITCHER", "down 3 octaves, same length", "normal", "up 3 octaves, same length"),
    ("A3 alt", "STUTTER", "repeat what just played", "off", "repeat what comes next"),
    ("B4 alt", "STRETCHER", "slower, pitch kept (1/4x)", "normal", "faster, pitch kept (4x)"),
    ("B5 alt", "STOPPER", "tape stop (wind-down)", "off", "fade out"),
    ("B6 alt", "SWAPPER", "loop ducks when you play", "mutes loop while dubbing", "loop fades out under you"),
]
CARD_W, CARD_H = 216, 128
CARD_X0, CARD_Y0 = 16, 202


def draw_guide_tab():
    im = linear(W, HT, BG_TOP, BG_BOT, 90).convert("RGBA")
    enclosure(im, 8, 6, 910, 176, BODY_HI, BODY_LO, PRINT_SOFT, radius=20)
    d = ImageDraw.Draw(im, "RGBA")
    for x, t in zip(GUIDE_X, ("MOD A", "STABILITY", "MOD B", "RAMP")):
        tracked(d, (x, GUIDE_Y + GUIDE_KNOB // 2 + 10), t, font(FONT_SEMI, 15), rgba(PRINT), track=2)
    tracked(d, (836, 40), "MODIFIER", font(FONT_SEMI, 18), rgba(PRINT), track=3)
    tracked(d, (836, 62), "FIELD GUIDE", font(FONT_SEMI, 18), rgba(PRINT), track=3)
    for i, line in enumerate(("1 2 3: MOD A", "4 5 6: MOD B", "BANK dips:", "the alt cards")):
        tracked(d, (836, 96 + i * 18), line, font(FONT_MED, 13), rgba(PRINT_SOFT), track=1)
    # the twelve clay cards
    for i, (cap, name, ccw, noon, cw) in enumerate(GUIDE):
        col, row = i % 4, i // 4
        x = CARD_X0 + col * (CARD_W + 10)
        y = CARD_Y0 + row * (CARD_H + 10)
        clay = CLAY[i]
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle([x + 3, y + 5, x + CARD_W + 3, y + CARD_H + 5], radius=18, fill=(0, 0, 0, 120))
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(4)))
        body = linear(CARD_W, CARD_H, mix(clay, (255, 255, 255), 0.35), mix(clay, (0, 0, 0), 0.08), 90).convert("RGBA")
        m = Image.new("L", body.size, 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, CARD_W - 1, CARD_H - 1], radius=18, fill=255)
        im.paste(body, (x, y), m)
        d = ImageDraw.Draw(im, "RGBA")
        with soft(im) as sd:
            sd.rounded_rectangle([x + 8, y + 4, x + CARD_W - 9, y + 12], radius=4, fill=(255, 255, 255, 80))
        d = ImageDraw.Draw(im, "RGBA")
        tracked(d, (x + 12, y + 20), name, font(FONT_SEMI, 17), (24, 36, 46, 255), track=1.4, anchor="lm")
        tracked(d, (x + CARD_W - 12, y + 20), cap, font(FONT_SEMI, 11), (24, 36, 46, 170), track=1, anchor="rm")
        f = font(FONT_MED, 13)
        for k, (sym, txt) in enumerate((("↶", ccw), ("●", noon), ("↷", cw))):
            yy = y + 48 + k * 26
            d.ellipse([x + 10, yy - 9, x + 28, yy + 9], fill=(24, 36, 46, 200))
            tracked(d, (x + 19, yy), ("<" if k == 0 else ("o" if k == 1 else ">")), font(FONT_SEMI, 12), rgba(clay), track=0)
            d.text((x + 36, yy - 9), txt, font=f, fill=(24, 36, 46, 255))
    # CC map
    enclosure(im, 930, 6, 342, HT - 12, SCREEN_TOP, SCREEN_BOT, SCREEN_LINE, radius=20)
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, (1101, 30), "PEDAL CC MAP", font(FONT_SEMI, 18), rgba(SCREEN_TEXT), track=3)
    tracked(d, (1101, 50), "VALUE = THE PLUGIN'S 0-127 VALUE", font(FONT_MED, 11), rgba(SCREEN_DIM), track=1.5)
    rows = [("14", "VOLUME"), ("15", "LAYERS"), ("16", "REPEATS"), ("17", "MOD A"), ("18", "STABILITY"), ("19", "MOD B"),
            ("20", "RAMP"), ("21", "1 2 3 (slot A)"), ("22", "NORM ADD SAMP"), ("23", "4 5 6 (slot B)"), ("100", "EXPRESSION"),
            ("—", "footswitches, dips and"), ("", "hidden options: map any"), ("", "parameter with MPC MIDI"),
            ("", "Learn; all are automatable")]
    cf, nf = font(FONT_SEMI, 14), font(FONT_MED, 14)
    for i, (c, n) in enumerate(rows):
        y = 70 + i * 36
        if c:
            d.rounded_rectangle([948, y, 1000, y + 26], radius=6, fill=rgba(SCREEN_LINE, 60))
            tracked(d, (974, y + 13), c, cf, rgba(SCREEN_TEXT), track=0.5)
        d.text((1012, y + 4), n, font=nf, fill=rgba(SCREEN_TEXT, 230))
    return im


# ------------------------------------------------------------------------------------------------------------------
# Layout tables: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
def face_widgets():
    """PEDAL / HIDDEN tabs (the same screen), in FLAT page positions: tools/face3d.py builds the 3D scene from this table and
    placed() moves every control to where it landed. Pictures laid over the page (legend, trig, img, pill, readout) have
    their size in screen pixels and are centred on their flat centre."""
    F, wg = face3d, []
    cols = [F.FACE[0] + 80 + F.STRIP * c for c in range(3)]

    def knob(p, x, y, size, dy):
        wg.append(dict(kind="knob", param=p, cx=x, cy=y, wy=y + dy, size=size, style="white", ww=F.WIN_W, wh=F.WIN_H))

    def over(kind, p, cx, cy, w, h, **kw):
        wg.append(dict(kind=kind, param=p, cx=cx, cy=cy, x=cx - w / 2, y=cy - h / 2, w=w, h=h, **kw))

    for col, ps in enumerate((("Volume", "Mod A"), ("Layers", "Stability"), ("Repeats", "Mod B"))):
        for p, ky in zip(ps, (F.K1Y, F.K2Y)):
            knob(p, cols[col], ky, F.KNOB, F.WIN_DY)
    # the three toggles, with touchable legends under each
    for col, p, legends in ((0, "Slot A", ("1", "2", "3")), (1, "Mode", ("NORM", "ADD", "SAMP")), (2, "Slot B", ("4", "5", "6"))):
        wg.append(dict(kind="lever", param=p, cx=cols[col], cy=F.TOG_Y, pos=(-1, 0, 1)))
        lw = 36 if col != 1 else 54
        for k, t in enumerate(legends):
            over("legend", p, cols[col] + (k - 1) * lw, F.LEG_Y, lw - 2, 27, idx=k, n=3, img="lg_%s_%d" % (p.replace(" ", "").lower(), k),
                 text=t, fg=PRINT, hi=PRINT, size=19 if col != 1 else 18, track=0.6)
    # LEDs: record (follows Loop State: Empty Rec Play Dub Stop 1-Shot), loop start (Loop Pos), play (Loop State).
    # map = the baked colour (0 = dark) of each value
    wg.append(dict(kind="led", id="Rec LED", param="Loop State", cx=cols[0] - 44, cy=F.LED_Y, colors=[REC_RED, DUB_AMBER], strip="led_rec.png",
                   frames=STATES, map=[0, 1, 0, 2, 0, 0]))
    wg.append(dict(kind="led", id="Start LED", param="Loop Pos", cx=cols[1], cy=F.LED_Y, colors=[(255, 250, 240)], r=6.5, strip="led_pos.png",
                   frames=POS_FRAMES, map=[1 if k < 2 else 0 for k in range(POS_FRAMES)]))
    wg.append(dict(kind="led", id="Play LED", param="Loop State", cx=cols[2] - 44, cy=F.LED_Y, colors=[PLAY_GREEN, SHOT_CYAN], strip="led_play.png",
                   frames=STATES, map=[0, 0, 1, 1, 0, 2]))
    # footswitches (act on every press)
    wg.append(dict(kind="stomp", param="Rec/Dub", cx=cols[0], cy=F.FS_Y, size=F.FS))
    wg.append(dict(kind="stomp", param="Play/Stop", cx=cols[2], cy=F.FS_Y, size=F.FS))
    # the mini toggle's two sides: touch UNDO / REDO
    for s, (p, t) in zip((-1, 1), (("Undo", "UNDO"), ("Redo", "REDO"))):
        over("trig", p, cols[1] + s * 48, F.FS_Y, 54, 28, img="lg_%s" % p.lower(), text=t, size=18)
    # front edge
    knob("Ramp", F.ECX, F.K1Y, F.SMALL, F.SWIN_DY)
    for p, t, y, c in (("Mod A On", "A", F.A_Y, CLAY[4]), ("Mod B On", "B", F.B_Y, CLAY[0])):
        wg.append(dict(kind="button", param=p, cx=F.ECX, cy=y, size=F.AB, text=t, sizes=[31], lit=c, glow=.34, pure=1.15, color=mix(c, (44, 62, 76), .74), ink=(214, 228, 236),
                       ink_on=(20, 40, 54), on="btn_%s_on.png" % t.lower(), off="btn_%s_off.png" % t.lower()))
    wg.append(dict(kind="lever", param="Smp Loop", cx=F.ECX, cy=F.SMP_Y, pos=(-1, 1)))
    for k, (t, x, w) in enumerate((("1-SHOT", -28, 57), ("LOOP", 31, 48))):
        over("legend", "Smp Loop", F.ECX + x, F.SMP_Y + 42, w, 26, idx=k, n=2, img="lg_smp_%d" % k, text=t, fg=PRINT, hi=PRINT, size=17, track=0.3)
    # loop window
    s = F.SCALE
    over("img", "Loop State", F.SCR[0] + 176 + STATE_W / s / 2, 76, STATE_W, STATE_H, strip="st_state.png", frames=STATES)
    over("img", "Mode", F.SCR[2] - 12 - MODE_W / s / 2, 82, MODE_W, MODE_H, strip="st_mode.png", frames=3)
    over("pill", "Live Screen", F.SCR[2] - 48, 38, 68, 27, img="pill_live", text="ON", colour=SCREEN_LINE)
    over("img", "Loop Pos", F.RING_C[0], F.RING_C[1], RING, RING, strip="st_ring.png", frames=POS_FRAMES)
    over("img", "Layer View", F.SCR[0] + 184 + STACK_W / s / 2, 164, STACK_W, STACK_H, strip="st_stack.png", frames=LAYER_VIEWS)
    for ch, xx in zip("AB", F.CARD_X):
        slot = "Slot " + ch
        for alt in (0, 1):
            over("img", slot, xx + 11 + NAME_W / s / 2, F.CARD_Y + 46, NAME_W, NAME_H, strip="st_mod%s%d.png" % (ch.lower(), alt), frames=3,
                 when=("Bank " + ch, alt))
        over("img", "Mod %s On" % ch, xx + F.CARD_W - 10 - 104 / s / 2, F.CARD_Y + 18, 104, 25, strip="st_on%s.png" % ch.lower(), frames=2)
        over("readout", "Mod " + ch, xx + F.CARD_W - 128 - 92 / s / 2, F.CARD_Y + 18, 92, 26)
    # hidden panel
    knob("Expression", F.HCOL[0], F.H1, F.SMALL, F.WIN_DY - 33)
    knob("Stab Noise", F.HCOL[1], F.H1, F.SMALL, F.WIN_DY - 33)
    for c, p, t, n in ((0, "Exp Active", "EXP ACTIVE", "exp"), (1, "Add Assist", "ADD ASSIST", "assist")):
        wg.append(dict(kind="button", param=p, cx=F.HCOL[c], cy=F.H2, w=126, h=48, text=t, sizes=[20], lit=HID_LINE, glow=.34, pure=1.15, color=(44, 74, 96), ink=HID_TEXT,
                       ink_on=(16, 36, 50), on="pill_%s_on.png" % n, off="pill_%s_off.png" % n))
    for c, y, p, t, sub, colour in ((2, F.H1, "One-Shot", "ONE-SHOT", "play it once", SHOT_CYAN), (2, F.H2, "Erase", "ERASE", "tap twice", mix(REC_RED, (255, 214, 206), .16)),
                                    (3, F.H1, "Undo", "UNDO", "peel a layer", CLAY[4]), (3, F.H2, "Redo", "REDO", "put it back", CLAY[3])):
        wg.append(dict(kind="pad", param=p, cx=F.HCOL[c], cy=y, w=132, h=68, img="pad_%s" % p.replace("-", "").lower(), text=t, sub=sub, colour=colour))
    return wg


def placed(ch):
    """The table on the baked page. img, pill, trig, pad and readout are this plugin's own kinds: only their place changes."""
    out = skin.place(ch, face_widgets())
    for w in out:
        if w["kind"] in ("img", "pill", "trig", "readout"):
            w["x"], w["y"] = ch.centred(w["cx"], w["cy"], w["w"], w["h"])
        elif w["kind"] == "led":                                             # keep the glow inside the Q-Link frame
            x, y, bw, bh = w["box"]
            w["box"] = [x + bw // 2 - LED_R, y + bh // 2 - LED_R, 2 * LED_R, 2 * LED_R]
        elif w["kind"] == "pad":
            w["x"], w["y"], w["w"], w["h"] = key_box(ch, w["param"] + " pad", w["w"], w["h"])
        elif w["kind"] == "button" and "w" in w:
            w["box"] = key_box(ch, w["param"], w["w"], w["h"])
    return out


def key_box(ch, id, w, h):
    """A key's touch cell: the key and a hair round it, so it stays inside its Q-Link frame (the baked patch is wider)."""
    x, y = ch.a["keys"][id]
    bw, bh = int(w * face3d.SCALE) + 8, int(h * face3d.SCALE) + 14
    return [int(round(x - bw / 2)), int(round(y - bh / 2)), bw, bh]


def key_cut(im, patch, box):
    """The part of a baked key's picture inside key_box, with a soft edge."""
    x, y = box[0] - patch[0], box[1] - patch[1]
    im = im.crop((x, y, x + box[2], y + box[3]))
    edge = Image.new("L", im.size, 0)
    ImageDraw.Draw(edge).rectangle([1, 1, im.width - 2, im.height - 2], fill=255)
    im.putalpha(ImageChops.multiply(im.getchannel("A"), edge.filter(ImageFilter.GaussianBlur(1))))
    return im


LED_R = 17


def led_strip(ch, w):
    """The baked LED cut to its bezel and near glow with a soft edge; w["map"] = the baked colour (0 = dark) of each value."""
    st, n, box = ch.patch("led", w["id"])
    cx, cy, s = box[2] // 2, box[3] // 2, 2 * LED_R
    edge = Image.new("L", (s * SS, s * SS), 0)
    ImageDraw.Draw(edge).ellipse([2.5 * SS, 2.5 * SS, (s - 2.5) * SS, (s - 2.5) * SS], fill=255)
    edge = downsample(edge.filter(ImageFilter.GaussianBlur(1.3 * SS)), s, s)
    out = Image.new("RGBA", (s, s * w["frames"]), (0, 0, 0, 0))
    for k, c in enumerate(w["map"]):
        im = stomp3d.frame(st, c, n).crop((cx - LED_R, cy - LED_R, cx + LED_R, cy + LED_R))
        im.putalpha(ImageChops.multiply(im.getchannel("A"), edge))
        out.paste(im, (0, k * s))
    return out


def pad_face(ch, w):
    """A baked coloured key with its two lines of words (the same picture on and off: it acts on every touch)."""
    st, n, box = ch.patch("key", w["param"] + " pad")
    im = stomp3d.frame(st, 0, n).copy()                                    # the paint itself, never neon
    kx, ky = ch.a["keys"][w["param"] + " pad"]
    ink = (14, 32, 44)
    big = Image.new("RGBA", (im.width * SS, im.height * SS), ink + (0,))
    d = ImageDraw.Draw(big)
    x, y = (kx - box[0]) * SS, (ky - box[1]) * SS
    tracked(d, (x, y - 9 * SS), w["text"], font(FONT_SEMI, 22 * SS), rgba(ink), track=1.4 * SS)
    tracked(d, (x, y + 12 * SS), w["sub"], font(FONT_SEMI, 17 * SS), rgba(ink), track=.3 * SS)
    im.alpha_composite(downsample(big, im.width, im.height))
    return key_cut(im, box, [w["x"], w["y"], w["w"], w["h"]])


def dips_widgets():
    wg = []
    for b, (_, params, _) in enumerate(DIP_BANKS):
        for k, p in enumerate(params):
            wg.append(dict(kind="dip", param=p, x=dip_x(b, k), y=DIP_Y, w=DIP_W, h=DIP_H))
    return wg


def guide_widgets():
    wg = []
    for x, p in zip(GUIDE_X, ("Mod A", "Stability", "Mod B", "Ramp")):
        wg.append(dict(kind="knob", param=p, cx=x, cy=GUIDE_Y, size=GUIDE_KNOB, strip="knob_edge.png", pill=34, vcol=PRINT))
    return wg


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
FONT_NAME = "Titillium Web"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", handle="Data"):
    return Obj([("version", 1),
                ("textStyle", obj(("version", 1),
                                  ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                                  ("colour", colour), ("justification", just), ("case", "Original"))),
                ("type", kind), ("handleName", handle)])


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(qlink=True):
    a = []
    if qlink:
        a.append(action("Mouse Down", "Q-Link", "Data", ""))
    a.append(action("Double Click", "Show Overlay", "Data", "knob overlay"))
    a.append(action("Enter Pressed", "Show Overlay", "Data", "knob overlay"))
    return a


def cell_size(wd):
    return max(wd["size"] + 30, 104), wd["size"] + wd["pill"] + VAL_H


def cell_name(wd):
    return "knob_%s_%d_%d_%s" % (wd["strip"].split(".")[0], wd["size"], wd["pill"], argb(wd["vcol"]))


def knob_cell_def(wd):
    """Knob + value readout. The printed name and the value pill are in the background."""
    size = wd["size"]
    w, h = cell_size(wd)
    kx = (w - size) // 2
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], 127), "%d 0 %d %d" % (kx, size, size), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(wd["vcol"]), 19.0), "%d %d %d %d" % ((w - 96) // 2, size + wd["pill"] - 1, 96, VAL_H),
                      "No", "Show", "Always")]
    return component_definition(acts(), children, "00000000")


def readout_def(w, h, colour):
    children = [entry("value", "Label", label("Value", argb(colour), 21.0, just="right verticallyCentred"), "0 0 %d %d" % (w, h),
                      "No", "Show", "Always")]
    return component_definition([], children, "00000000", ignore_mouse=True)


def collect_defs(widgets):
    defs = {}
    for wd in widgets:
        if skin.baked(wd):
            continue
        if wd["kind"] == "knob":
            defs.setdefault(cell_name(wd), knob_cell_def(wd))
        elif wd["kind"] == "readout":
            defs.setdefault("readout_%d_%d" % (wd["w"], wd["h"]), readout_def(wd["w"], wd["h"], SCREEN_TEXT))
    return defs


def children_for(widgets):
    ch = []
    for wd in widgets:
        p = wd["param"]
        remap = [("Data", H(p))]
        k = wd["kind"]
        if skin.baked(wd):
            ch.append(skin.entry_for(wd, H, remap))
        elif k == "knob":
            cw, chh = cell_size(wd)
            ch.append(entry(p, cell_name(wd), obj(("version", 1), ("handleName", "Data")),
                            "%d %d %d %d" % (wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2, cw, chh), "Yes", "Hide", "Always", remap=remap))
        elif k == "legend":
            ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", wd["idx"], wd["n"]),
                            "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        elif k in ("pill", "trig", "pad"):
            ch.append(entry(p + " " + k, "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", 1, 1),
                            "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        elif k == "img":
            x, y, w, h = wd["x"], wd["y"], wd["w"], wd["h"]
            strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                        ("numFrames", wd["frames"]), ("handleName", "Data"))
            inv = None
            if wd.get("when"):
                bank, idx = wd["when"]
                inv = ["IndexedEnabling/%d/2/%s" % (idx, H(bank))]
            ch.append(entry("%s %s %d" % (p, wd["strip"].split(".")[0], len(ch)), "Image", strip, "%d %d %d %d" % (x, y, w, h), "No",
                            "Show" if inv else "Hide", "Always", remap=remap, invalidating=inv))
        elif k == "readout":
            ch.append(entry(p + " readout", "readout_%d_%d" % (wd["w"], wd["h"]), obj(("version", 1), ("handleName", "Data")),
                            "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        elif k == "dip":
            ch.append(entry(p, "Button", button_data("dip_on.png", "dip_off.png", 1, 1),
                            "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
    return ch


def face_qrects(face):
    """One frame per Q-Link column, taking in the LEDs and the + / - / wave signs printed beside the knobs."""
    pedal = [w if w["kind"] != "led" else dict(w, param=w["id"]) for w in face if w["cx"] < 640]
    for w in face:
        for s in {"Mod A": (-57, 57), "Mod B": (-57, 57), "Stability": (76,)}.get(w["param"], ()) if w["kind"] == "knob" else ():
            x, y = CH.at(w["cx"] + s, w["cy"] - 49)
            pedal.append(dict(w, cell=[int(x), int(y), 1, 1]))
    extra = (["Rec LED"], ["Undo", "Redo", "Start LED"], ["Play LED"], [])
    return [skin.qrect(pedal, c + e, pad=4, ch=CH) for c, e in zip(FACE_COLS, extra)]


def hidden_qrects(face):
    """One frame per hidden column, from its heading to its note (all four the same height)."""
    F, out = face3d, []
    for x in F.HCOL:
        a, b = CH.at(x - 73, F.HID[1] + 38.5), CH.at(x + 73, F.H2 + 57)
        c = CH.at(x - 73, F.H2 + 57)
        d = CH.at(x + 73, F.HID[1] + 38.5)
        x0, x1 = min(a[0], c[0]), max(b[0], d[0])
        out.append("%d %d %d %d" % (x0, a[1], x1 - x0, b[1] - a[1]))
    return out


def dip_qrect(g):
    b, k0 = g // 2, (g % 2) * 4
    x0 = dip_x(b, k0) - 6
    x1 = dip_x(b, k0 + 3) + DIP_W + 6
    return "%d %d %d %d" % (x0, DIP_Y - 6, x1 - x0, DIP_H + 12)


def guide_qrect():
    return "%d %d %d %d" % (GUIDE_X[0] - 80, GUIDE_Y - 44, GUIDE_X[3] - GUIDE_X[0] + 160, 140)


def build_tui(bgnames, face):
    dips, guide = dips_widgets(), guide_widgets()
    defs = skin.defs(face, SCREEN_TEXT)
    for wl in (face, guide):
        defs.update(collect_defs(wl))
    defs = list(defs.items())
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), "ff0c1822")))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), "ff0c1822")))
    tabs = []
    for name, fk, bg, widgets, rects in (("PEDAL", 0, bgnames[0], face, face_qrects(face)),
                                         ("HIDDEN", 1, bgnames[0], face, hidden_qrects(face)),
                                         ("DIPS", 2, bgnames[1], dips, [dip_qrect(g) for g in range(4)]),
                                         ("GUIDE", 3, bgnames[2], guide, [guide_qrect()])):
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", 0),
                        ("componentDefinition", component_definition([], children_for(widgets), "ff0c1822", bg_image=bg)),
                        ("qlinkBoundsData", rects)))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 4), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, "ff0c1822", bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    replacements = [obj(("key", H(n)), ("value", list(c))) for n, c in CHOICES.items()]
    replacements += [obj(("key", H(n)), ("value", ["Off", "On"])) for n in BOOLS]
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


FACE_COLS = [["Volume", "Mod A", "Slot A", "Rec/Dub"], ["Layers", "Stability", "Mode"], ["Repeats", "Mod B", "Slot B", "Play/Stop"],
             ["Ramp", "Mod A On", "Mod B On", "Smp Loop"]]
HIDDEN_COLS = [["Expression", "Exp Active"], ["Stab Noise", "Add Assist"], ["One-Shot", "Erase"], ["Undo", "Redo"]]


def build_qlinks():
    def qmap(cols=None, rows=None):
        m = {}
        if cols:
            for c, params in enumerate(cols):
                for r, p in enumerate(params):
                    m[13 + c - 4 * r] = P[p]
        else:
            for r, params in enumerate(rows):
                for c, p in enumerate(params):
                    m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    dips = [DIP_BANKS[0][1][0:4], DIP_BANKS[0][1][4:8], DIP_BANKS[1][1][0:4], DIP_BANKS[1][1][4:8]]
    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(cols=FACE_COLS))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(cols=HIDDEN_COLS))),
               obj(("Tab", 3), ("SubTab", 1), ("Bank Direction", "RowTopDown"), ("Q-Links", qmap(rows=dips))),
               obj(("Tab", 4), ("SubTab", 1), ("Bank Direction", "RowTopDown"),
                   ("Q-Links", qmap(rows=[["Mod A", "Stability", "Mod B", "Ramp"]]))),
               obj(("Tab", 5), ("SubTab", 1), ("Bank Direction", "RowTopDown"),
                   ("Q-Links", qmap(rows=bent_board.qlink_rows(bent_spec.SPEC))))]
    prog = qmap(rows=[["Volume", "Layers", "Repeats", "Ramp"], ["Mod A", "Stability", "Mod B", "Stab Noise"],
                      ["Slot A", "Mode", "Slot B", "Expression"], ["Rec/Dub", "Play/Stop", "Mod A On", "Mod B On"]])
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", prog))


# ------------------------------------------------------------------------------------------------------------------
# Previews
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Volume": 64, "Layers": 127, "Repeats": 110, "Mod A": 40, "Stability": 30, "Mod B": 100, "Slot A": 0, "Mode": 0,
        "Slot B": 2, "Mod A On": 1, "Mod B On": 0, "Ramp": 64, "Smp Loop": 1, "Bank A": 0, "Bank B": 0, "Expression": 0,
        "Exp Active": 0, "Stab Noise": 64, "Add Assist": 1, "Live Screen": 1, "Loop State": 3, "Layer View": 4 * 5 // 2 + 3,
        "Loop Pos": 0.62, "Ramp Mod A": 1, "Bounce": 1, "Sync": 1}
KNOB_RANGE = {"Loop Pos": (0, 1), "Layer View": (0, LAYER_VIEWS - 1)}
DEMO_TEXT = {"Volume": "+0.0 dB", "Layers": "100%", "Repeats": "89%", "Mod A": "0.71x", "Stability": "24%", "Mod B": "HP 290",
             "Ramp": "x1", "Expression": "0%", "Stab Noise": "50%"}


def norm_of(p):
    v = DEMO.get(p, 0)
    if p in CHOICES:
        return v / max(1, len(CHOICES[p]) - 1)
    if p in BOOLS or p in TRIGGERS:
        return float(v)
    lo, hi = KNOB_RANGE.get(p, (0, 127))
    return (v - lo) / (hi - lo)


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def render_preview(bg, widgets, assets, qrects=()):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 17)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        if k == "led":
            n = wd["frames"]
            fi = int(round(norm_of(p) * (n - 1))) if p != "Loop Pos" else min(n - 1, int(DEMO[p] * n))
            im.alpha_composite(frame(assets[wd["strip"]], fi, n), tuple(wd["box"][:2]))
        elif skin.baked(wd):
            skin.preview(im, wd, assets, norm_of, DEMO_TEXT.get(p, str(DEMO.get(p, ""))), font(FONT_SEMI, 21), SCREEN_TEXT)
        elif k == "knob":
            s = wd["size"]
            im.alpha_composite(frame(assets[wd["strip"]], int(round(norm_of(p) * 126)), 127), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            py_ = wd["cy"] - s // 2 + s + wd["pill"]
            tracked(d, (wd["cx"], py_ + VAL_H / 2), DEMO_TEXT.get(p, str(DEMO.get(p, ""))), vf, rgba(wd["vcol"]), track=0.5)
        elif k == "legend":
            on = int(round(norm_of(p) * (wd["n"] - 1))) == wd["idx"]
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k in ("pill", "trig", "pad"):
            on = norm_of(p) >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k == "img":
            if wd.get("when"):
                bank, idx = wd["when"]
                if int(DEMO.get(bank, 0)) != idx:
                    continue
            n = wd["frames"]
            fi = int(round(norm_of(p) * (n - 1))) if p not in ("Loop Pos",) else min(n - 1, int(DEMO.get(p, 0) * n))
            im.alpha_composite(frame(assets[wd["strip"]], fi, n), (wd["x"], wd["y"]))
        elif k == "readout":
            tracked(d, (wd["x"] + wd["w"], wd["y"] + wd["h"] / 2), DEMO_TEXT.get(p, ""), font(FONT_SEMI, 20), rgba(SCREEN_TEXT),
                    track=0.5, anchor="rm")
        elif k == "dip":
            im.alpha_composite(assets["dip_on.png" if DEMO.get(p, 0) else "dip_off.png"], (wd["x"], wd["y"]))
    for qr in qrects:
        x, y, w, h = map(int, qr.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


# ------------------------------------------------------------------------------------------------------------------
def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        if p["name"] in CHOICES and p.get("choices") and p["choices"] != CHOICES[p["name"]]:
            sys.exit("make_skin: choices of %s differ: %s" % (p["name"], p["choices"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--scene", help="only write the 3D scene for tools/stomp3d/bake.py into this folder")
    a = ap.parse_args()
    check_params(a.params)
    if a.scene:
        face3d.build(face_widgets()).export(a.scene)
        return
    global CH
    CH = stomp3d.Chassis(CHASSIS)
    face = placed(CH)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    save("knob_edge.png", knob_strip(EDGE_KNOB))
    skin.save_parts(CH, face, save, {"white": dict(color=(16, 38, 54), width=4.8, edge=(255, 255, 255, 120))}, FONT_SEMI)
    for w in face:                                                           # which colour each LED shows for each value
        if w["kind"] == "led":
            save(w["strip"], led_strip(CH, w))
        elif w["kind"] == "button" and "w" in w:
            for n in (w["off"], w["on"]):
                save(n, key_cut(assets[n], CH.patch("key", w["param"])[2], w["box"]))
    save("st_state.png", state_strip())
    save("st_mode.png", mode_strip())
    save("st_ring.png", ring_strip())
    save("st_stack.png", stack_strip())
    save("st_moda0.png", modname_strip(MODS[0:3], CLAY[4]))
    save("st_moda1.png", modname_strip(MODS[6:9], CLAY[4]))
    save("st_modb0.png", modname_strip(MODS[3:6], CLAY[0]))
    save("st_modb1.png", modname_strip(MODS[9:12], CLAY[0]))
    save("st_ona.png", onoff_strip(CLAY[4]))
    save("st_onb.png", onoff_strip(CLAY[0]))
    for wd in face:
        if wd["kind"] == "trig":
            img = label_button(wd["text"], False, wd["w"], wd["h"], PRINT, PRINT, wd["size"])
            save(wd["img"] + "_on.png", img)
            save(wd["img"] + "_off.png", img)
        elif wd["kind"] == "pad":
            img = pad_face(CH, wd)
            save(wd["img"] + "_on.png", img)
            save(wd["img"] + "_off.png", img)
        elif wd["kind"] == "pill":
            save(wd["img"] + "_on.png", pill_button(wd["text"], True, wd["w"], wd["h"], wd["colour"], size=17))
            save(wd["img"] + "_off.png", pill_button("OFF" if wd["text"] == "ON" else wd["text"], False, wd["w"], wd["h"], wd["colour"], size=17, ink_off=SCREEN_TEXT))
    save("dip_on.png", dip_switch(True, DIP_W, DIP_H))
    save("dip_off.png", dip_switch(False, DIP_W, DIP_H))
    for name, fill in (("pill_val.png", (255, 255, 255, 110)), ("pill_val_dark.png", (255, 255, 255, 26))):
        big = Image.new("RGBA", (96 * SS, VAL_H * SS), (0, 0, 0, 0))
        ImageDraw.Draw(big).rounded_rectangle([0, 0, 96 * SS - 1, VAL_H * SS - 1], radius=VAL_H * SS // 2, fill=fill)
        assets[name] = downsample(big, 96, VAL_H)

    bg_pedal = draw_pedal_tab()
    bg_dips, bg_guide = draw_dips_tab(), draw_guide_tab()
    # value pills are printed into the backgrounds (an Image under a value label is not drawn on the MPC)
    for bg, widgets in ((bg_guide, guide_widgets()),):
        for wd in widgets:
            if wd["kind"] == "knob":
                pill = assets["pill_val_dark.png" if wd["vcol"] == HID_TEXT else "pill_val.png"]
                bg.alpha_composite(pill, (wd["cx"] - 48, wd["cy"] - wd["size"] // 2 + wd["size"] + wd["pill"]))
    bgnames = ["bg_pedal.png", "bg_dips.png", "bg_guide.png"]
    for n, im in zip(bgnames, (bg_pedal, bg_dips, bg_guide)):
        im.convert("RGB").save(os.path.join(a.out, n), optimize=True)

    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_tui(bgnames, face)) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for name, bg, wg, qr in (("PEDAL (clean)", bg_pedal, face, ()),
                                 ("PEDAL", bg_pedal, face, face_qrects(face)),
                                 ("HIDDEN", bg_pedal, face, hidden_qrects(face)),
                                 ("DIPS", bg_dips, dips_widgets(), [dip_qrect(0)]),
                                 ("GUIDE", bg_guide, guide_widgets(), [guide_qrect()])):
            render_preview(bg, wg, assets, qr).convert("RGB").save(os.path.join(a.preview, "Loopsy - %s.png" % name))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Loopsy - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
