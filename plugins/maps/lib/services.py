#!/usr/bin/env python3
"""Services in an area by their kind (#6009): restaurants, petrol stations, groceries … (kinds.json). The places come from the
map's own tiles (OpenFreeMap), so that no one learns more than the map's server does already: each has its id, name and
point there, but no hours. Those, and the street, come from Nominatim for the nearest ones alone (nominatim.many).

The window asks `area`, shows it, and then `more`; the terminal and Claude ask near()."""
import argparse
import hashlib
import json
import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import fetch
import hours
import nominatim
import osmplace
import zone

KINDS = json.loads(Path(__file__).with_name("kinds.json").read_text())
CHOICES = [k["id"] for k in KINDS if k["tags"]]         # charging points are chargers.py's
TILES = os.environ.get("MAPS_TILES") or "https://tiles.openfreemap.org"
ZOOM = 14               # the tiles' deepest, which has every place
MOST = 100              # tiles a search: in a big city half a megabyte each
AT_ONCE = 4             # OpenFreeMap's terms, for an app that fetches many
LISTED = nominatim.MOST
AGE = 7 * 24 * 3600     # new tiles come once a week
KNOWN = 3000            # places whose hours are kept
RINGS = (1000, 3000)    # metres round a point: the wider one when the first has too few
NORTH = 1000            # tiles for those: they are small near the poles
FAR = "Zoom in to search here."


def _kind(name):
    return next(k for k in KINDS if k["id"] == name)


def _spot(lat, lng):
    n, up = 2 ** ZOOM, math.radians(max(-85.05, min(85.05, lat)))
    return math.floor((lng + 180) / 360 * n), max(0, min(n - 1, math.floor((1 - math.asinh(math.tan(up)) / math.pi) / 2 * n)))


def tiles(box, most=MOST):
    """The tiles over west, south, east, north; over the date line too, where west is the greater"""
    west, south, east, north = box
    (x1, y2), (x2, y1), n = _spot(south, west), _spot(north, east if east >= west else east + 360), 2 ** ZOOM
    if (x2 - x1 + 1) * (y2 - y1 + 1) > most:
        raise fetch.Error(FAR)
    return sorted({(x % n, y) for x in range(x1, x2 + 1) for y in range(y1, y2 + 1)})


def _template(fresh=False):
    return fetch.get(TILES, "planet", {}, 0 if fresh else 24 * 3600, service="map service")["tiles"][0]


def kept_tile(name, zoom, at, template, read):
    """What read(data, x, y) makes of a tile, from the disk while it is fresh"""
    x, y = at
    # Named as fetch.py's: a list of files isn't to tell where one has looked
    kept = fetch.folder() / "services" / (hashlib.sha1(f"{name} {x} {y}".encode()).hexdigest() + ".json")
    rows = fetch._read(kept, AGE)
    if rows is not None:
        return rows
    try:
        data = fetch.raw(template.format(z=zoom, x=x, y=y))
        if data is None:        # a week's tiles gone, whose address was still on the disk
            data = fetch.raw(_template(fresh=True).format(z=zoom, x=x, y=y))
        if data is None:
            raise fetch.Error("Part of the map didn't load. Try again.")
        rows = read(data, x, y)
    except (fetch.Error, ValueError) as e:
        old = fetch._read(kept, float("inf"))
        if old is not None:
            return old
        raise e if isinstance(e, fetch.Error) else fetch.Error("The map service sent an unexpected answer.") from e
    fetch._write(kept, rows)
    return rows


