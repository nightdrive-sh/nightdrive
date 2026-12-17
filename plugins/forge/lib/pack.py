"""Different models on one bed (#4585): their boxes laid side by side, each as it is or turned a quarter.

Forge does it rather than PrusaSlicer's own arranging, as with copies (plate.py): the window knows at once what fits and
which model is left for the next plate, and the places are the ones printed, not read back from the slicer's G-code. Boxes
take more room than outlines would; in return it is sure that brims don't meet.
"""
import math

import rules
from plate import GAP

STEP = 0.05                 # of the bed: how much bigger a square is tried next
EPS = 1e-6


def cut(free, x, y, w, d):
    """The free boxes (x, y, w, d) once one is taken: what is left of each around it, without those inside another."""
    out = []
    for fx, fy, fw, fd in free:
        if x >= fx + fw - EPS or x + w <= fx + EPS or y >= fy + fd - EPS or y + d <= fy + EPS:
            out.append((fx, fy, fw, fd))
            continue
        out += [b for b in ((fx, fy, x - fx, fd), (x + w, fy, fx + fw - x - w, fd),
                            (fx, fy, fw, y - fy), (fx, y + d, fw, fy + fd - y - d)) if min(b[2:]) > EPS]
    out = list(dict.fromkeys(out))
    return [a for a in out if not any(b is not a and b[0] <= a[0] + EPS and b[1] <= a[1] + EPS
                                      and b[0] + b[2] >= a[0] + a[2] - EPS and b[1] + b[3] >= a[1] + a[3] - EPS
                                      and (b[2] * b[3] > a[2] * a[3] + EPS or out.index(b) < out.index(a)) for b in out)]


def fill(boxes, order, room):
    """{box: (its corner, its turn)} for those that fit, taken in this order: each where it leaves the least beside it."""
    free, found = [(0.0, 0.0, room[0] + GAP, room[1] + GAP)], {}
    full = set()                    # a size that didn't fit won't later either
    for i in order:
        w, d = boxes[i][0] + GAP, boxes[i][1] + GAP
        if (w, d) in full:
            continue
        spots = [(min(fw - a, fd - b), max(fw - a, fd - b), turn, fy, fx, a, b) for fx, fy, fw, fd in free
                 for a, b, turn in ((w, d, 0), (d, w, 90)) if a <= fw + EPS and b <= fd + EPS]
        if not spots:
            full.add((w, d))
            continue
        _, _, turn, y, x, a, b = min(spots)
        found[i] = (x, y, turn)
        free = cut(free, x, y, a, b)
    return found


def lay(models, bed):
    """models: (size, brim, copies) each. Returns the places of each, (x, y, turn) with x, y its middle: fewer than its
    copies when the bed is full. Every model gets its first place before any gets its second."""
    items = [(m, n) for m, (_, _, copies) in enumerate(models) for n in range(copies)]
    boxes = [(models[m][0][0] + 2 * models[m][1], models[m][0][1] + 2 * models[m][1]) for m, _ in items]
    room = (bed[0] - 2 * rules.BARE, bed[1] - 2 * rules.BARE)
    orders = [sorted(range(len(items)), key=lambda i: (items[i][1] > 0, -big(boxes[i])))
              for big in (lambda b: b[0] * b[1], max, sum)]
    # The smallest square they all fit in, so they lie close together in the middle
    share = math.sqrt(sum(w * d for w, d in boxes) / (room[0] * room[1]))
    found = {}
    while share < 1 and len(found) < len(items):
        found = fill(boxes, orders[0], (room[0] * share, room[1] * share))
        share += STEP
    if len(found) < len(items):
        found = max((fill(boxes, o, room) for o in orders),
                    key=lambda f: (len({items[i][0] for i in f}), len(f), sum(boxes[i][0] * boxes[i][1] for i in f)))
    laid = {i: (x, y, *(boxes[i] if not turn else boxes[i][::-1]), turn) for i, (x, y, turn) in found.items()}
    if not laid:
        return [[] for _ in models]
    off = [bed[a] / 2 - (min(p[a] for p in laid.values()) + max(p[a] + p[a + 2] for p in laid.values())) / 2 for a in (0, 1)]
    out = [[] for _ in models]
    # The first and biggest at the back, where it doesn't hide the others from the eye
    for i, (x, y, w, d, turn) in sorted(laid.items()):
        out[items[i][0]].append((round(x + w / 2 + off[0], 3), round(bed[1] - (y + d / 2 + off[1]), 3), turn))
    return out


def extent(models, places):
    """(x, y) mm they take together; the brims with them."""
    ends = []
    for (size, brim, _), at in zip(models, places, strict=True):
        for x, y, turn in at:
            w, d = (size[1], size[0]) if turn else size[:2]
            ends.append((x - w / 2 - brim, y - d / 2 - brim, x + w / 2 + brim, y + d / 2 + brim))
    return tuple(max(e[a + 2] for e in ends) - min(e[a] for e in ends) for a in (0, 1))
