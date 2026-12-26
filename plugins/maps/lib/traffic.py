"""Traffic disturbances (accidents, road works, closed roads) for the map, a route and the terminal (#6064), from the sources that cover
the place. A source is a module here with a line in SOURCES (README.md › Adding a traffic source); all else knows only the shape made here:

  {id, source, kind (traffic.json's), title, details (lines), language, start, end (s since 1970, 0: not told), severity ("", low,
   medium, high), link, lines [[[lng, lat] …] …] ([] for a point), at [lng, lat]: where its mark is}

Each feed of a source is kept on the disk and asked anew no oftener than the source says, whoever asks here: the window, Companion,
the terminal, Claude. One that fails says so in its own `trouble` and doesn't take the others with it."""
import argparse
import contextlib
import fcntl
import hashlib
import importlib
import json
import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import fetch

# Those asked, in the order their credits show. MAPS_TRAFFIC names others for the tests, "" none
SOURCES = ("digitraffic",)
KINDS = json.loads(Path(__file__).with_name("traffic.json").read_text())
ORDER = [k["id"] for k in KINDS]        # on a route the first ones come first
SEVERITIES = ("low", "medium", "high")
AGAIN = 60              # s after a failed try, before the next
STALE = 1800            # s: an older copy than this (or four turns of its feed) isn't shown when a new one can't be had
CLOSE = 5               # metres a line may be off its source's when its points are thinned
FAR = 50000             # metres: nothing further off is near a point
FORMAT = 1              # of the copies on the disk
UP = 111320             # metres in a degree of latitude


def sources():
    named = os.environ.get("MAPS_TRAFFIC")
    return [importlib.import_module(n) for n in (SOURCES if named is None else named.split())]


# The shape ----------------------------------------------------------------------------------------------------------------
def _thin(line):
    """A line without the points that lie within CLOSE of it (Douglas and Peucker)"""
    wide = UP * math.cos(math.radians(line[0][1]))
    pts, keep, todo = [(x * wide, y * UP) for x, y in line], {0, len(line) - 1}, [(0, len(line) - 1)]
    while todo:
        a, b = todo.pop()
        (ax, ay), (bx, by) = pts[a], pts[b]
        dx, dy = bx - ax, by - ay
        long, worst, at = dx * dx + dy * dy, CLOSE, None
        for i in range(a + 1, b):
            x, y = pts[i][0] - ax, pts[i][1] - ay
            t = max(0, min(1, (x * dx + y * dy) / long)) if long else 0
            off = math.hypot(x - t * dx, y - t * dy)
            if off > worst:
                worst, at = off, i
        if at:
            keep.add(at)
            todo += [(a, at), (at, b)]
    return [line[i] for i in sorted(keep)]


def metres(a, b):
    return math.hypot((b[0] - a[0]) * UP * math.cos(math.radians((a[1] + b[1]) / 2)), (b[1] - a[1]) * UP)


def _middle(line):
    """Halfway along it"""
    left = sum(metres(a, b) for a, b in zip(line, line[1:])) / 2
    for a, b in zip(line, line[1:]):
        long = metres(a, b)
        if long and left <= long:
            return [round(a[i] + (b[i] - a[i]) * left / long, 5) for i in (0, 1)]
        left -= long
    return line[0]


def _spot(p):
    lng, lat = float(p[0]), float(p[1])
    if not (abs(lng) <= 180 and abs(lat) <= 90):
        raise ValueError(p)
    return [round(lng, 5), round(lat, 5)]


def shaped(source, given):
    """What a source gave as the shape above, or None: an area has no spot on a road, and one that is broken none either"""
    try:
        g = given.get("geometry") or {}
        kind, at = g.get("type"), g.get("coordinates")
        lines = [[_spot(p) for p in line] for line in ([at] if kind == "LineString" else at if kind == "MultiLineString" else [])]
        lines = [_thin(line) for line in lines if len(line) > 1]
        if lines:
            spot = _middle(max(lines, key=lambda line: sum(metres(a, b) for a, b in zip(line, line[1:]))))
        elif kind in ("Point", "MultiPoint"):
            spot = _spot(at if kind == "Point" else at[0])
        else:
            return None
        text = lambda k: str(given.get(k) or "").strip()        # noqa: E731
        what = given.get("kind") if given.get("kind") in ORDER else "other"
        return {"id": f"{source.ID}:{given['id']}", "source": source.ID, "kind": what, "title": text("title") or next(k["label"] for k in KINDS if k["id"] == what),
                "details": text("details"), "language": text("language"), "start": int(given.get("start") or 0), "end": int(given.get("end") or 0),
                "severity": given.get("severity") if given.get("severity") in SEVERITIES else "",
                "link": text("link") if text("link").startswith("https://") else "", "lines": lines, "at": spot}
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        return None


