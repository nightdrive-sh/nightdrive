"""Charging points for the map, a card, a route's side and the terminal (#5980), from the countries' sources (chargesources.py). A site
is one mark: the stations of one place. With a filter (plug, power) a site's numbers are of the points that fit it."""
import argparse
import json
import math
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

import car
import chargesources as source
import fetch
import hours
import prefs
import tariff
import valhalla

WORDS = source.WORDS
CHOICES = ("ccs", "type2", "chademo")
KIND, GLYPH = "Charging point", "ev-charger"
ASIDE = 2000            # metres from a route, as the crow flies
AGAIN = 50              # a way back by the same road is as near, give or take this (its corners, the other carriageway)
FAST = 50               # kW: along a route, unless a power is asked for; slower ones are for where one stays
NEAR = 60               # metres: a saved place this near a site is that site
FAR = 50000             # metres: nothing further off is near a point
CELL = 0.05             # degrees


def fits(plug, connector, power):
    return (not connector or plug[0] in connector.split("+")) and plug[1] >= power


def words(connector):
    return " or ".join(WORDS[c] for c in connector.split("+"))


def count(points, states):
    """{total, free, taken, broken, unknown, last}: last, when any of them last changed"""
    out = {"total": 0, "free": 0, "taken": 0, "broken": 0, "unknown": 0, "last": 0}
    for point in points:
        state, when = states.get(point, ("?", 0))
        out["total"] += 1
        out[{"f": "free", "t": "taken", "x": "broken"}.get(state, "unknown")] += 1
        out["last"] = max(out["last"], when)
    return out


def _state(n):
    """A site in a word: free, taken (all in use now, which says nothing against it), broken (every point is known to be out of
    order or taken away), or unknown while any that may be free doesn't say"""
    return "free" if n["free"] else "unknown" if n["unknown"] else "taken" if n["taken"] else "broken"


def fit(site, states, connector="", power=0):
    """A site as a row, or None when nothing there fits. kw is its strongest, kw_free the strongest that is free (0: none): a
    yard whose 350 kW posts are all taken isn't one of 350 kW, free"""
    points, kw, kw_free = [], 0, 0
    for s in site["stations"]:
        for point, plugs in s["points"]:
            mine = [c[1] for c in plugs if fits(c, connector, power)]
            if mine:
                points.append(point)
                kw = max(kw, *mine)
                if states.get(point, "?")[0] == "f":
                    kw_free = max(kw_free, *mine)
    if not points:
        return None
    n = count(points, states)
    return {"lat": site["lat"], "lng": site["lng"], "kw": kw, "kw_free": kw_free, "state": _state(n), **n}


def _clock(site):
    """The time there, of which the prices and the opening hours are"""
    return datetime.now(ZoneInfo(source.module(site).AREA["zone"]))


def _cost(site, row, prices, connector):
    """What the points of a row's own power cost: those free now, when any is. None when it isn't known"""
    now, kw = _clock(site), row["kw_free"] or row["kw"]
    return tariff.join([tariff.price([prices[t] for t in c[2] if t in prices], now, c[1]) for s in site["stations"] for _, plugs in s["points"]
                        for c in plugs if fits(c, connector, kw) and c[1] == kw])


def _priced(site, row, prices, connector):
    cost = _cost(site, row, prices, connector)
    notes = (cost["more"] + ["regular price"] * bool(cost["plan"])) if cost else []
    return {**row, "price": tariff.brief(cost), "price_notes": notes}


def named(site):
    """A site as a place, as the search gives one: its card, Favourites and a route's end take it"""
    s = site["stations"][0]
    town = f"{s['postcode']} {s['city']}".strip()
    return {"id": "", "name": s["name"] or s["operator"] or KIND, "kind": KIND, "glyph": GLYPH, "lat": site["lat"], "lng": site["lng"],
            "address": [t for t in (s["street"], town) if t], "full": [t for t in (s["street"], town) if t],
            "brief": ", ".join(t for t in (s["street"], s["city"]) if t), "cc": source.module(site).AREA["cc"], "zoom": 16, "box": None}


def operators(site):
    return list(dict.fromkeys(s["operator"] for s in site["stations"] if s["operator"]))


def mark(r):
    """A row as the map takes it: [lng, lat, kW, state, free, how many], the kW of the free ones when there are any"""
    return [r["lng"], r["lat"], r["kw_free"] or r["kw"], r["state"], r["free"], r["total"]]


def layer(connector="", power=0, box=None):
    """Every site that fits, as marks, of the sources whose area comes into the box: a whole country's, as what is asked for a part would tell
    where the user looks. sources: chargesources.known's, by which the window knows whose they are and when to ask for more"""
    d = source.known(box, prices=False)
    rows = [r for r in (fit(s, d["states"], connector, power) for s in d["sites"]) if r]
    return {"sites": [mark(r) for r in rows], "read": d["read"], "trouble": d["trouble"], "country": source.covered(d["sources"]), "sources": d["sources"]}


