#!/usr/bin/env python3
"""The pictures of the Kindle demo (#6287), made as a server would make them for the device: at the exact size they are
shown, in the panel's 16 greys, dithered. A Kindle's browser would scale a picture and round its greys by itself, which
shows as bands. PNG icons, as a WebKit of 2009 draws no inline SVG. Run once by hand: python3 pictures.py"""
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

HERE = Path(__file__).resolve().parent
OUT = HERE / "img"
COVER = HERE.parents[3] / "config/companion/lib/demo-cover.jpg"     # the Companion demo's album
LUCIDE = Path.home() / ".local/share/fonts/lucide.ttf"
ICONS = {"cloud-snow": 57488, "lightbulb": 57794, "lightbulb-off": 57864, "lock": 57611, "play": 57660, "pause": 57646,
         "skip-back": 57695, "skip-forward": 57696, "heart": 57586, "minus": 57628, "plus": 57661, "refresh": 57669, "check": 57452}
GREYS = Image.new("P", (1, 1))
GREYS.putpalette([v for i in range(16) for v in (i * 17,) * 3] + [0] * (768 - 48))


def sixteen(im):
    return im.convert("RGB").quantize(palette=GREYS, dither=Image.Dither.FLOYDSTEINBERG)


def icon(name, code, px=96):
    big = Image.new("L", (px * 4, px * 4), 0)
    ImageDraw.Draw(big).text((px * 2, px * 2), chr(code), font=ImageFont.truetype(str(LUCIDE), px * 4), fill=255, anchor="mm")
    alpha = big.resize((px, px), Image.LANCZOS)
    im = Image.new("LA", (px, px), 0)
    im.putalpha(alpha)
    im.save(OUT / f"{name}.png", optimize=True)


def cover(px):
    im = ImageOps.autocontrast(Image.open(COVER).convert("L"), cutoff=0.5)
    im = ImageEnhance.Brightness(im).enhance(1.15).resize((px, px), Image.LANCZOS)      # e-ink is darker than a screen
    sixteen(im.filter(ImageFilter.UnsharpMask(3, 80))).save(OUT / f"cover-{px}.png", optimize=True)


def landscape(w, h):
    """A made-up picture for the story: hills in the snow, spruces, a low sun"""
    rnd = random.Random(6287)
    im = Image.linear_gradient("L").resize((w, h)).point(lambda v: 150 + v * 90 // 255)
    d = ImageDraw.Draw(im)
    d.ellipse((w * .68, h * .2, w * .68 + 76, h * .2 + 76), fill=255)
    for layer, (base, grey) in enumerate(((.55, 170), (.66, 120), (.8, 235))):
        y, line = h * base, []
        for x in range(0, w + 12, 12):
            y += rnd.uniform(-5, 5) + (h * base - y) * .06
            line.append((x, y))
        d.polygon([*line, (w, h), (0, h)], fill=grey)
        if layer:
            for x, y in line[::1 if layer == 1 else 3]:
                tall = rnd.uniform(24, 60) if layer == 1 else rnd.uniform(60, 170)
                for k in range(4):
                    half, top = tall * (.1 + .07 * k), y - tall + tall * .2 * k
                    d.polygon([(x, top), (x - half, top + tall * .38), (x + half, top + tall * .38)], fill=75 if layer == 1 else 35)
    for _ in range(500):
        x, y, r = rnd.uniform(0, w), rnd.uniform(0, h), rnd.uniform(.8, 2.4)
        d.ellipse((x - r, y - r, x + r, y + r), fill=255)
    sixteen(im.filter(ImageFilter.GaussianBlur(.8))).save(OUT / "story.png", optimize=True)


OUT.mkdir(exist_ok=True)
for n, c in ICONS.items():
    icon(n, c)
for size in (660, 520, 180):
    cover(size)
landscape(928, 420)