# What is kept -------------------------------------------------------------------------------------------------------------
def folder():
    return fetch.folder() / "traffic"       # not beside the answers, of which fetch.py lets the oldest go


def _read(path):
    try:
        d = json.loads(path.read_text())
        return d if d["format"] == FORMAT else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _fresh(when, age):
    return 0 <= time.time() - when < age


@contextlib.contextmanager
def _locked(path):
    """One process asks at a time; the next finds it done. On a disk that can't be written each asks for itself"""
    f = None
    with contextlib.suppress(OSError):
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        f = open(path.with_suffix(".lock"), "a")
        fcntl.flock(f, fcntl.LOCK_EX)
    try:
        yield
    finally:
        if f:
            f.close()


def _write(path, data):
    """A full disk costs the copy, not the answer (as fetch.py)"""
    part = path.with_suffix(".part")
    with contextlib.suppress(OSError):
        part.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
        part.replace(path)


def _feed(source, feed, every, box):
    """{read, items, trouble} of one feed: the copy while it is fresh, else asked for"""
    name = f"{source.ID}-{feed}" + ("" if box is None else "-" + hashlib.sha1(repr(box).encode()).hexdigest()[:12])
    path = folder() / f"{name}.json"
    d = _read(path)
    if not (d and _fresh(d["tried"], AGAIN if d["trouble"] else every)):
        with _locked(path):
            d = _read(path)
            if not (d and _fresh(d["tried"], AGAIN if d["trouble"] else every)):
                now = time.time()
                try:
                    items = [i for i in (shaped(source, g) for g in source.read(feed, box)) if i]
                    d = {"format": FORMAT, "tried": now, "read": now, "items": items, "trouble": ""}
                except fetch.Error as e:
                    d = {"read": 0, "items": [], **(d or {}), "format": FORMAT, "tried": now, "trouble": str(e)}
                except Exception as e:          # noqa: BLE001  a source's own slip is its own trouble, whatever it is
                    print(f"{source.ID}: {type(e).__name__}: {e}", file=sys.stderr)
                    d = {"read": 0, "items": [], **(d or {}), "format": FORMAT, "tried": now, "trouble": "The traffic service sent an unexpected answer."}
                _write(path, d)
                if box is not None:
                    _sweep(source, path)
    if d["trouble"] and not _fresh(d["read"], max(STALE, 4 * every)):
        return {**d, "items": []}
    return d


def _sweep(source, kept):
    """The copies of other squares a day old, of a source asked by them. Their locks stay: they are empty, and one may be held"""
    for old in folder().glob(f"{source.ID}-*.json"):
        with contextlib.suppress(OSError):          # another process sweeps too
            if old != kept and not _fresh(old.stat().st_mtime, 24 * 3600):
                old.unlink()


# Where --------------------------------------------------------------------------------------------------------------------
def inside(lng, lat, outline):
    """Whether a point is within an area"""
    out = False
    for (ax, ay), (bx, by) in zip(outline, (*outline[1:], outline[0])):
        if (ay > lat) != (by > lat) and lng < ax + (bx - ax) * (lat - ay) / (by - ay):
            out = not out
    return out


def bounds(points):
    return [min(p[0] for p in points), min(p[1] for p in points), max(p[0] for p in points), max(p[1] for p in points)]


def meet(a, b):
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def _asked(source, box):
    """The box a source is asked by: None for all of it, else whole degrees round what is wanted, so the next look finds the copy, and the
    service learns no more than that"""
    return None if source.WHOLE else [math.floor(box[0]), math.floor(box[1]), math.ceil(box[2]), math.ceil(box[3])]