def _groups(stations, states, prices, now):
    """An operator's plugs there by kind and power: how many, how many free, what they cost"""
    out = {}
    for s in stations:
        for point, plugs in s["points"]:
            for plug, kw, ids in plugs:
                g = out.setdefault((plug, kw), {"points": [], "costs": []})
                if point not in g["points"]:
                    g["points"].append(point)
                g["costs"].append(tariff.price([prices[t] for t in ids if t in prices], now, kw))
    order = list(WORDS)
    rows = []
    for (plug, kw), g in sorted(out.items(), key=lambda i: (order.index(i[0][0]), -i[0][1])):
        rows.append({"plug": plug, "words": WORDS[plug], "kw": kw, "cost": tariff.join(g["costs"]), **count(g["points"], states)})
    return rows


def card(lat, lng):
    """All of the site at a point, or None when there is none: its place, its mark (whatever the filter leaves out), and by
    operator its plugs and prices"""
    at, d = {"lat": lat, "lng": lng}, source.known(source.around([[lng, lat]], NEAR))
    site = min(d["sites"], key=lambda s: source.metres(at, s), default=None)
    if not site or source.metres(at, site) > NEAR:
        if d["failed"]:
            raise fetch.Error(d["failed"])          # it may be of the one that can't be read
        return None
    clock, whose, area = _clock(site), source.of(d["sources"], site), source.module(site).AREA
    out = []
    for who in operators(site) or [""]:
        mine = [s for s in site["stations"] if s["operator"] == who]
        times = {s["hours"] for s in mine}
        raw = times.pop() if len(times) == 1 else ""        # one post's hours aren't the others'
        points = list(dict.fromkeys(p for s in mine for p, _ in s["points"]))
        out.append({"name": who, "website": next((s["website"] for s in mine if s["website"]), ""), "phone": next((s["phone"] for s in mine if s["phone"]), ""),
                    "hours": hours.read(raw, area["cc"], site["lat"], site["lng"], clock) if raw else None, "hours_differ": bool(times),
                    "plugs": _groups(mine, d["states"], d["tariffs"], clock), **count(points, d["states"])})
    return {"place": named(site), "mark": mark(fit(site, d["states"])), "operators": out, "states_read": whose["read"], "prices_read": whose["priced"], "trouble": whose["trouble"],
            "credit": whose["credit"]}


def near(lat, lng, connector="", power=0, limit=10):
    """The sites nearest a point as the crow flies, with their distance"""
    at, d, out = {"lat": lat, "lng": lng}, source.known(source.around([[lng, lat]], FAR)), []
    for site in sorted((s for s in d["sites"] if source.metres(at, s) <= FAR), key=lambda s: source.metres(at, s)):
        row = told(site, d["states"], d["tariffs"], connector, power)
        if row:
            out.append({**row, "metres": round(source.metres(at, site))})
            if len(out) == limit:
                break
    return {"sites": out, "read": d["read"], "trouble": d["trouble"], "country": source.covered(d["sources"])}


def _thin(line, step=100):
    """[(lng, lat, metres from the start)] of a route's line, its points at least so far apart: it has one at every bend"""
    out, gone, last = [], 0.0, None
    for i, (lng, lat) in enumerate(line):
        p = {"lng": lng, "lat": lat}
        if last:
            gone += source.metres(last, p)
        last = p
        if not out or gone - out[-1][2] >= step or i == len(line) - 1:
            out.append((lng, lat, gone))
    return out


def _beside(site, a, b):
    """How far a site is from a piece of the way, and how far along the way that is"""
    wide = 111320 * math.cos(math.radians(site["lat"]))
    ax, ay, bx, by = ((v - o) * m for p in (a, b) for v, o, m in ((p[0], site["lng"], wide), (p[1], site["lat"], 110574)))
    dx, dy = bx - ax, by - ay
    long = dx * dx + dy * dy
    t = max(0, min(1, -(ax * dx + ay * dy) / long)) if long else 0
    return math.hypot(ax + t * dx, ay + t * dy), a[2] + t * (b[2] - a[2])


def passed(sites, line, aside=ASIDE):
    """[(site, metres from the line's start, metres aside)] of those within `aside` metres of a line [[lng, lat] …]"""
    line, cells, out = _thin(line), {}, []
    for i in range(len(line) - 1):
        # The cells the piece goes through, with one more round them: long pieces are rare but there (a ferry)
        (x1, y1), (x2, y2) = ((math.floor(p[0] / CELL / 2), math.floor(p[1] / CELL)) for p in line[i:i + 2])
        for x in range(min(x1, x2) - 1, max(x1, x2) + 2):
            for y in range(min(y1, y2) - 1, max(y1, y2) + 2):
                cells.setdefault((x, y), []).append(i)
    for site in sites:
        pieces = cells.get((math.floor(site["lng"] / CELL / 2), math.floor(site["lat"] / CELL)))
        if not pieces:
            continue
        # Where the car first comes by, there and back: the nearest spot of the first pass that is about as near as any
        spots = [_beside(site, line[i], line[i + 1]) for i in pieces]
        least = min(spots)[0]
        first = min(gone for off, gone in spots if off <= least + AGAIN)
        off, gone = min(s for s in spots if first <= s[1] <= first + ASIDE / 2)
        if off <= aside:
            out.append((site, gone, off))
    return out


