#!/usr/bin/env python3
"""Loopsy skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

Five tabs (function keys):
  PEDAL   the powder-blue pedal drawn upright, as it sits on the floor: three strips (VOLUME / MOD A / 1 2 3 / REC-DUB,
          LAYERS / STABILITY / NORM ADD SAMP, REPEATS / MOD B / 4 5 6 / PLAY-STOP) and its front edge (RAMP, the A and B
          modifier buttons, SAMP looping). Each strip is one Q-Link column, top to bottom (the house rule for pedal
          recreations). To the right the LOOP WINDOW (state, play-head ring, layer stack, the two modifiers) and under it
          the HIDDEN OPTIONS panel.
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
                    button_data, knob_overlay_data, overlay_component)
import bent_board  # noqa: E402
import bent_spec   # noqa: E402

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
SCREEN_DIM = (110, 150, 170)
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
FACE_X, FACE_W, STRIP = 12, 480, 160          # the pedal: three 160 px strips
EDGE_X, EDGE_W = 502, 124                     # its front edge (RAMP, A, B, SAMP looping)
WIN_X, WIN_W = 636, 636                       # loop window + hidden panel
WIN_Y, WIN_H = 6, 318
HID_Y = 334
HID_H = HT - 6 - HID_Y
K1Y, K2Y = 84, 248                            # knob centres (rows 1 and 2)
KNOB = 88
TOG_Y = 382
TOG = 62
LOGO_Y = 468
LED_Y = 512
FS_Y = 568
FS = 70
NAME_DY, PILL_DY = 12, 24                     # printed name centre / value pill top, below the knob's bottom edge
VAL_H = 22
EDGE_KNOB = 70
HKNOB = 70
HID_COL = [WIN_X + 80 + 159 * c for c in range(4)]
HID_R1, HID_R2 = 432, 566


def cx_of(col):
    return FACE_X + STRIP // 2 + STRIP * col


EDGE_CX = EDGE_X + EDGE_W // 2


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


def chrome(big, r, cx, cy, light=(245, 245, 248), dark=(120, 118, 124)):
    layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    layer.paste(linear(big, big, light, dark, 60), (0, 0), circle_mask(big, r, cx, cy))
    return layer


def hex_points(cx, cy, r, rot=0.0):
    return [(cx + r * math.cos(math.radians(60 * k + rot)), cy + r * math.sin(math.radians(60 * k + rot))) for k in range(6)]


def toggle_strip(size, positions):
    """Mini bat toggle seen from above. positions per frame: -1 left, 0 centre, 1 right."""
    big = size * SS
    c = big / 2
    base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).polygon(hex_points(c + SS * 2, c + SS * 4, big * 0.34, 30), fill=(10, 30, 44, 110))
    base = Image.alpha_composite(base, sh.filter(ImageFilter.GaussianBlur(SS * 3)))
    m = Image.new("L", (big, big), 0)
    ImageDraw.Draw(m).polygon(hex_points(c, c, big * 0.34, 30), fill=255)
    base.paste(linear(big, big, (232, 232, 236), (122, 120, 128), 50), (0, 0), m)
    d = ImageDraw.Draw(base)
    d.polygon(hex_points(c, c, big * 0.34, 30), outline=(90, 88, 96, 255), width=SS)
    base = Image.alpha_composite(base, chrome(big, big * 0.21, c, c, (210, 210, 216), (90, 88, 96)))
    d = ImageDraw.Draw(base)
    d.ellipse([c - big * 0.13, c - big * 0.13, c + big * 0.13, c + big * 0.13], fill=(30, 34, 40, 255))
    strip = Image.new("RGBA", (size, size * len(positions)), (0, 0, 0, 0))
    for fi, pos in enumerate(positions):
        im = base.copy()
        dd = ImageDraw.Draw(im)
        if pos:
            tip = (c + pos * big * 0.30, c)
            for k in range(14, 0, -1):
                t = k / 14
                w_ = big * (0.075 + 0.04 * (1 - t))
                px_ = c + (tip[0] - c) * t
                dd.ellipse([px_ - w_, c - w_, px_ + w_, c + w_], fill=rgba(mix((250, 250, 252), (130, 128, 136), 0.25 + 0.5 * (1 - t))))
            dd.ellipse([tip[0] - big * 0.10, tip[1] - big * 0.10, tip[0] + big * 0.10, tip[1] + big * 0.10], fill=(236, 236, 240, 255),
                       outline=(110, 108, 116, 255), width=SS)
            dd.ellipse([tip[0] - big * 0.05, tip[1] - big * 0.07, tip[0] + big * 0.02, tip[1] - big * 0.01], fill=(255, 255, 255, 200))
        else:
            im = Image.alpha_composite(im, chrome(big, big * 0.12, c, c, (255, 255, 255), (130, 128, 136)))
            dd = ImageDraw.Draw(im)
            dd.ellipse([c - big * 0.12, c - big * 0.12, c + big * 0.12, c + big * 0.12], outline=(100, 98, 106, 255), width=SS)
            dd.ellipse([c - big * 0.06, c - big * 0.08, c + big * 0.01, c - big * 0.02], fill=(255, 255, 255, 220))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def stomp(size, pressed=False):
    """3PDT footswitch from above: dark nut, chrome ring, domed chrome cap."""
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([big * 0.04, big * 0.08, big * 0.98, big * 1.0], fill=(10, 30, 44, 140))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(big * 0.03)))
    d = ImageDraw.Draw(im)
    d.ellipse([big * 0.03, big * 0.03, big * 0.97, big * 0.97], fill=(28, 30, 34, 255))
    im = Image.alpha_composite(im, chrome(big, big * 0.40, c, c, (238, 238, 242), (96, 94, 102)))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.40, c - big * 0.40, c + big * 0.40, c + big * 0.40], outline=(70, 68, 76, 255), width=SS)
    capr = big * (0.27 if not pressed else 0.255)
    im = Image.alpha_composite(im, chrome(big, capr, c, c + (SS * 2 if pressed else 0), (252, 252, 254), (140, 138, 146)))
    d = ImageDraw.Draw(im)
    for k, a in enumerate((0.22, 0.16)):
        d.ellipse([c - big * a, c - big * a, c + big * a, c + big * a], outline=(150, 148, 156, 160 - 40 * k), width=SS)
    d.ellipse([c - big * 0.15, c - big * 0.20, c - big * 0.02, c - big * 0.10], fill=(255, 255, 255, 170))
    return downsample(im, size, size)


def led_strip(size, colours, square=False):
    """LED: chrome bezel and a lens per frame (None = dark)."""
    big = size * SS
    c = big / 2
    strip = Image.new("RGBA", (size, size * len(colours)), (0, 0, 0, 0))
    for fi, col in enumerate(colours):
        im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        if col:
            glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
            ImageDraw.Draw(glow).ellipse([c - big * 0.48, c - big * 0.48, c + big * 0.48, c + big * 0.48], fill=rgba(col, 160))
            im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(big * 0.10)))
        im = Image.alpha_composite(im, chrome(big, big * 0.27, c, c, (240, 240, 244), (100, 98, 106)))
        d = ImageDraw.Draw(im)
        lens = col if col else (44, 58, 70)
        r = big * 0.17
        if square:
            d.rounded_rectangle([c - r, c - r, c + r, c + r], radius=SS * 2, fill=rgba(lens))
        else:
            d.ellipse([c - r, c - r, c + r, c + r], fill=rgba(lens))
        if col:
            d.ellipse([c - big * 0.09, c - big * 0.09, c + big * 0.09, c + big * 0.09], fill=rgba(mix(col, (255, 255, 255), 0.6)))
        d.ellipse([c - big * 0.10, c - big * 0.13, c - big * 0.01, c - big * 0.06], fill=(255, 255, 255, 150))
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


def arcade_button(size, letter, on, colour):
    """The A / B modifier buttons on the front edge: a chrome bezel round a coloured cap that lights."""
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    if on:
        glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([big * 0.0, big * 0.0, big, big], fill=rgba(colour, 170))
        im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(big * 0.07)))
    im = Image.alpha_composite(im, chrome(big, big * 0.42, c, c, (246, 246, 248), (110, 112, 120)))
    cap = mix(colour, (255, 255, 255), 0.25) if on else mix(colour, (40, 54, 66), 0.72)
    capl = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    capl.paste(radial(big, mix(cap, (255, 255, 255), 0.45), cap, centre=(0.42, 0.38), power=1.2), (0, 0), circle_mask(big, big * 0.32, c, c))
    im = Image.alpha_composite(im, capl)
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.32, c - big * 0.32, c + big * 0.32, c + big * 0.32], outline=(60, 64, 72, 255), width=SS)
    tracked(d, (c, c + SS), letter, font(FONT_SEMI, int(big * 0.36)), (255, 255, 255, 255) if on else (190, 204, 214, 255), track=0)
    return downsample(im, size, size)


def pad_button(text, sub, w, h, colour, dark=False):
    """A soft rubber pad (ONE-SHOT, UNDO, REDO, ERASE): same image on and off, they act on every touch."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    sh = Image.new("RGBA", big.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([SS * 3, SS * 6, w * SS - SS * 2, h * SS - SS], radius=SS * 14, fill=(0, 0, 0, 140))
    big = Image.alpha_composite(big, sh.filter(ImageFilter.GaussianBlur(SS * 3)))
    body = linear(w * SS, h * SS, mix(colour, (255, 255, 255), 0.30), mix(colour, (0, 0, 0), 0.12), 90).convert("RGBA")
    m = Image.new("L", big.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([SS, SS, w * SS - SS * 3, h * SS - SS * 4], radius=SS * 14, fill=255)
    big.paste(body, (0, 0), m)
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([SS, SS, w * SS - SS * 3, h * SS - SS * 4], radius=SS * 14, outline=rgba(mix(colour, (0, 0, 0), 0.4)), width=SS)
    with soft(big) as sd:
        sd.rounded_rectangle([SS * 4, SS * 4, w * SS - SS * 6, h * SS * 0.42], radius=SS * 11, fill=(255, 255, 255, 50))
    d = ImageDraw.Draw(big)
    ink = (24, 40, 52, 255) if not dark else (255, 255, 255, 255)
    yy = h * SS * (0.40 if sub else 0.46)
    tracked(d, (w * SS / 2 - SS, yy), text, font(FONT_SEMI, int(h * SS * 0.30)), ink, track=SS * 1.5)
    if sub:
        tracked(d, (w * SS / 2 - SS, h * SS * 0.70), sub, font(FONT_MED, int(h * SS * 0.18)), rgba(ink[:3], 190), track=SS)
    return downsample(big, w, h)


def pill_button(text, on, w, h, colour, ink_off=None):
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=h * SS / 2 - SS,
                        fill=rgba(colour) if on else (255, 255, 255, 22), outline=rgba(colour), width=int(SS * 2))
    tracked(d, (w * SS / 2, h * SS / 2), text, font(FONT_SEMI, int(h * SS * 0.44)),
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
STATE_W, STATE_H = 300, 48
STATE_WORDS = [("EMPTY", SCREEN_DIM, "press REC / DUB"), ("RECORDING", REC_RED, "press again to close the loop"),
               ("PLAYING", PLAY_GREEN, "REC / DUB adds a layer"), ("OVERDUB", DUB_AMBER, "layering on top"),
               ("STOPPED", SCREEN_TEXT, "PLAY / STOP to resume"), ("ONE-SHOT", SHOT_CYAN, "playing it once")]


def state_strip():
    strip = Image.new("RGBA", (STATE_W, STATE_H * STATES), (0, 0, 0, 0))
    for k, (word, col, hint) in enumerate(STATE_WORDS):
        big = Image.new("RGBA", (STATE_W * SS, STATE_H * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(big)
        cy = STATE_H * SS * 0.38
        r = SS * 7
        if k:
            glow = Image.new("RGBA", big.size, (0, 0, 0, 0))
            ImageDraw.Draw(glow).ellipse([SS * 16 - r * 2, cy - r * 2, SS * 16 + r * 2, cy + r * 2], fill=rgba(col, 150))
            big = Image.alpha_composite(big, glow.filter(ImageFilter.GaussianBlur(SS * 4)))
            d = ImageDraw.Draw(big)
        d.ellipse([SS * 16 - r, cy - r, SS * 16 + r, cy + r], fill=rgba(col) if k else None, outline=rgba(col), width=SS * 2)
        tracked(d, (SS * 30, cy), word, font(FONT_SEMI, SS * 30), rgba(col), track=SS * 3, anchor="lm")
        tracked(d, (SS * 31, STATE_H * SS * 0.83), hint, font(FONT_MED, SS * 13), rgba(SCREEN_DIM), track=SS * 0.8, anchor="lm")
        strip.paste(downsample(big, STATE_W, STATE_H), (0, k * STATE_H))
    return strip


MODE_W, MODE_H = 132, 36
MODE_COLS = [(150, 206, 240), (246, 200, 120), (246, 170, 182)]


def mode_strip():
    strip = Image.new("RGBA", (MODE_W, MODE_H * 3), (0, 0, 0, 0))
    for k, t in enumerate(("NORM", "ADD", "SAMP")):
        strip.paste(pill_button(t, True, MODE_W, MODE_H, MODE_COLS[k]), (0, k * MODE_H))
    return strip


RING = 164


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


STACK_W, STACK_H = 410, 164


def stack_strip():
    """Layer View: n layers kept (0..8), k of them playing (the rest undone): the stack as clay slabs."""
    strip = Image.new("RGBA", (STACK_W, STACK_H * LAYER_VIEWS), (0, 0, 0, 0))
    bw, slab, gap = 250, 15, 3
    x0 = 6
    for n in range(9):
        for k in range(n + 1):
            idx = n * (n + 1) // 2 + k
            big = Image.new("RGBA", (STACK_W * SS, STACK_H * SS), (0, 0, 0, 0))
            d = ImageDraw.Draw(big)
            for i in range(8):
                y1 = (STACK_H - 8 - i * (slab + gap)) * SS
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
            tracked(d, (tx, STACK_H * SS * 0.70), "LAYERS", font(FONT_SEMI, SS * 16), rgba(SCREEN_DIM), track=SS * 2.5, anchor="lm")
            undone = n - k
            if undone:
                tracked(d, (tx, STACK_H * SS * 0.86), "%d to redo" % undone, font(FONT_MED, SS * 14), rgba(DUB_AMBER), track=SS, anchor="lm")
            strip.paste(downsample(big, STACK_W, STACK_H), (0, idx * STACK_H))
    return strip


NAME_W, NAME_H = 250, 34


def modname_strip(names, colour):
    strip = Image.new("RGBA", (NAME_W, NAME_H * len(names)), (0, 0, 0, 0))
    for k, t in enumerate(names):
        big = Image.new("RGBA", (NAME_W * SS, NAME_H * SS), (0, 0, 0, 0))
        tracked(ImageDraw.Draw(big), (SS * 2, NAME_H * SS / 2), t, font(FONT_SEMI, SS * 25), rgba(colour), track=SS * 1.6, anchor="lm")
        strip.paste(downsample(big, NAME_W, NAME_H), (0, k * NAME_H))
    return strip


def onoff_strip(colour):
    """2 frames: bypassed / active, for the modifier cards (follows Mod A On / Mod B On)."""
    w, h = 96, 24
    strip = Image.new("RGBA", (w, h * 2), (0, 0, 0, 0))
    for k in range(2):
        strip.paste(pill_button("ACTIVE" if k else "BYPASSED", bool(k), w, h, colour if k else SCREEN_DIM), (0, k * h))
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


def doodles(x0, y0, w, h):
    """White hand-drawn doodles round the logo (the pedal's playful print): a sun, squiggles, confetti, sparkles."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    col = rgba(WHITE_PRINT, 235)
    lw = int(SS * 2.4)

    def P(x, y):
        return ((x - x0) * SS, (y - y0) * SS)

    # the loop-de-loop under the word: a line that curls round twice (a loop, after all)
    # a hand-drawn infinity loop left of the word (a loop that never ends), a little sun on the right
    pts = []
    lx, ly = FACE_X + 58, LOGO_Y + 4
    for i in range(121):
        t = 2 * math.pi * i / 120
        den = 1 + math.sin(t) ** 2
        pts.append(P(lx + 26 * math.cos(t) / den, ly + 26 * math.sin(t) * math.cos(t) / den - 2 * math.sin(3 * t)))
    d.line(pts, fill=col, width=lw, joint="curve")
    sx, sy = FACE_X + 424, LOGO_Y - 4
    d.ellipse([*P(sx - 9, sy - 9), *P(sx + 9, sy + 9)], outline=col, width=lw)
    for k in range(8):
        a = 2 * math.pi * k / 8
        d.line([P(sx + math.cos(a) * 14, sy + math.sin(a) * 14), P(sx + math.cos(a) * 20, sy + math.sin(a) * 20)], fill=col, width=lw)
    # sparkles
    for (px_, py_, s) in ((FACE_X + 392, LOGO_Y - 26, 7), (FACE_X + 446, LOGO_Y + 22, 5), (FACE_X + 96, LOGO_Y - 24, 5)):
        d.line([P(px_ - s, py_), P(px_ + s, py_)], fill=col, width=lw)
        d.line([P(px_, py_ - s), P(px_, py_ + s)], fill=col, width=lw)
    # confetti
    rnd = random.Random(19)
    for _ in range(26):
        px_ = FACE_X + 30 + rnd.random() * 420
        py_ = LOGO_Y - 36 + rnd.random() * 80
        if abs(py_ - LOGO_Y) < 24 and FACE_X + 110 < px_ < FACE_X + 380:
            continue
        r = 1.6 + rnd.random() * 1.8
        d.ellipse([*P(px_ - r, py_ - r), *P(px_ + r, py_ + r)], fill=rgba(WHITE_PRINT, 160 + int(rnd.random() * 80)))
    return downsample(big, w, h)


def draw_logo(im):
    """'loopsy' in fat rounded navy lowercase with a white offset print, centred on the face."""
    fnt = font(FONT_SEMI, 50)
    d = ImageDraw.Draw(im, "RGBA")
    cx = FACE_X + FACE_W // 2
    tracked(d, (cx + 3, LOGO_Y + 3), "loopsy", fnt, rgba(WHITE_PRINT, 210), track=1)
    tracked(d, (cx, LOGO_Y), "loopsy", fnt, rgba(PRINT), track=1)


def draw_face(im):
    x0, y0, w, h = FACE_X, 6, FACE_W, HT - 12
    m = enclosure(im, x0, y0, w, h, BODY_HI, BODY_LO, PRINT_SOFT)
    _ = m
    d = ImageDraw.Draw(im, "RGBA")
    # red dip switch banks peeking over the top edge
    for xx in (x0 + 118, x0 + 262):
        d.rounded_rectangle([xx, y0 - 4, xx + 100, y0 + 5], radius=3, fill=rgba(DIP_RED))
    # jacks on the sides: little chrome nubs with their names printed sideways
    for (xx, yy) in ((x0, 150), (x0, 300), (x0 + w, 150), (x0 + w, 300)):
        d.rounded_rectangle([xx - 5, yy - 18, xx + 5, yy + 18], radius=3, fill=(196, 200, 206, 255), outline=(110, 116, 124, 255))
    lab = font(FONT_SEMI, 19)
    names = (("VOLUME", "MOD A"), ("LAYERS", "STABILITY"), ("REPEATS", "MOD B"))
    for col in range(3):
        cx = cx_of(col)
        for r, ky in enumerate((K1Y, K2Y)):
            tracked(d, (cx, ky + KNOB // 2 + NAME_DY), names[col][r], lab, rgba(PRINT), track=2.2)
    # knob scales: little navy dots round each knob, an infinity mark on REPEATS, a wave on STABILITY
    for col in range(3):
        for ky in (K1Y, K2Y):
            cx = cx_of(col)
            for k in range(11):
                a = math.radians(-90 - 150 + 300 * k / 10)
                rr = 2.6 if k in (0, 5, 10) else 1.6
                px_, py_ = cx + math.cos(a) * 54, ky + math.sin(a) * 54
                d.ellipse([px_ - rr, py_ - rr, px_ + rr, py_ + rr], fill=rgba(PRINT, 220))
    tiny_s = font(FONT_SEMI, 15)
    tracked(d, (cx_of(2) + 50, K1Y + 38), "∞", font(FONT_SEMI, 22), rgba(PRINT), track=0)
    for col, ky in ((0, K2Y), (2, K2Y)):
        cx = cx_of(col)
        tracked(d, (cx - 58, ky - 50), "−", tiny_s, rgba(PRINT), track=0)
        tracked(d, (cx + 58, ky - 50), "+", tiny_s, rgba(PRINT), track=0)
    # stability wave (gentle wobble) by its knob
    cx = cx_of(1)
    pts = [(cx + 44 + i * 1.5, K2Y - 52 + math.sin(i * 0.55) * 3) for i in range(17)]
    d.line(pts, fill=rgba(PRINT), width=2)
    # thin navy rails from each MOD knob down to its slot toggle (the pedal links them with printed lines)
    for col in (0, 2):
        cx = cx_of(col)
        d.line([(cx - 44, TOG_Y), (cx - 30, TOG_Y)], fill=rgba(PRINT_SOFT), width=2)
        d.line([(cx + 30, TOG_Y), (cx + 44, TOG_Y)], fill=rgba(PRINT_SOFT), width=2)
    # the logo and its doodles
    dood = doodles(FACE_X, LOGO_Y - 44, FACE_W, 96)
    im.alpha_composite(dood, (FACE_X, LOGO_Y - 44))
    draw_logo(im)
    d = ImageDraw.Draw(im, "RGBA")
    # mini toggle (undo / redo) in the centre bottom: a fixed small toggle printed in the background
    tog = toggle_strip(40, [0])
    im.alpha_composite(tog, (cx_of(1) - 20, FS_Y - 20))
    d = ImageDraw.Draw(im, "RGBA")
    # small captions by the stomps

    tracked(d, (cx_of(0) - 12, LED_Y), "REC / DUB", font(FONT_SEMI, 11), rgba(PRINT), track=1.5, anchor="lm")
    tracked(d, (cx_of(2) - 16, LED_Y), "PLAY / STOP", font(FONT_SEMI, 11), rgba(PRINT), track=1.2, anchor="lm")
    tracked(d, (cx_of(1), LED_Y + 22), "LOOP", font(FONT_SEMI, 10), rgba(PRINT_SOFT), track=2.5)


def draw_edge(im):
    """The pedal's front edge, seen face-on: RAMP, the A / B modifier buttons and the SAMP looping switch."""
    x0, y0, w, h = EDGE_X, 6, EDGE_W, HT - 12
    enclosure(im, x0, y0, w, h, mix(BODY_LO, (0, 0, 0), 0.04), mix(BODY_LO, (0, 0, 0), 0.22), PRINT_SOFT, radius=18)
    d = ImageDraw.Draw(im, "RGBA")
    lab = font(FONT_SEMI, 16)
    tracked(d, (EDGE_CX, K1Y + EDGE_KNOB // 2 + 12), "RAMP", lab, rgba(PRINT), track=2.5)
    tracked(d, (EDGE_CX, K2Y - 60), "MODIFIERS", font(FONT_SEMI, 13), rgba(PRINT), track=2)
    tracked(d, (EDGE_CX, K2Y + 44), "MOD A ON", font(FONT_SEMI, 11), rgba(PRINT_SOFT), track=1.5)
    tracked(d, (EDGE_CX, TOG_Y + 44), "MOD B ON", font(FONT_SEMI, 11), rgba(PRINT_SOFT), track=1.5)
    tracked(d, (EDGE_CX, FS_Y - 50), "SAMP", font(FONT_SEMI, 13), rgba(PRINT), track=3)
    # a printed arrow linking the A button to MOD A (and B to MOD B), across the face edge
    for yy in (K2Y, TOG_Y):
        d.line([(EDGE_X + 6, yy), (EDGE_X + 22, yy)], fill=rgba(PRINT_SOFT, 200), width=2)


def draw_window(im):
    x0, y0, w, h = WIN_X, WIN_Y, WIN_W, WIN_H
    enclosure(im, x0, y0, w, h, SCREEN_TOP, SCREEN_BOT, SCREEN_LINE, radius=20)
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, (x0 + 20, y0 + 18), "LOOP WINDOW", font(FONT_SEMI, 12), rgba(SCREEN_DIM), track=3, anchor="lm")
    tracked(d, (x0 + w - 168, y0 + 18), "LIVE SCREEN", font(FONT_SEMI, 11), rgba(SCREEN_DIM), track=2, anchor="rm")
    # the ring's centre: a tiny snail (the BENT board's mascot) and the word "loop"
    rcx, rcy = WIN_X + 16 + RING // 2, WIN_Y + 76 + RING // 2
    tracked(d, (rcx, rcy - 2), "loop", font(FONT_SEMI, 22), rgba(SCREEN_TEXT, 200), track=1)
    tracked(d, (rcx, rcy + 20), "PLAY HEAD", font(FONT_SEMI, 9), rgba(SCREEN_DIM), track=2)
    # modifier cards
    for k, (xx, t, col) in enumerate(((WIN_X + 14, "MOD A", CLAY[4]), (WIN_X + 324, "MOD B", CLAY[0]))):
        with soft(im) as sd:
            sd.rounded_rectangle([xx, CARD_Y, xx + 298, CARD_Y + 72], radius=12, fill=(255, 255, 255, 14), outline=rgba(col, 160), width=2)
        d = ImageDraw.Draw(im, "RGBA")
        tracked(d, (xx + 14, CARD_Y + 16), t, font(FONT_SEMI, 13), rgba(col), track=3, anchor="lm")


CARD_Y = WIN_Y + 244


def draw_hidden(im, active):
    x0, y0, w, h = WIN_X, HID_Y, WIN_W, HID_H
    enclosure(im, x0, y0, w, h, HID_TOP, HID_BOT, HID_LINE, radius=20)
    d = ImageDraw.Draw(im, "RGBA")
    tcol = HID_TEXT if active else HID_LINE
    tracked(d, (x0 + w / 2, y0 + 20), "HIDDEN OPTIONS", font(FONT_SEMI, 16), rgba(tcol, 255 if active else 200), track=4)
    if active:
        d.line([(x0 + w / 2 - 110, y0 + 34), (x0 + w / 2 + 110, y0 + 34)], fill=rgba(DUB_AMBER, 220), width=2)
    for c in (1, 2, 3):
        xx = (HID_COL[c - 1] + HID_COL[c]) / 2
        with soft(im) as sd:
            for yy in range(y0 + 44, y0 + h - 14, 9):
                sd.ellipse([xx - 1, yy, xx + 1, yy + 2], fill=rgba(HID_LINE, 70))
        d = ImageDraw.Draw(im, "RGBA")
    lab = font(FONT_SEMI, 15)
    for c, t in enumerate(("EXPRESSION", "STAB NOISE", "TRIGGERS", "LAYERS")):
        tracked(d, (HID_COL[c], y0 + 54), t, lab, rgba(HID_TEXT), track=2)
    tiny = font(FONT_MED, 11)
    tracked(d, (HID_COL[0], HID_R2 + 34), "knobs follow it", tiny, rgba(HID_LINE, 200), track=1)
    tracked(d, (HID_COL[1], HID_R2 + 34), "ADD lines up layers", tiny, rgba(HID_LINE, 200), track=1)
    tracked(d, (HID_COL[2], HID_R2 + 38), "tap twice to erase", tiny, rgba(HID_LINE, 200), track=1)
    tracked(d, (HID_COL[3], HID_R2 + 38), "8 kept, older merge", tiny, rgba(HID_LINE, 200), track=1)


def draw_pedal_tab(active_hidden):
    im = linear(W, HT, BG_TOP, BG_BOT, 90).convert("RGBA")
    draw_face(im)
    draw_edge(im)
    draw_window(im)
    draw_hidden(im, active_hidden)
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
    """PEDAL / HIDDEN tabs (the same screen)."""
    wg = []
    knobs = (("Volume", "Mod A"), ("Layers", "Stability"), ("Repeats", "Mod B"))
    for col in range(3):
        for r, ky in enumerate((K1Y, K2Y)):
            wg.append(dict(kind="knob", param=knobs[col][r], cx=cx_of(col), cy=ky, size=KNOB, strip="knob_face.png",
                           pill=PILL_DY + 10, vcol=PRINT))
    # the three toggles, with touchable legends under each
    for col, p, legends in ((0, "Slot A", ("1", "2", "3")), (1, "Mode", ("NORM", "ADD", "SAMP")), (2, "Slot B", ("4", "5", "6"))):
        cx = cx_of(col)
        wg.append(dict(kind="lever", param=p, cx=cx, cy=TOG_Y, strip="tog3.png", frames=3))
        lw = 34 if col != 1 else 50
        for k, t in enumerate(legends):
            wg.append(dict(kind="legend", param=p, idx=k, n=3, x=int(cx - lw * 1.5 + k * lw), y=TOG_Y + 34, w=lw, h=24,
                           img="lg_%s_%d" % (p.replace(" ", "").lower(), k), text=t, fg=PRINT, hi=PRINT, size=15 if col != 1 else 12))
    # LEDs: record (follows Loop State), loop start (Loop Pos), play (Loop State)
    wg.append(dict(kind="led", param="Loop State", cx=cx_of(0) - 36, cy=LED_Y, size=34, strip="led_rec.png", frames=STATES))
    wg.append(dict(kind="led", param="Loop Pos", cx=cx_of(1), cy=LED_Y, size=30, strip="led_pos.png", frames=POS_FRAMES))
    wg.append(dict(kind="led", param="Loop State", cx=cx_of(2) - 40, cy=LED_Y, size=34, strip="led_play.png", frames=STATES))
    # footswitches (act on every press)
    wg.append(dict(kind="stomp", param="Rec/Dub", cx=cx_of(0), cy=FS_Y, size=FS))
    wg.append(dict(kind="stomp", param="Play/Stop", cx=cx_of(2), cy=FS_Y, size=FS))
    # the mini toggle's two sides: touch UNDO / REDO
    for k, (p, t) in enumerate((("Undo", "UNDO"), ("Redo", "REDO"))):
        wg.append(dict(kind="trig", param=p, x=cx_of(1) - 78 + k * 96, y=FS_Y - 13, w=60, h=26, img="lg_%s" % p.lower(), text=t))
    # front edge
    wg.append(dict(kind="knob", param="Ramp", cx=EDGE_CX, cy=K1Y, size=EDGE_KNOB, strip="knob_edge.png", pill=36, vcol=PRINT))
    wg.append(dict(kind="button", param="Mod A On", cx=EDGE_CX, cy=K2Y, size=64, on="btn_a_on.png", off="btn_a_off.png"))
    wg.append(dict(kind="button", param="Mod B On", cx=EDGE_CX, cy=TOG_Y, size=64, on="btn_b_on.png", off="btn_b_off.png"))
    wg.append(dict(kind="lever", param="Smp Loop", cx=EDGE_CX, cy=FS_Y - 12, strip="tog2.png", frames=2, size=54))
    for k, t in enumerate(("1-SHOT", "LOOP")):
        wg.append(dict(kind="legend", param="Smp Loop", idx=k, n=2, x=EDGE_X + 6 + k * 56, y=FS_Y + 20, w=56, h=22,
                       img="lg_smp_%d" % k, text=t, fg=PRINT, hi=PRINT, size=11))
    # loop window
    wg.append(dict(kind="img", param="Loop State", x=WIN_X + 186, y=WIN_Y + 34, w=STATE_W, h=STATE_H, strip="st_state.png", frames=STATES))
    wg.append(dict(kind="img", param="Mode", x=WIN_X + WIN_W - 150, y=WIN_Y + 40, w=MODE_W, h=MODE_H, strip="st_mode.png", frames=3))
    wg.append(dict(kind="pill", param="Live Screen", x=WIN_X + WIN_W - 158, y=WIN_Y + 7, w=66, h=22, img="pill_live", text="ON",
                   colour=SCREEN_LINE))
    wg.append(dict(kind="img", param="Loop Pos", x=WIN_X + 16, y=WIN_Y + 76, w=RING, h=RING, strip="st_ring.png", frames=POS_FRAMES))
    wg.append(dict(kind="img", param="Layer View", x=WIN_X + 206, y=WIN_Y + 76, w=STACK_W, h=STACK_H, strip="st_stack.png",
                   frames=LAYER_VIEWS))
    for k, (ch, bank, xx) in enumerate((("A", "Bank A", WIN_X + 14), ("B", "Bank B", WIN_X + 324))):
        slot = "Slot " + ch
        for alt in (0, 1):
            wg.append(dict(kind="img", param=slot, x=xx + 12, y=CARD_Y + 30, w=NAME_W, h=NAME_H, strip="st_mod%s%d.png" % (ch.lower(), alt),
                           frames=3, when=(bank, alt)))
        wg.append(dict(kind="img", param="Mod %s On" % ch, x=xx + 190, y=CARD_Y + 6, w=96, h=24, strip="st_on%s.png" % ch.lower(), frames=2))
        wg.append(dict(kind="readout", param="Mod " + ch, x=xx + 80, y=CARD_Y + 4, w=100, h=26))
    # hidden panel
    wg.append(dict(kind="knob", param="Expression", cx=HID_COL[0], cy=HID_R1, size=HKNOB, strip="knob_hid.png", pill=12, vcol=HID_TEXT))
    wg.append(dict(kind="knob", param="Stab Noise", cx=HID_COL[1], cy=HID_R1, size=HKNOB, strip="knob_hid.png", pill=12, vcol=HID_TEXT))
    wg.append(dict(kind="pill", param="Exp Active", x=HID_COL[0] - 60, y=HID_R2 - 20, w=120, h=40, img="pill_exp", text="EXP ACTIVE",
                   colour=HID_LINE))
    wg.append(dict(kind="pill", param="Add Assist", x=HID_COL[1] - 60, y=HID_R2 - 20, w=120, h=40, img="pill_assist", text="ADD ASSIST",
                   colour=HID_LINE))
    for c, r, p, t, sub, colour in ((2, HID_R1, "One-Shot", "ONE-SHOT", "play it once", SHOT_CYAN),
                                    (2, HID_R2, "Erase", "ERASE", "tap twice", REC_RED),
                                    (3, HID_R1, "Undo", "UNDO", "peel a layer", CLAY[4]),
                                    (3, HID_R2, "Redo", "REDO", "put it back", CLAY[3])):
        wg.append(dict(kind="pad", param=p, x=HID_COL[c] - 66, y=r - 34, w=132, h=68, img="pad_%s" % p.replace("-", "").lower(),
                       text=t, sub=sub, colour=colour))
    return wg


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


def lever_def(strip, size, frames):
    children = [focus_child(size, size),
                entry("lever", "Knob", knob_filmstrip_data(strip, frames, drag="Horizontal"), "0 0 %d %d" % (size, size),
                      "No", "Show", "Always")]
    return component_definition(acts(), children, "00000000")


def readout_def(w, h, colour):
    children = [entry("value", "Label", label("Value", argb(colour), 21.0, just="right verticallyCentred"), "0 0 %d %d" % (w, h),
                      "No", "Show", "Always")]
    return component_definition([], children, "00000000", ignore_mouse=True)


def collect_defs(widgets):
    defs = {}
    for wd in widgets:
        if wd["kind"] == "knob":
            defs.setdefault(cell_name(wd), knob_cell_def(wd))
        elif wd["kind"] == "lever":
            size = wd.get("size", TOG)
            defs.setdefault("lever_%s_%d" % (wd["strip"].split(".")[0], size), lever_def(wd["strip"], size, wd["frames"]))
        elif wd["kind"] == "readout":
            defs.setdefault("readout_%d_%d" % (wd["w"], wd["h"]), readout_def(wd["w"], wd["h"], SCREEN_TEXT))
    return defs


def children_for(widgets):
    ch = []
    for wd in widgets:
        p = wd["param"]
        remap = [("Data", H(p))]
        k = wd["kind"]
        if k == "knob":
            cw, chh = cell_size(wd)
            ch.append(entry(p, cell_name(wd), obj(("version", 1), ("handleName", "Data")),
                            "%d %d %d %d" % (wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2, cw, chh), "Yes", "Hide", "Always", remap=remap))
        elif k == "lever":
            size = wd.get("size", TOG)
            ch.append(entry(p + " lever", "lever_%s_%d" % (wd["strip"].split(".")[0], size), obj(("version", 1), ("handleName", "Data")),
                            "%d %d %d %d" % (wd["cx"] - size // 2, wd["cy"] - size // 2, size, size), "Yes", "Hide", "Always", remap=remap))
        elif k == "legend":
            ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", wd["idx"], wd["n"]),
                            "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        elif k in ("pill", "trig", "pad"):
            ch.append(entry(p + " " + k, "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", 1, 1),
                            "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        elif k in ("stomp", "button"):
            s = wd["size"]
            on, off = (("stomp.png", "stomp.png") if k == "stomp" else (wd["on"], wd["off"]))
            ch.append(entry(p, "Button", button_data(on, off, 1, 1),
                            "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s), "No", "Hide", "Always", remap=remap))
        elif k in ("led", "img"):
            if k == "led":
                x, y, w, h = wd["cx"] - wd["size"] // 2, wd["cy"] - wd["size"] // 2, wd["size"], wd["size"]
            else:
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


def bounds(wd):
    """The widget's rectangle in TUI.json (x, y, w, h)."""
    k = wd["kind"]
    if k == "knob":
        cw, chh = cell_size(wd)
        return wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2, cw, chh
    if k == "lever":
        s_ = wd.get("size", TOG)
        return wd["cx"] - s_ // 2, wd["cy"] - s_ // 2, s_, s_
    if k in ("stomp", "button", "led"):
        s_ = wd["size"]
        return wd["cx"] - s_ // 2, wd["cy"] - s_ // 2, s_, s_
    return wd["x"], wd["y"], wd["w"], wd["h"]


def face_qrects(pad=8):
    """One rectangle per pedal strip (and the front edge), the same gap round its controls on every side."""
    spans = [(FACE_X + STRIP * c, FACE_X + STRIP * (c + 1)) for c in range(3)] + [(EDGE_X, EDGE_X + EDGE_W)]
    rects = []
    for x0, x1 in spans:
        boxes = [bounds(wd) for wd in face_widgets() if wd["kind"] not in ("img", "readout", "led")]
        boxes = [b for b in boxes if x0 <= b[0] + b[2] / 2 < x1]
        bx0 = min(b[0] for b in boxes) - pad
        by0 = min(b[1] for b in boxes) - pad
        bx1 = max(b[0] + b[2] for b in boxes) + pad
        by1 = max(b[1] + b[3] for b in boxes) + pad
        rects.append("%d %d %d %d" % (bx0, by0, bx1 - bx0, by1 - by0))
    return rects


def hidden_qrects():
    return ["%d %d %d %d" % (HID_COL[c] - 76, HID_Y + 40, 152, HID_H - 48) for c in range(4)]


def dip_qrect(g):
    b, k0 = g // 2, (g % 2) * 4
    x0 = dip_x(b, k0) - 6
    x1 = dip_x(b, k0 + 3) + DIP_W + 6
    return "%d %d %d %d" % (x0, DIP_Y - 6, x1 - x0, DIP_H + 12)


def guide_qrect():
    return "%d %d %d %d" % (GUIDE_X[0] - 80, GUIDE_Y - 44, GUIDE_X[3] - GUIDE_X[0] + 160, 140)


def build_tui(bgnames):
    face, dips, guide = face_widgets(), dips_widgets(), guide_widgets()
    defs = {}
    for wl in (face, guide):
        defs.update(collect_defs(wl))
    defs = list(defs.items())
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), "ff0c1822")))
    tabs = []
    for name, fk, bg, widgets, rects in (("PEDAL", 0, bgnames[0], face, face_qrects()),
                                         ("HIDDEN", 1, bgnames[1], face, hidden_qrects()),
                                         ("DIPS", 2, bgnames[2], dips, [dip_qrect(g) for g in range(4)]),
                                         ("GUIDE", 3, bgnames[3], guide, [guide_qrect()])):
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
        if k == "knob":
            s = wd["size"]
            im.alpha_composite(frame(assets[wd["strip"]], int(round(norm_of(p) * 126)), 127), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            py_ = wd["cy"] - s // 2 + s + wd["pill"]
            tracked(d, (wd["cx"], py_ + VAL_H / 2), DEMO_TEXT.get(p, str(DEMO.get(p, ""))), vf, rgba(wd["vcol"]), track=0.5)
        elif k == "lever":
            s, n = wd.get("size", TOG), wd["frames"]
            im.alpha_composite(frame(assets[wd["strip"]], int(round(norm_of(p) * (n - 1))), n), (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k == "legend":
            on = int(round(norm_of(p) * (wd["n"] - 1))) == wd["idx"]
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k in ("pill", "trig", "pad"):
            on = norm_of(p) >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k in ("stomp", "button"):
            s = wd["size"]
            on = norm_of(p) >= 0.5
            img = assets["stomp.png"] if k == "stomp" else assets[wd["on"] if on else wd["off"]]
            im.alpha_composite(img, (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k in ("led", "img"):
            if wd.get("when"):
                bank, idx = wd["when"]
                if int(DEMO.get(bank, 0)) != idx:
                    continue
            n = wd["frames"]
            fi = int(round(norm_of(p) * (n - 1))) if p not in ("Loop Pos",) else min(n - 1, int(DEMO.get(p, 0) * n))
            x, y = ((wd["cx"] - wd["size"] // 2, wd["cy"] - wd["size"] // 2) if k == "led" else (wd["x"], wd["y"]))
            im.alpha_composite(frame(assets[wd["strip"]], fi, n), (x, y))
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
    a = ap.parse_args()
    check_params(a.params)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    save("knob_face.png", knob_strip(KNOB))
    save("knob_edge.png", knob_strip(EDGE_KNOB))
    save("knob_hid.png", knob_strip(HKNOB))
    save("tog3.png", toggle_strip(TOG, [-1, 0, 1]))
    save("tog2.png", toggle_strip(54, [-1, 1]))
    save("stomp.png", stomp(FS))
    # LEDs: record (Loop State: Empty Rec Play Dub Stop 1-Shot), play (same), loop start (Loop Pos, first 2 of 48 steps)
    save("led_rec.png", led_strip(34, [None, REC_RED, None, DUB_AMBER, None, None]))
    save("led_play.png", led_strip(34, [None, None, PLAY_GREEN, PLAY_GREEN, None, SHOT_CYAN], square=True))
    save("led_pos.png", led_strip(30, [(255, 255, 255) if k < 2 else None for k in range(POS_FRAMES)]))
    save("btn_a_on.png", arcade_button(64, "A", True, CLAY[4]))
    save("btn_a_off.png", arcade_button(64, "A", False, CLAY[4]))
    save("btn_b_on.png", arcade_button(64, "B", True, CLAY[0]))
    save("btn_b_off.png", arcade_button(64, "B", False, CLAY[0]))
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
    for wd in face_widgets():
        if wd["kind"] == "legend":
            for on in (0, 1):
                save(wd["img"] + ("_on.png" if on else "_off.png"), label_button(wd["text"], on, wd["w"], wd["h"], wd["fg"], wd["hi"], wd["size"]))
        elif wd["kind"] == "trig":
            img = label_button(wd["text"], False, wd["w"], wd["h"], PRINT, PRINT, 12)
            save(wd["img"] + "_on.png", img)
            save(wd["img"] + "_off.png", img)
        elif wd["kind"] == "pad":
            img = pad_button(wd["text"], wd["sub"], wd["w"], wd["h"], wd["colour"])
            save(wd["img"] + "_on.png", img)
            save(wd["img"] + "_off.png", img)
        elif wd["kind"] == "pill":
            save(wd["img"] + "_on.png", pill_button(wd["text"], True, wd["w"], wd["h"], wd["colour"]))
            save(wd["img"] + "_off.png", pill_button("OFF" if wd["text"] == "ON" else wd["text"], False, wd["w"], wd["h"], wd["colour"]))
    save("dip_on.png", dip_switch(True, DIP_W, DIP_H))
    save("dip_off.png", dip_switch(False, DIP_W, DIP_H))
    for name, fill in (("pill_val.png", (255, 255, 255, 110)), ("pill_val_dark.png", (255, 255, 255, 26))):
        big = Image.new("RGBA", (96 * SS, VAL_H * SS), (0, 0, 0, 0))
        ImageDraw.Draw(big).rounded_rectangle([0, 0, 96 * SS - 1, VAL_H * SS - 1], radius=VAL_H * SS // 2, fill=fill)
        assets[name] = downsample(big, 96, VAL_H)

    bg_pedal, bg_hidden = draw_pedal_tab(False), draw_pedal_tab(True)
    bg_dips, bg_guide = draw_dips_tab(), draw_guide_tab()
    # value pills are printed into the backgrounds (an Image under a value label is not drawn on the MPC)
    for bg, widgets in ((bg_pedal, face_widgets()), (bg_hidden, face_widgets()), (bg_guide, guide_widgets())):
        for wd in widgets:
            if wd["kind"] == "knob":
                pill = assets["pill_val_dark.png" if wd["vcol"] == HID_TEXT else "pill_val.png"]
                bg.alpha_composite(pill, (wd["cx"] - 48, wd["cy"] - wd["size"] // 2 + wd["size"] + wd["pill"]))
    bgnames = ["bg_pedal.png", "bg_hidden.png", "bg_dips.png", "bg_guide.png"]
    for n, im in zip(bgnames, (bg_pedal, bg_hidden, bg_dips, bg_guide)):
        im.convert("RGB").save(os.path.join(a.out, n), optimize=True)

    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_tui(bgnames)) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for name, bg, wg, qr in (("PEDAL", bg_pedal, face_widgets(), face_qrects()[:1]),
                                 ("HIDDEN", bg_hidden, face_widgets(), hidden_qrects()[:1]),
                                 ("DIPS", bg_dips, dips_widgets(), [dip_qrect(0)]),
                                 ("GUIDE", bg_guide, guide_widgets(), [guide_qrect()])):
            render_preview(bg, wg, assets, qr).convert("RGB").save(os.path.join(a.preview, "Loopsy - %s.png" % name))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Loopsy - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
