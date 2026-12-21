"""Viewer's part of demo-home.py's made-up home (#5599): a short field guide as a PDF in Documents, written by Alex
Rivera for nobody: its text is made up and its pictures are crops of the repo's wallpapers.

The README picture (testwin at 1200x780, scale 2, then resized to 1600x1040):
  testwin --keep --fill HOME -- qs -p plugins/viewer/app, then `testwin ipc NAME call viewer open` with
  Documents/Winter in the fells.pdf under testwin's home/

It is drawn with cairo rather than made of pictures, so its text is real (searchable, sharp at any zoom), and it has
an outline, which Viewer's sidebar shows under Contents.
"""
import math
import subprocess
import tempfile
from pathlib import Path

import cairo

REPO = Path(__file__).resolve().parents[2]
NAME = "Documents/Winter in the fells.pdf"
W, H = 595, 842                 # A4 in points
MARGIN = 56
INK, MUTED, ACCENT = (0.12, 0.11, 0.16), (0.42, 0.40, 0.48), (0.42, 0.33, 0.62)

# title, (wallpaper, crop) or None, paragraphs
CHAPTERS = [
    ("Before you go", ("nightdrive", "1600x900+600+600"),
     ["Five huts, four days and about sixty kilometres on skis: the route follows the old post road across the "
      "national park, where the days in January are short and the nights very long.",
      "Every hut has a stove, wood and a shelf of dry socks someone left behind. None has electricity. Bring a "
      "headlamp with spare batteries kept warm inside your jacket.",
      "Check the avalanche report the evening before each day and again in the morning. Turn back early: the "
      "light goes before you notice it, and the last hour is always the coldest."]),
    ("Day one: the lake", ("night-waves", "1600x900+1500+500"),
     ["The first day crosses the frozen lake from the car park to the eastern hut. It is flat and easy, which is "
      "why it is the day to test your bindings and your layers.",
      "Stay on the marked line of poles. The ice is thick in January, but springs keep two bays open all winter.",
      "Arrive with an hour of light left: the hut's stove takes that long to warm the room."]),
    ("Day two: over the ridge", ("nightdrive", "1600x900+1700+100"),
     ["The climb starts gently through birch and turns steep for the last kilometre. Skins on, and a break at the "
      "stone shelter halfway, where the view opens to the west.",
      "From the top it is downhill all the way to the second hut, through old pines heavy with snow."]),
    ("What to pack", None,
     ["Skis with steel edges, skins, poles with large baskets. A shovel, a probe and a transceiver, and the habit "
      "of checking them every morning.",
      "Wool next to the skin, a fleece, a shell. Two pairs of gloves, one of them mittens. A thermos, which is the "
      "most important thing in the bag.",
      "A paper map and a compass. A phone's battery lasts an hour in the cold; a map lasts as long as you do."]),
]


def text(ctx, s, x, y, size, rgb, bold=False, width=W - 2 * MARGIN, lead=1.45):
    """s wrapped to width from (x, y), its baseline first → the y under it"""
    ctx.select_font_face("serif", 0, 1 if bold else 0)
    ctx.set_font_size(size)
    ctx.set_source_rgb(*rgb)
    line = ""
    for word in s.split():
        trial = f"{line} {word}".strip()
        if ctx.text_extents(trial).x_advance > width and line:
            ctx.move_to(x, y)
            ctx.show_text(line)
            y += size * lead
            line = word
        else:
            line = trial
    if line:
        ctx.move_to(x, y)
        ctx.show_text(line)
        y += size * lead
    return y


def picture(ctx, wall, geo, tmp, x, y, w):
    """A wallpaper's crop at (x, y), w wide, its corners round → the y under it"""
    png = tmp / f"{wall}-{geo}.png"
    subprocess.run(["magick", str(REPO / f"wallpapers/{wall}.jpg"), "-crop", geo, "+repage", "-resize", "1200x",
                    str(png)], check=True)
    img = cairo.ImageSurface.create_from_png(str(png))
    s = w / img.get_width()
    h = img.get_height() * s
    ctx.save()
    r = 8
    ctx.new_sub_path()
    for cx, cy, a in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0), (x + r, y + h - r, 90), (x + r, y + r, 180)):
        ctx.arc(cx, cy, r, math.radians(a), math.radians(a + 90))
    ctx.close_path()
    ctx.clip()
    ctx.translate(x, y)
    ctx.scale(s, s)
    ctx.set_source_surface(img, 0, 0)
    ctx.paint()
    ctx.restore()
    return y + h


def viewer(home):
    path = Path(home) / NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    surface = cairo.PDFSurface(str(path), W, H)
    surface.set_metadata(cairo.PDFMetadata.TITLE, "Winter in the fells")
    surface.set_metadata(cairo.PDFMetadata.AUTHOR, "Alex Rivera")
    ctx = cairo.Context(surface)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        # The cover
        y = picture(ctx, "night-waves", "1800x1200+1200+300", tmp, MARGIN, MARGIN, W - 2 * MARGIN) + 48
        y = text(ctx, "Winter in the fells", MARGIN, y, 34, INK, bold=True)
        y = text(ctx, "Hut to hut on skis: a field guide for four short days", MARGIN, y + 4, 15, MUTED)
        text(ctx, "Alex Rivera · January 2027", MARGIN, H - MARGIN, 10, MUTED)
        surface.add_outline(cairo.PDF_OUTLINE_ROOT, "Cover", "page=1", 0)
        for n, (title, pic, paras) in enumerate(CHAPTERS, start=2):
            surface.show_page()
            text(ctx, f"{n - 1:02d}", MARGIN, MARGIN + 10, 11, ACCENT, bold=True)
            y = text(ctx, title, MARGIN, MARGIN + 44, 24, INK, bold=True) + 8
            if pic:
                y = picture(ctx, *pic, tmp, MARGIN, y, W - 2 * MARGIN) + 30
            for p in paras:
                y = text(ctx, p, MARGIN, y, 11.5, INK, lead=1.55) + 10
            text(ctx, f"Winter in the fells · {n}", MARGIN, H - MARGIN + 20, 9, MUTED)
            surface.add_outline(cairo.PDF_OUTLINE_ROOT, title, f"page={n}", 0)
        surface.finish()
    return path