def gaps(way, sources):
    """[(from, to)], metres along a way, of the parts of it where no source tells of the chargers"""
    line, outlines = _thin(way["line"], 1000), [s["area"]["outline"] for s in sources]
    scale, out, lost = way["metres"] / line[-1][2] if line[-1][2] else 1, [], False
    for lng, lat, gone in line:
        was, lost = lost, not any(source.inside(lng, lat, o) for o in outlines)
        if lost and was:
            out[-1][1] = round(gone * scale)
        elif lost:
            out.append([round(gone * scale)] * 2)
    return [tuple(g) for g in out]


def outside(way, sources):
    """The same in words, "" when they are known all the way"""
    from cli import far
    covers, parts, imperial = source.covered(sources), [], prefs.imperial()
    for start, end in gaps(way, sources) if covers else ():
        first, last = start == 0, end >= way["metres"] - 1
        a, b = far(start, imperial), far(end, imperial)
        parts.append("" if first and last else f" for the first {b}" if first else f" from {a} on" if last else f" at {a}" if a == b else f" between {a} and {b}")
    if not covers:
        return "There is no data on charging points."
    return f"The route is outside {covers}{' and'.join(parts)}, and charging points are known only there." if parts else ""


def told(site, states, prices, connector="", power=0):
    """A site as a list has it: a place with its state and price, or None when nothing there fits"""
    row = fit(site, states, connector, power)
    return row and {**named(site), "credit": source.module(site).CREDIT, "operators": operators(site), **_priced(site, row, prices, connector)}


def along(way, connector="", power=0, aside=ASIDE):
    """The sites within `aside` metres of a way of valhalla.py's, in driving order: metres from the start, aside from the way"""
    d, out = source.known(source.around(way["line"], aside)), []
    long = _thin(way["line"])[-1][2]
    scale = way["metres"] / long if long else 1       # the way's own length, which its corners' sum is a little under
    for site, gone, off in passed(d["sites"], way["line"], aside):
        row = told(site, d["states"], d["tariffs"], connector, power)
        if row:
            out.append({**row, "metres": round(gone * scale), "aside": round(off)})
    out.sort(key=lambda r: r["metres"])
    return {"sites": out, "read": d["read"], "trouble": d["trouble"], "country": source.covered(d["sources"]), "outside": outside(way, d["sources"]), "failed": d["failed"]}


def between(places, connector="", power=None, number=0, mine=None):
    """Those along one of the car's ways through places of the search's, fast ones unless a power is given; with the user's own
    car (mine: prefs.car's) those it can use"""
    connector, power = car.fitting(mine, connector, power, FAST)
    ways = valhalla.route([(p["lat"], p["lng"]) for p in places], "car")
    if number >= len(ways):
        raise fetch.Error("That route is no longer available.")
    least = FAST if power is None else power
    return {"power": least, "connector": connector, "way": {"metres": ways[number]["metres"], "seconds": ways[number]["seconds"]}, **along(ways[number], connector, least)}


def _box(ap, text):
    try:
        box = [float(v) for v in text.split(",")] if text else None
        if box and (len(box) != 4 or not all(math.isfinite(v) for v in box)):
            raise ValueError
    except ValueError:
        ap.error("the box is WEST,SOUTH,EAST,NORTH")
    return box


def main():
    """The window's (app/Chargers.qml): layer, card LAT,LNG; `maps chargers` is cli.py's"""
    import cli
    ap = argparse.ArgumentParser(prog="chargers.py", allow_abbrev=False)
    sub = ap.add_subparsers(dest="do", required=True)
    s = sub.add_parser("layer", allow_abbrev=False)
    s.add_argument("--connector", choices=("", *CHOICES), default="")
    s.add_argument("--power", type=int, default=0)
    s.add_argument("--box", default="")         # W,S,E,N: what the map shows
    sub.add_parser("card", allow_abbrev=False).add_argument("point", type=cli.point)
    a = ap.parse_args([" " + v if v[:1] == "-" and v[1:2].isdigit() else v for v in sys.argv[1:]])
    try:
        found = layer(a.connector, a.power, _box(ap, a.box)) if a.do == "layer" else card(*a.point)
    except fetch.Error as e:
        print(e, file=sys.stderr)
        return 1
    print(json.dumps(found, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