def _tile(at, template, lang):
    """The services of all kinds in a tile, [[id, tag, name, lat, lng]]"""
    def read(data, x, y):
        import mvt
        tags = {t.split("=")[1]: t for k in KINDS for t in k["tags"]}
        rows = []
        for number, p, lat, lng in mvt.points(data, "poi", ZOOM, x, y):
            tag, what = tags.get(p.get("subclass")), " NWR"[number % 10] if number % 10 < 4 else " "      # as web/map.js reads them
            if tag and what != " ":
                rows.append([what + str(number // 10), tag, str(p.get("name:" + lang) or p.get("name") or ""), round(lat, 6), round(lng, 6)])
        return rows
    return kept_tile(lang, ZOOM, at, template, read)


def _rows(box, lang, most):
    at = tiles(box, most)
    template = _template()
    with ThreadPoolExecutor(AT_ONCE) as pool:
        return [r for rows in pool.map(lambda t: _tile(t, template, lang), at) for r in rows]


def metres(a, b):
    """Near enough for a town; a view over the date line too"""
    across = (a[1] - b[1] + 180) % 360 - 180
    return math.hypot((a[0] - b[0]) * 111320, across * 111320 * math.cos(math.radians(a[0])))


def _place(row, start):
    number, tag, name, lat, lng = row
    key, value = tag.split("=")
    words = osmplace.kind(key, value)
    return {"id": number, "name": name or words, "kind": words, "glyph": osmplace.glyph(key, value) if key != "shop" else "shopping-cart",
            "lat": lat, "lng": lng, "address": [], "full": [], "brief": "", "cc": "", "zoom": 16.5, "box": None,
            "metres": round(metres(start, (lat, lng)))}


def area(kind, box, start, lang="", most=MOST):
    """All of a kind in a box, those nearest `start` (lat, lng) first"""
    west, south, east, north = box
    wanted, seen, out = _kind(kind)["tags"], set(), []
    for r in _rows(box, lang, most):
        across = west <= r[4] <= east if west <= east else r[4] >= west or r[4] <= east
        if r[1] in wanted and r[0] not in seen and across and south <= r[3] <= north:
            seen.add(r[0])
            out.append(_place(r, start))
    return sorted(out, key=lambda p: p["metres"])


def _known(ids, lang, kept_only=False):
    """({id: what nominatim.many tells}, trouble): asked of it only for those not on the disk, or with
    kept_only for none"""
    path = fetch.folder() / "services" / "known" / f"{lang or 'local'}.json"
    kept, now, trouble = fetch._read(path, float("inf")) or {}, time.time(), ""
    ask = [i for i in ids if i not in kept or now - kept[i]["at"] > AGE]
    if ask and not kept_only:
        try:
            found = nominatim.many(ask, lang)
            kept.update({i: {"at": now, **found.get(i, {"hours": "", "cc": "", "street": "", "access": ""})} for i in ask})
            fetch._write(path, dict(sorted(kept.items(), key=lambda k: -k[1]["at"])[:KNOWN]))
        except fetch.Error as e:
            trouble = str(e)
    return {i: kept[i] for i in ids if i in kept}, trouble


def more(places, lang="", kept_only=False):
    """What is known of them besides: {id: {street, hours (hours.read's, or None), shut (not for the public)}}, and trouble"""
    known, trouble = _known([p["id"] for p in places][:LISTED], lang, kept_only)
    out, clocks = {}, {}
    for p in places:
        k = known.get(p["id"])
        if not k:
            continue
        # One time for a town: a zone is worked out from a table of the world's
        spot = (k["cc"], round(p["lat"], 1), round(p["lng"], 1))
        if k["hours"] and spot not in clocks:
            there = zone.of(*spot)
            clocks[spot] = there and datetime.now(there)
        out[p["id"]] = {"street": k["street"], "shut": k["access"] in ("private", "no"),
                        "hours": hours.read(k["hours"], *spot, clocks.get(spot)) if k["hours"] else None}
    return {"more": out, "trouble": trouble}


def near(kind, lat, lng, limit=10, open_now=False, lang=""):
    """Those nearest a point, with their hours: {places, within (metres looked), trouble}. open_now leaves out those known to
    be closed, not those whose hours aren't known"""
    for within in RINGS:
        up = within / 111320
        side = min(180, up / max(0.01, math.cos(math.radians(lat))))
        box = [(lng - side + 180) % 360 - 180, max(-90, lat - up), (lng + side + 180) % 360 - 180, min(90, lat + up)]
        found = [p for p in area(kind, box, (lat, lng), lang, NORTH) if p["metres"] <= within]
        out, trouble = _told(found, kind, limit, open_now, lang)
        if len(out) >= limit:       # after those closed have fallen away: at night the open one may be further off
            break
    return {"places": out[:limit], "within": within, "trouble": trouble}


def _told(found, kind, limit, open_now, lang):
    """The nearest of those found with their hours, without the closed ones and private car parks; and trouble"""
    # More than asked for only where some may fall away
    found = found[:LISTED if open_now or kind == "parking" else limit]
    d, out = more(found, lang), []
    for p in found:
        m = d["more"].get(p["id"]) or {"street": "", "hours": None, "shut": False}
        now = (m["hours"] or {}).get("now")
        if not m["shut"] and not (open_now and now and not now["open"]):
            out.append({**p, "brief": m["street"], "hours": m["hours"], "open": now["open"] if now else None})
    return out, d["trouble"]


def main():
    """The window's (app/Services.qml): area KIND, and more with places of it, [{id, lat, lng}] as JSON"""
    import cli
    ap = argparse.ArgumentParser(prog="services.py", allow_abbrev=False)
    sub = ap.add_subparsers(dest="do", required=True)
    s = sub.add_parser("area", allow_abbrev=False)
    s.add_argument("kind", choices=CHOICES)
    s.add_argument("--box", required=True, type=lambda t: [float(v) for v in t.split(",")])
    s.add_argument("--start", required=True, type=cli.point)
    s.add_argument("--lang", default="")
    s = sub.add_parser("more", allow_abbrev=False)
    s.add_argument("--lang", default="")
    s.add_argument("--kept", action="store_true", help="only what is on the disk")
    s.add_argument("places", type=json.loads)
    a = ap.parse_args()
    try:
        found = {"places": area(a.kind, a.box, a.start, a.lang)} if a.do == "area" else more(a.places, a.lang, a.kept)
    except fetch.Error as e:
        print(e, file=sys.stderr)
        return 1
    print(json.dumps(found, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
