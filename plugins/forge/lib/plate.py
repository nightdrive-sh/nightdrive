"""Copies on the bed (#4468): a grid of the model's own box, in the middle of the bed.

Forge lays them out itself rather than with the slicer's --duplicate, so the window knows at once how many fit, and
plate.3mf shows what is printed.
"""
import math

import rules

GAP = 5.0                   # mm between two copies, with their brims added


def grid(size, bed, brim=0.0):
    """(columns, rows) that fit."""
    edge = rules.BARE + brim
    gap = GAP + 2 * brim
    return tuple(max(1, math.floor((bed[i] - 2 * edge + gap + 1e-6) / (size[i] + gap))) for i in (0, 1))


def most(size, bed, brim=0.0):
    columns, rows = grid(size, bed, brim)
    return columns * rows


def places(copies, size, bed, brim=0.0):
    """The middles of the copies, or None when they don't all fit. As near a square as they go."""
    columns, rows = grid(size, bed, brim)
    if not 1 <= copies <= columns * rows:
        return None
    gap = GAP + 2 * brim
    step = (size[0] + gap, size[1] + gap)
    wide = min((c for c in range(1, columns + 1) if math.ceil(copies / c) <= rows),
               key=lambda c: max(c * step[0], math.ceil(copies / c) * step[1]))
    deep = math.ceil(copies / wide)
    out = []
    for i in range(copies):
        row, column = divmod(i, wide)
        in_row = wide if row < deep - 1 else copies - wide * (deep - 1)
        out.append((bed[0] / 2 + (column - (in_row - 1) / 2) * step[0], bed[1] / 2 + (row - (deep - 1) / 2) * step[1]))
    return out