def gather(box):
    """Those that hold now, from every source whose area comes into the box [west, south, east, north]:
    {items, sources: [{id, name, area {name, outline, box}, credit, asked, whole, trouble, read}]}"""
    now, all_of, items, told = time.time(), sources(), [], []
    jobs = [(s, feed, every) for s in all_of if meet(box, bounds(s.AREA["outline"])) for feed, every in s.FEEDS.items()]
    with ThreadPoolExecutor(max(1, len(jobs))) as pool:
        got = list(pool.map(lambda j: _feed(*j, _asked(j[0], box)), jobs))
    for s in all_of:
        mine = [d for (of, _, _), d in zip(jobs, got) if of is s]
        for d in mine:
            items += [i for i in d["items"] if i["start"] <= now and (not i["end"] or i["end"] > now)]
        told.append({"id": s.ID, "name": s.NAME, "area": {"name": s.AREA["name"], "outline": s.AREA["outline"], "box": bounds(s.AREA["outline"])}, "credit": s.CREDIT, "asked": bool(mine), "whole": s.WHOLE,
                     "trouble": next((d["trouble"] for d in mine if d["trouble"]), ""), "read": min((d["read"] for d in mine), default=0)})
    return {"items": items, "sources": told}


def covered(told):
    """The areas there are sources for, in words"""
    names = list(dict.fromkeys(s["area"]["name"] for s in told))
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def trouble(told):
    return " ".join(dict.fromkeys(s["trouble"] for s in told if s["trouble"]))


def layer(box):
    """For the map: those in the box and round it, with what the kinds are called"""
    d = gather(box)
    return {**d, "kinds": KINDS, "covers": covered(d["sources"])}


def _off(p, line):
    """Metres from a point to a line, whose points may be kilometres apart"""
    wide, best = UP * math.cos(math.radians(p[1])), math.inf
    pts = [((x - p[0]) * wide, (y - p[1]) * UP) for x, y in line]
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        dx, dy = bx - ax, by - ay
        long = dx * dx + dy * dy
        t = max(0, min(1, -(ax * dx + ay * dy) / long)) if long else 0
        best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best


def near(lat, lng, limit=10):
    """Those within FAR of a point, nearest first, with their distance"""
    up, side = FAR / UP, FAR / UP / max(0.01, math.cos(math.radians(lat)))
    d, here, out = gather([lng - side, lat - up, lng + side, lat + up]), [lng, lat], []
    for i in d["items"]:
        off = min((_off(here, line) for line in i["lines"]), default=metres(here, i["at"]))
        if off <= FAR:
            out.append({**i, "metres": round(off)})
    out.sort(key=lambda i: i["metres"])
    return {"items": out[:limit], "more": max(0, len(out) - limit), "sources": d["sources"], "covers": covered(d["sources"]), "trouble": trouble(d["sources"]),
            "here": any(inside(lng, lat, s["area"]["outline"]) for s in d["sources"])}


def along(ways):
    """For each way of valhalla.py's those on it, accidents first and each kind in driving order: metres, from the start. here: whether
    any of the way is in an area known, all: whether the whole of it is"""
    d = gather(bounds([p for way in ways for p in way["line"]]))
    return [_on(way, d) for way in ways]


def _on(way, d):
    import trafficway
    line = way["line"]
    items = [{**i, "metres": m} for i, m in trafficway.on(d["items"], line, way["metres"])]
    items.sort(key=lambda i: (ORDER.index(i["kind"]), i["metres"]))
    outlines = [s["area"]["outline"] for s in d["sources"]]
    known = [any(inside(*p, o) for o in outlines) for p in (*line[::max(1, len(line) // 200)], line[-1])]
    mine = [s for s in d["sources"] if any(inside(*p, s["area"]["outline"]) for p in line[::max(1, len(line) // 200)])]
    return {"items": items, "kinds": KINDS, "sources": d["sources"], "covers": covered(d["sources"]), "trouble": trouble(mine), "here": any(known), "all": all(known)}


def main():
    """The window's (app/Traffic.qml) and Companion's (config/companion/lib/mapsview.py): layer W,S,E,N; `maps traffic` is cli.py's"""
    ap = argparse.ArgumentParser(prog="traffic.py", allow_abbrev=False)
    ap.add_argument("do", choices=("layer",))
    ap.add_argument("box")
    a = ap.parse_args([" " + v if v[:1] == "-" and v[1:2].isdigit() else v for v in sys.argv[1:]])
    try:
        box = [float(v) for v in a.box.split(",")]
        if len(box) != 4 or not all(math.isfinite(v) for v in box):
            raise ValueError
    except ValueError:
        ap.error("the box is WEST,SOUTH,EAST,NORTH")
    if box[0] > box[2]:             # over the date line
        box[0], box[2] = -180, 180
    print(json.dumps(layer(box), ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
