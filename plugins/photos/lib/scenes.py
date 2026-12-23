"""Drawn landscapes for the made-up library (sample.py --scenes): skies, hills, water, a sun or a moon, in the shapes
photos come in, so the window can be looked at and pictured without anyone's own photos. Needs python3-cairo."""
import colorsys
import io
import math
import random

SHAPES = ((3, 2), (3, 2), (4, 3), (4, 3), (2, 3), (3, 4), (3, 4), (1, 1), (16, 9), (3, 1))
# The sky at its top and by the horizon, and the ground: hue, saturation, value
LOOKS = (((.58, .55, .75), (.55, .2, .95), (.33, .5, .35)), ((.72, .6, .3), (.05, .65, .95), (.7, .45, .16)),
         ((.6, .8, .12), (.62, .6, .35), (.6, .5, .08)), ((.55, .25, .8), (.1, .15, .95), (.12, .4, .5)),
         ((.95, .4, .55), (.08, .6, 1), (.93, .5, .22)), ((.5, .3, .6), (.5, .08, .9), (.45, .3, .3)))


def _paint(c, w, h, rnd):
    import cairo
    top, low, ground = rnd.choice(LOOKS)
    shift = rnd.uniform(-.04, .04)
    rgb = lambda t, k=1.0: colorsys.hsv_to_rgb((t[0] + shift) % 1, t[1], min(1, t[2] * k))     # noqa: E731
    line = h * rnd.uniform(.45, .68)
    sky = cairo.LinearGradient(0, 0, 0, line)
    sky.add_color_stop_rgb(0, *rgb(top))
    sky.add_color_stop_rgb(1, *rgb(low))
    c.set_source(sky)
    c.paint()
    x, y, r = w * rnd.uniform(.15, .85), line * rnd.uniform(.25, .95), min(w, h) * rnd.uniform(.04, .1)
    glow = cairo.RadialGradient(x, y, r * .6, x, y, r * 6)
    glow.add_color_stop_rgba(0, 1, .97, .85, .9)
    glow.add_color_stop_rgba(.12, 1, .93, .75, .35)
    glow.add_color_stop_rgba(1, 1, .9, .7, 0)
    c.set_source(glow)
    c.paint()
    layers = rnd.randint(2, 4)
    for i in range(layers):         # hills, the far ones paler
        base, tall = line + (h - line) * i / layers * .7, h * rnd.uniform(.05, .2)
        waves = [(rnd.uniform(1, 7), rnd.uniform(0, 7), rnd.uniform(.2, 1)) for _ in range(4)]
        k = (i + 1) / layers
        c.set_source_rgb(*(a * (1 - k) + b * k for a, b in zip(rgb(low, .8), rgb(ground))))
        c.move_to(0, h)
        for s in range(81):
            c.line_to(w * s / 80, base - tall * sum(a * math.sin(f * s / 80 * 3 + p) for f, p, a in waves) / 3)
        c.line_to(w, h)
        c.fill()
    if rnd.random() < .45:          # water in front
        y = line + (h - line) * .6
        water = cairo.LinearGradient(0, y, 0, h)
        water.add_color_stop_rgb(0, *rgb(low, .85))
        water.add_color_stop_rgb(1, *rgb(top, .7))
        c.set_source(water)
        c.rectangle(0, y, w, h - y)
        c.fill()
        c.set_source_rgba(1, 1, 1, .16)
        for _ in range(40):
            c.rectangle(w * rnd.random(), y + (h - y) * rnd.random(), w * rnd.uniform(.02, .12), max(1, h * .003))
        c.fill()


def scene(seed, long=1600):
    """A JPEG's bytes: (w, h) by the seed, its longer side long"""
    import cairo
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    rnd = random.Random(seed)
    a, b = SHAPES[seed % len(SHAPES)]
    w, h = round(long * a / max(a, b)), round(long * b / max(a, b))
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
    _paint(cairo.Context(surface), w, h, rnd)
    png = io.BytesIO()
    surface.write_to_png(png)
    loader = GdkPixbuf.PixbufLoader()
    loader.write(png.getvalue())
    loader.close()
    return bytes(loader.get_pixbuf().save_to_bufferv("jpeg", ["quality"], ["88"])[1])
