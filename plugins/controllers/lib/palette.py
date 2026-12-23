"""Novation's 128-colour palette: a Launchkey takes no RGB for its pads, only an index into it (the programmer's
reference, "Colour palette"; the same table as Studio's, plugins/studio/engine/src/lights.rs). From 4 to 59 it is
fourteen hues, four each: a pastel, the full colour and two darker ones."""
import colorsys

OFF, WHITE, GREY = 0, 3, 117        # GREY: a dim one
HUES = ((0, 4), (20, 8), (60, 12), (100, 16), (120, 20), (126, 24), (140, 28), (156, 32), (200, 36), (220, 40),
        (240, 44), (260, 48), (300, 52), (340, 56))
PASTEL, FULL, DIM = 0, 1, 2


def index(rgb, dim=False):
    """The palette's nearest to a colour (r, g, b, 0-255): by its hue, a pale one as the pastel; dim: about a third as
    bright. Its brightness isn't matched, as a pad has only these."""
    h, s, v = colorsys.rgb_to_hsv(*(max(0, min(255, c)) / 255 for c in rgb))
    if v <= 0:
        return OFF
    if s < 0.15:
        return GREY if dim else WHITE
    hue = h * 360
    base = min(HUES, key=lambda x: min(abs(hue - x[0]), 360 - abs(hue - x[0])))[1]
    return base + (DIM if dim else PASTEL if s < 0.5 else FULL)
