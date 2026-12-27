"""Keeping a route to the way that was picked for it, whatever stops are put on it later (#6082). Valhalla has no name for a way and
finds the best one anew by each new stop, so the picked one is known by some points of it (its hold), and those between two of the
route's places are asked to be gone through there (valhalla.py). They are no stops: nothing tells of them to the user.

A hold is [[lat, lng, heading or None] …], SAMPLES even ones along the way: by them it is known where on it a stop is. Those with a
heading are its pins, the points gone through, where some other way found with it doesn't go, and for each of the others one at least where that
one doesn't. The heading keeps one off the other
carriageway and off a road that crosses there."""
import math

SAMPLES = 64
PINS, MORE = 5, 3       # spread along it, and for stretches these miss: with both ends they fit in one request (valhalla.LOCATIONS)
CELL = 0.0015           # degrees of latitude, some 170 m: as near another way, it is the same road
AT = 50                 # metres: a way found again goes this near each pin
CLEAR = 500             # metres from a stop, or a twentieth of a short way, where no pin is: it would only ask for a turn back


def _flat(p, by):
    """A point (lat, lng) in metres from another"""
    return (p[1] - by[1]) * 111320 * math.cos(math.radians(by[0])), (p[0] - by[0]) * 110574


def _apart(a, b):
    return math.hypot(*_flat(a, b))


def _spot(p, a, b):
    """The nearest to p of the piece from a to b: (metres from p, how far along the piece, 0 to 1)"""
    (ax, ay), (bx, by) = _flat(a, p), _flat(b, p)
    dx, dy = bx - ax, by - ay
    long = dx * dx + dy * dy
    t = max(0, min(1, -(ax * dx + ay * dy) / long)) if long else 0
    return math.hypot(ax + t * dx, ay + t * dy), t


def _samples(way):
    """[(lat, lng, heading, whether a pin may be there)], even ones, the ends too. None on a ferry: there is no road to be on"""
    line, gone = [(p[1], p[0]) for p in way["line"]], [0]
    for a, b in zip(line, line[1:]):
        gone.append(gone[-1] + _apart(a, b))
    if len(line) < 2 or not gone[-1]:
        return []
    sea = [(s["first"], s["last"]) for s in way["steps"] if s["glyph"] == "ship"]
    out, i = [], 0
    for n in range(SAMPLES):
        at = gone[-1] * n / (SAMPLES - 1)
        while i < len(line) - 2 and gone[i + 1] < at:
            i += 1
        a, b = line[i], line[i + 1]
        t = (at - gone[i]) / (gone[i + 1] - gone[i]) if gone[i + 1] > gone[i] else 0
        x, y = _flat(b, a)
        out.append((round(a[0] + (b[0] - a[0]) * min(1, t), 5), round(a[1] + (b[1] - a[1]) * min(1, t), 5), round(math.degrees(math.atan2(x, y))) % 360,
                    not any(first <= i < last for first, last in sea)))
    return out


def _cell(lat, lng):
    return math.floor(lat / CELL), math.floor(lng / CELL / 2)


def _cells(way):
    """Those a way goes through"""
    out = set()
    for (x1, y1), (x2, y2) in zip(way["line"], way["line"][1:]):
        many = max(1, math.ceil(max(abs(y2 - y1) / CELL, abs(x2 - x1) / CELL / 2)))
        out.update(_cell(y1 + (y2 - y1) * k / many, x1 + (x2 - x1) * k / many) for k in range(many + 1))
    return out


def _runs(fine):
    """[(first, last)] of the stretches of a list that are true"""
    out = []
    for i, v in enumerate(fine):
        if v and out and out[-1][1] == i - 1:
            out[-1] = (out[-1][0], i)
        elif v:
            out.append((i, i))
    return out


def mark(ways):
    """Gives each of the ways found between two places its hold"""
    cells = [_cells(w) for w in ways] if len(ways) > 1 else [set()]
    for n, way in enumerate(ways):
        samples, others = _samples(way), [c for i, c in enumerate(cells) if i != n]
        inner = [0 < i < len(samples) - 1 and s[3] for i, s in enumerate(samples)]

        def away(s, c):
            y, x = _cell(s[0], s[1])
            return not any((y + j, x + k) in c for j in (-1, 0, 1) for k in (-1, 0, 1))
        off = [[fine and away(s, c) for s, fine in zip(samples, inner)] for c in others]
        runs = _runs([any(v) for v in zip(*off)]) or _runs(inner)
        # The next one always where the longest piece is still free of them
        many = [0] * len(runs)
        for _ in range(PINS if runs else 0):
            k = max(range(len(runs)), key=lambda k: (runs[k][1] - runs[k][0] + 1) / (many[k] + 1))
            many[k] += 1
        pins = {round(a + (b - a) * (j + 1) / (m + 1)) for (a, b), m in zip(runs, many) for j in range(m)}
        # A way far off all along makes one long stretch of it all, where a short one beside another way would be missed: the longest
        # such of each other way first
        short = sorted(((k > 0, a - b, a, b) for v in off for k, (a, b) in enumerate(sorted(_runs(v), key=lambda r: r[0] - r[1]))))
        for _, _, a, b in short:
            if len(pins) < PINS + MORE and not any(a <= i <= b for i in pins):
                pins.add((a + b) // 2)
        way["hold"] = [[lat, lng, heading if i in pins else None] for i, (lat, lng, heading, _) in enumerate(samples)]
    return ways


def _on(hold, p):
    """Where on the way a place is: (metres from it, samples from its start)"""
    return min(((off, i + t) for i, (off, t) in ((i, _spot(p, a, b)) for i, (a, b) in enumerate(zip(hold, hold[1:])))), default=(0, 0))


def between(hold, places):
    """The pins to go through on each part of a route, [[[lat, lng, heading] …] …]: those of the way between its two places.
    A part that goes back along the way, or on from its end, has none; nor is there one so near a stop aside that the way to it would be gone back for"""
    long = sum(_apart(a, b) for a, b in zip(hold, hold[1:]))
    spots = [_on(hold, p) for p in places]
    clear = [(p, max(off, min(CLEAR, long / 20))) for p, (off, _) in zip(places, spots)]
    pins = [(i, p) for i, p in enumerate(hold) if p[2] is not None and not any(_apart(p, by) < room for by, room in clear)]
    return [[p for i, p in pins if a < i < b] for (_, a), (_, b) in zip(spots, spots[1:])]


def which(ways, hold):
    """Which of the ways found is the one held, None when none is any more"""
    pins = [p for p in hold if p[2] is not None]
    far = [max((min(_spot(p, (a[1], a[0]), (b[1], b[0]))[0] for a, b in zip(w["line"], w["line"][1:])) for p in pins), default=AT + 1) for w in ways]
    best = min(range(len(ways)), key=far.__getitem__, default=None)
    return best if best is not None and far[best] <= AT else None


def read(value):
    """One the window gave, or None"""
    try:
        hold = [[float(lat), float(lng), None if heading is None else int(heading) % 360] for lat, lng, heading in value or ()]
    except (TypeError, ValueError):
        return None
    return hold if len(hold) > 1 and all(abs(p[0]) <= 90 and abs(p[1]) <= 180 for p in hold) else None
