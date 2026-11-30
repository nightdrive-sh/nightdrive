"""An app's name as Nightdrive's wordmark draws it (#3978): bold JetBrains Mono outlined into an SVG path, so the
sidebar's name (kit/AppTitle.qml) is drawn from its curves instead of the font's text renderer, crisp at any scale.

    python3 app_wordmark.py TEXT OUT.svg [--size PX] [--fill flat|gradient]

The canvas is the Text item's box at that pixel size (the font's line height, the letters' advances with
AppTitle's tracking), so it takes the Text's place without moving anything. The cursor stays AppTitle's own, in the
theme's colour. flat fills it white (Theme.title); gradient with the logo's white → lilac → violet.
Needs fonttools (pip install fonttools) and the JetBrains Mono fonts."""
import argparse
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

FONT = "/usr/share/fonts/jetbrains-mono-fonts/JetBrainsMono-Bold.otf"
TRACKING = -0.8 / 17        # AppTitle's letterSpacing, in em


def wordmark(text, size, fill):
    f = TTFont(FONT)
    gs, cmap = f.getGlyphSet(), f.getBestCmap()
    upm = f["head"].unitsPerEm
    s = size / upm
    ascent, descent = f["hhea"].ascent * s, -f["hhea"].descent * s
    pen = SVGPathPen(gs, lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
    x = 0.0
    for ch in text:
        g = cmap[ord(ch)]
        gs[g].draw(TransformPen(pen, (s, 0, 0, -s, x, ascent)))
        x += gs[g].width * s + TRACKING * size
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
    o = a.parse_args()
    open(o.out, "w").write(wordmark(o.text, o.size, o.fill))
