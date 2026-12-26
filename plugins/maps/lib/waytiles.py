"""The places of some kinds beside a part of a way (#6062), from the map's own tiles as services.py has them. A drive across a
country goes through hundreds of the tiles that have every place, so those are read only round a few spots of it: the towns and the
motorway's junctions near the time asked for, which a handful of coarser tiles tell. What was read is on the disk for a week."""
import math
from concurrent.futures import ThreadPoolExecutor

import chargers
import fetch
import mvt
import services

COARSE = 10             # the tiles that have the towns, villages and junctions: some 20 km wide in Finland
ALL = 40                # tiles: a stretch that takes no more is read whole
ROUND = 1               # tiles each way round a spot: over a kilometre
APART = 2500            # metres: two spots nearer than that are one
TOWNS = {"city": 8, "town": 8, "village": 3, "junction": 3}     # which are looked at first: worth so many minutes of the way


class Way:
    """A way of valhalla.py's by the time gone, without the stops' own: where it is at a second, and at which one it passes a place"""
    def __init__(self, way):
        import chargeplan
        self.gone = chargeplan.Gone(way, {"use": 0, "winter": 0, "usable": 1})
        self.seconds = self.gone.seconds[-1]
        ends = [*(p["point"] for p in way["parts"]), len(way["line"])]
        self.parts = []             # (its line, its first metre by the steps, how many of those to one of the line)
        for n in range(len(way["parts"])):
            line = way["line"][ends[n]:ends[n + 1]]
            long = chargers._thin(line)[-1][2]
            first, last = (self.gone.metres[self.gone.starts[i]] for i in (n, n + 1))
            self.parts.append((line, first, (last - first) / long if long else 0))

    def passed(self, places, aside):
        """[(place, seconds, metres from the start, metres aside, which part)] of the { lat, lng } within `aside` metres. One passed twice,
        there and back, comes for each"""
        out = []
        for n, (line, first, scale) in enumerate(self.parts):
            for p, along, off in chargers.passed(places, line, aside):
                metres = first + along * scale
                out.append((p, self.gone.at(metres)[1], metres, off, n))
        return out

    def between(self, start, end):
        """The points of the way from one second to another, a few hundred metres apart: [(lat, lng)]"""
        out = []
        for line, first, scale in self.parts:
            for lng, lat, along in chargers._thin(line, 300):
                if start <= self.gone.at(first + along * scale)[1] <= end:
                    out.append((lat, lng))
        return out


def _at(lat, lng, zoom):
    n, up = 2 ** zoom, math.radians(max(-85.05, min(85.05, lat)))
    return math.floor((lng + 180) / 360 * n), max(0, min(n - 1, math.floor((1 - math.asinh(math.tan(up)) / math.pi) / 2 * n)))


def _round(points, zoom, more):
    """The tiles under the points, and `more` each way round them"""
    n, under = 2 ** zoom, {_at(lat, lng, zoom) for lat, lng in points}
    return {((x + i) % n, y + j) for x, y in under for i in range(-more, more + 1) for j in range(-more, more + 1) if 0 <= y + j < n}


def _towns(data, x, y):
    out = []
    for layer, key in (("place", "class"), ("transportation_name", "subclass")):
        out += [[round(lat, 5), round(lng, 5), p[key]] for _, p, lat, lng in mvt.points(data, layer, COARSE, x, y) if p.get(key) in TOWNS]
    return out


class Around:
    """Reads the tiles, each once; trouble: why one didn't come. The rest do without it. looked: how many of the detailed ones"""
    def __init__(self, lang):
        self.lang, self.trouble, self.kept, self.looked, self.template = lang, "", {}, 0, services._template()

    def _read(self, at, how):
        def one(t):
            try:
                return how(t)
            except fetch.Error as e:
                self.trouble = str(e)
                return []
        with ThreadPoolExecutor(services.AT_ONCE) as pool:
            return [r for rows in pool.map(one, sorted(at)) for r in rows]

    def spots(self, way, start, end, aside):
        """The towns and junctions the way goes by between two seconds, [(lat, lng, what, seconds)]"""
        rows = self._read(_round(way.between(start, end), COARSE, 0), lambda t: services.kept_tile("towns", COARSE, t, self.template, _towns))
        found = way.passed([{"lat": r[0], "lng": r[1], "what": r[2]} for r in rows], aside)
        return [(p["lat"], p["lng"], p["what"], seconds) for p, seconds, *_ in found if start <= seconds <= end]

    def services(self, tiles):
        """The rows of services.py's _tile of them all, those read before too: beside a charger only a few of a town's were of use"""
        def read(t):
            self.kept[t] = services._tile(t, self.template, self.lang)
            return ()
        new = tiles - set(self.kept)
        self.looked += len(new)
        self._read(new, read)
        return [r for t in sorted(tiles) for r in self.kept.get(t, ())]


def best(spots, target, worth=1):
    """The spots by how near the time wanted they are, a town before a village (by `worth` times the minutes); one for those beside
    each other"""
    out = []
    for s in sorted(spots, key=lambda s: abs(s[3] - target) / 60 - worth * TOWNS[s[2]]):
        if all(services.metres(s, o) > APART for o in out):
            out.append(s)
    return out


def groups(around, way, start, end, target, aside, far=False, size=4):
    """The tiles to look in, a group at a time and the most promising first: the caller stops at the first that has enough. far: a long
    stretch, of which only a few spots can be looked at, so the towns come well before the rest"""
    points = way.between(start, end)
    whole = _round(points, services.ZOOM, ROUND)
    if len(whole) <= ALL:
        yield whole
        return
    spots = best(around.spots(way, start, end, aside), target, 10 if far else 1)
    for i in range(0, len(spots), size):
        yield _round([(lat, lng) for lat, lng, *_ in spots[i:i + size]], services.ZOOM, ROUND)
