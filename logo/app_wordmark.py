"""An app's name as Nightdrive's logo is made (#3978): a font's glyphs outlined into an SVG path, so the sidebar's
name (kit/AppTitle.qml logo) is drawn from its curves instead of the font's text renderer, crisp at any scale.
Bold JetBrains Mono with AppTitle's tracking, as the logo, unless --font and --tracking say otherwise (Inter was
tried for Tasks, which kept the logo's font).

    python3 app_wordmark.py TEXT OUT.svg [--size PX] [--fill flat|gradient] [--font FILE] [--tracking EM]

The canvas is a Text item's box at that pixel size (the font's line height, the letters' advances with the
tracking after each, as Qt counts it); AppTitle draws it at that width, centred in its own line. The cursor stays AppTitle's own, in the
theme's colour. flat fills it white (Theme.title); gradient with the logo's white → lilac → violet.
Needs fonttools (pip install fonttools) and the font (Fedora: jetbrains-mono-fonts, rsms-inter-fonts)."""
import argparse
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

FONT = "/usr/share/fonts/jetbrains-mono-fonts/JetBrainsMono-Bold.otf"
TRACKING = -0.8 / 17        # AppTitle's letterSpacing, in em


def wordmark(text, size, fill, font=FONT, tracking=TRACKING):
    f = TTFont(font)
    gs, cmap = f.getGlyphSet(), f.getBestCmap()
    upm = f["head"].unitsPerEm
    s = size / upm
    ascent, descent = f["hhea"].ascent * s, -f["hhea"].descent * s
    pen = SVGPathPen(gs, lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
    x = 0.0
    for ch in text:
        g = cmap[ord(ch)]
        gs[g].draw(TransformPen(pen, (s, 0, 0, -s, x, ascent)))
        x += gs[g].width * s + tracking * size
    w, h = x, ascent + descent      # Qt's Text counts the tracking after the last letter too
    defs, paint = "", "#ffffff"
    if fill == "gradient":
        defs = f'''
  <defs>
    <linearGradient id="t" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="{w:.2f}" y2="0">
      <stop offset="0" stop-color="#ffffff"/>
      <stop offset="0.4" stop-color="#e0bff2"/>
      <stop offset="1" stop-color="#c071eb"/>
    </linearGradient>
  </defs>'''
        paint = "url(#t)"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.2f} {h:.2f}" width="{w:.2f}" height="{h:.2f}" '
            f'role="img" aria-label="{text}">{defs}\n  <path fill="{paint}" d="{pen.getCommands()}"/>\n</svg>\n')


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("text")
    a.add_argument("out")
    a.add_argument("--size", type=float, default=17)
    a.add_argument("--fill", choices=("flat", "gradient"), default="flat")
    a.add_argument("--font", default=FONT, help="a font file (default: JetBrains Mono Bold)")
    a.add_argument("--tracking", type=float, default=TRACKING, help="letter-spacing in em (default: AppTitle's)")
    o = a.parse_args()
    open(o.out, "w").write(wordmark(o.text, o.size, o.fill, o.font, o.tracking))
