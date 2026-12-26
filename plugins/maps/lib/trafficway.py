"""Which traffic disturbances are on a route (#6064): those whose road the route goes along, not those of a road it only crosses or runs
beside. The sources' lines are of other maps than the route's, so the same road is a few metres off."""
import math

UP = 111320             # metres in a degree of latitude
ASIDE = 35              # metres between the two maps' same road, the other carriageway's line with it
TURN = 30               # degrees between their directions, either way round
STEP = 20               # metres between the points of a disturbance's line that are looked at
LEAST = 300             # metres of it the route has to go along, or half of a shorter one: a road beside it for a junction's length isn't its own
CELL = 0.005            # degrees of latitude, twice that of longitude: some 550 m a side in the north


def _cell(lng, lat):
    return math.floor(lng / CELL / 2), math.floor(lat / CELL)


def _pieces(line):
    """The way's pieces by the cells they are in or next to: (x, y, dx, dy, metres before it, its metres), in metres from 0,0 of the
    latitude they are at"""
    cells, gone = {}, 0.0
    for (ax, ay), (bx, by) in zip(line, line[1:]):
        wide = UP * math.cos(math.radians((ay + by) / 2))
        long = math.hypot((bx - ax) * wide, (by - ay) * UP)
        if not long:
            continue
        piece, (x1, y1), (x2, y2) = (ax, ay, bx, by, gone, long), _cell(ax, ay), _cell(bx, by)
        gone += long
        for x in range(min(x1, x2) - 1, max(x1, x2) + 2):
            for y in range(min(y1, y2) - 1, max(y1, y2) + 2):
                cells.setdefault((x, y), []).append(piece)
    return cells, gone


def _beside(lng, lat, heading, cells):
    """How far along the way it goes by a point, the first time, in about the same direction (heading None: any); None when it doesn't"""
    best, wide = None, UP * math.cos(math.radians(lat))
    for ax, ay, bx, by, gone, long in cells.get(_cell(lng, lat), ()):
        x, y, dx, dy = (lng - ax) * wide, (lat - ay) * UP, (bx - ax) * wide, (by - ay) * UP
        t = max(0, min(1, (x * dx + y * dy) / (dx * dx + dy * dy)))
        if math.hypot(x - t * dx, y - t * dy) > ASIDE:
            continue
        if heading is not None:
            off = abs(math.degrees(math.atan2(dy, dx) - heading)) % 180
            if min(off, 180 - off) > TURN:
                continue
        if best is None or gone + t * long < best:
            best = gone + t * long
    return best


def _walk(line):
    """Points STEP apart along a line, each with its direction"""
    for (ax, ay), (bx, by) in zip(line, line[1:]):
        dx, dy = (bx - ax) * UP * math.cos(math.radians((ay + by) / 2)), (by - ay) * UP
        many = max(1, round(math.hypot(dx, dy) / STEP))
        for i in range(many):
            t = (i + 0.5) / many
            yield ax + (bx - ax) * t, ay + (by - ay) * t, math.atan2(dy, dx), math.hypot(dx, dy) / many


def on(items, line, metres):
    """[(item, metres from the start)] of those on the way, whose own length is `metres`"""
    cells, long = _pieces(line)
    scale, out = metres / long if long else 1, []
    for i in items:
        if not i["lines"]:
            first = _beside(*i["at"], None, cells)
            if first is not None:
                out.append((i, round(first * scale)))
            continue
        whole, shared, first = 0.0, 0.0, None
        for piece in i["lines"]:
            for lng, lat, heading, step in _walk(piece):
                whole += step
                at = _beside(lng, lat, heading, cells)
                if at is not None:
                    shared += step
                    first = at if first is None else min(first, at)
        if first is not None and shared >= min(LEAST, whole / 2):
            out.append((i, round(first * scale)))
    return out
