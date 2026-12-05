#!/usr/bin/env python3
"""Writes docs/screenshots/loopsy.png, the catalog screenshot: the PEDAL page as tools/make_skin.py renders it,
with no Q-Link frame, 1280 x 640 (the 628 px tab area centred, the top and bottom 6 px filled with the page's own
edge rows).

    python tools/screenshot.py        run tools/build_all.py first (it writes skins/)
"""
import os
import sys

proj = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(proj, "tools"))
import make_skin as ms  # noqa: E402
from PIL import Image  # noqa: E402

assets = {}
for n in os.listdir(os.path.join(proj, "skins")):
    if n.endswith(".png"):
        assets[n] = Image.open(os.path.join(proj, "skins", n)).convert("RGBA")
bg = Image.open(os.path.join(proj, "skins", "bg_pedal.png")).convert("RGBA")
page = ms.render_preview(bg, ms.face_widgets(), assets).convert("RGB")
W, HT = ms.W, ms.HT
shot = Image.new("RGB", (W, 640))
top = (640 - HT) // 2
shot.paste(page, (0, top))
shot.paste(page.crop((0, 0, W, 1)).resize((W, top)), (0, 0))
shot.paste(page.crop((0, HT - 1, W, HT)).resize((W, 640 - HT - top)), (0, top + HT))
os.makedirs(os.path.join(proj, "docs", "screenshots"), exist_ok=True)
shot.save(os.path.join(proj, "docs", "screenshots", "loopsy.png"), optimize=True)
print(shot.size)
