"""The way from one place to another: Valhalla on FOSSGIS's public server (valhalla1.openstreetmap.de), by car, by bike or on
foot, also by stops on the way. Its rules, as routing.openstreetmap.de/about.html quotes them: a request a second at most (fetch.get's gap), a User-Agent
that names the app, no heavy use, the credit and a link to fix the map (app/MapFoot.qml's ©). So one route is asked at a
time, only once all its places are known, and kept for a day: it knows nothing of the traffic."""
import json
import os
import re

import car
import fetch
import holdway

BASE = os.environ.get("MAPS_VALHALLA") or "https://valhalla1.openstreetmap.de"
GAP = 0 if os.environ.get("MAPS_VALHALLA") else 1.1
CLIENT = "nightdrive.sh"  # its README (Demo Server) asks a published app to name itself in X-Client-Id. Companion's page says the same (web/mapsvalhalla.js)
AGE = 24 * 3600
TIMEOUT = 25            # seconds: across a continent takes it a while
OTHERS = 2              # other ways asked for beside the best one
LOCATIONS = 10          # FOSSGIS's server takes ten in all (its error 150)
STOPS = LOCATIONS - 2   # between the two ends
TURN = 45               # degrees a road may differ from a pin's heading (holdway.py)
FERRY = 28              # its manoeuvre of being on one
MODES = {"car": "auto", "bike": "bicycle", "foot": "pedestrian"}
WORDS = {"car": "by car", "bike": "by bike", "foot": "on foot"}

# Its manoeuvres' numbers (valhalla.github.io, Turn-by-turn API) as icons
GLYPHS = {n: glyph for glyph, numbers in {
    "navigation": (1, 2, 3), "flag": (4, 5, 6), "arrow-up": (7, 8, 17, 22), "arrow-up-right": (9, 18, 20, 23, 37),
    "corner-up-right": (10, 11), "undo-2": (12, 13), "corner-up-left": (14, 15), "arrow-up-left": (16, 19, 21, 24, 38),
    "merge": (25,), "rotate-ccw": (26, 27), "ship": (28, 29), "arrow-up-down": (39, 40, 41)}.items() for n in numbers}


def decode(text):
    """An encoded polyline of six decimals, as [[lng, lat] …]"""
    out, at, i = [], [0, 0], 0
    while i < len(text):
        for axis in (0, 1):
            shift = value = 0
            while True:
                bits = ord(text[i]) - 63
                i += 1
                value |= (bits & 31) << shift
                shift += 5
                if bits < 32:
                    break
            at[axis] += ~(value >> 1) if value & 1 else value >> 1
        out.append([round(at[1] / 1e6, 6), round(at[0] / 1e6, 6)])
    return out


def _said(m, on):
    """A manoeuvre in words. Valhalla calls each stop's arrival one at the destination"""
    return re.sub(r"\bdestination\b", "stop", m["instruction"]) if on and GLYPHS.get(m["type"]) == "flag" else m["instruction"]


def _route(trip):
    """steps: drive is their metres as an electric car's battery feels them (car.py). parts: from each place to the next, { metres, seconds, step and point (where it begins in steps and line) }"""
    line, steps, parts, streets = [], [], [], {}
    for n, leg in enumerate(trip["legs"]):
        start, on = len(line), n < len(trip["legs"]) - 1
        line += decode(leg["shape"])
        parts.append({"metres": round(leg["summary"]["length"] * 1000), "seconds": round(leg["summary"]["time"]), "step": len(steps), "point": start})
        for m in leg["maneuvers"]:
            metres = round(m["length"] * 1000)
            first, last = start + m["begin_shape_index"], start + m["end_shape_index"]
            lng, lat = line[first]
            steps.append({"drive": car.drive(metres, m["time"], m["type"] == FERRY), "text": _said(m, on), "glyph": GLYPHS.get(m["type"], "arrow-up"), "metres": metres, "seconds": round(m["time"]),
                          "lat": lat, "lng": lng, "first": first, "last": last})
            for name in (m.get("street_names") or [])[:1]:
                streets[name] = streets.get(name, 0) + metres
    s = trip["summary"]
    return {"metres": round(s["length"] * 1000), "seconds": round(s["time"]), "toll": bool(s.get("has_toll")), "ferry": bool(s.get("has_ferry")),
            "via": sorted(streets, key=streets.get, reverse=True), "line": line, "steps": steps, "parts": parts,
            "box": [min(p[0] for p in line), min(p[1] for p in line), max(p[0] for p in line), max(p[1] for p in line)]}


def _refused(mode):
    def words(answer):
        code, said = answer.get("error_code"), str(answer.get("error") or "")
        if code == 154:
            most = re.search(r"(\d+) meters", said)
            return f"Too far {WORDS[mode]}" + (f": the limit is {int(most[1]) // 1000} km in a straight line." if most else ".")
        if code == 150:
            return f"Too many stops: at most {STOPS}."
        if code == 171:
            return "There is no road or path near one of the places."
        if code in (170, 441, 442):
            return f"No route found {WORDS[mode]}."
        return None
    return words


def _ask(locations, mode, others=0):
    """What Valhalla says of a route through locations of its own shape. Every request to it is made here"""
    asked = {"locations": locations, "costing": MODES[mode], **({"alternates": others} if others else {}), "language": "en-US", "units": "kilometers"}
    return fetch.get(BASE, "route", {"json": json.dumps(asked, separators=(",", ":"))}, AGE, GAP, service="route service", timeout=TIMEOUT,
                     refused=_refused(mode), headers={"X-Client-Id": CLIENT})


def _point(lat, lng, heading=None):
    """One of its locations: a place, or with a heading a pin, which is only gone through and begins no leg"""
    return {"lat": round(lat, 5), "lon": round(lng, 5), **({"type": "through", "heading": heading, "heading_tolerance": TURN} if heading is not None else {})}


def _joined(trips):
    """Several trips, each from where the one before it ended, as one"""
    s = [t["summary"] for t in trips]
    return {"legs": [leg for t in trips for leg in t["legs"]],
            "summary": {"length": sum(p["length"] for p in s), "time": sum(p["time"] for p in s), **{k: any(p.get(k) for p in s) for k in ("has_toll", "has_ferry")}}}


def _held(places, mode, pins):
    """The trip through places by the pins of each part. In as many requests as it takes: they are among the locations too"""
    parts, trips = [[_point(*places[0])]], []
    for p, between in zip(places[1:], pins):
        leg = [*(_point(*pin) for pin in between), _point(*p)]
        if len(parts[-1]) > 1 and len(parts[-1]) + len(leg) > LOCATIONS:
            parts.append([parts[-1][-1]])
        parts[-1] += leg
    for part in parts:
        trips.append(_ask(part, mode)["trip"])
    return _joined(trips) if len(trips) > 1 else trips[0]


def route(places, mode="car", hold=None):
    """The ways through two or more points, (lat, lng) each, the best first, each with its hold (holdway.py); with stops between the
    ends there is only one, as Valhalla has other ways between two points alone. hold: the way picked, which that one keeps to;
    free: it couldn't"""
    if len(places) > STOPS + 2:
        raise fetch.Error(f"Too many stops: at most {STOPS}.")
    if any(round(a, 5) == round(c, 5) and round(b, 5) == round(d, 5) for (a, b), (c, d) in zip(places, places[1:])):
        raise fetch.Error("The same place is twice in a row.")
    pins, d = holdway.between(hold, places) if hold and len(places) > 2 else [], None
    lost = False
    try:
        if any(pins):
            try:
                d = {"trip": _held(places, mode, pins)}
            except fetch.Refused:       # a road closed since, maybe: the best way there is, then
                lost = True
        d = d or _ask([_point(*p) for p in places], mode, OTHERS if len(places) == 2 else 0)
        routes = [_route(t["trip"]) for t in [d, *(d.get("alternates") or [])]]
    except (AttributeError, IndexError, KeyError, TypeError, ValueError) as e:
        raise fetch.Error("The route service sent an unexpected answer.") from e
    # Each by the street it goes the longest on that no way before it was named by
    if lost:
        routes[0]["free"] = True
    named = set()
    for r in routes:
        r["via"] = next((s for s in r["via"] if s not in named), "")
        named.add(r["via"])
    return holdway.mark(routes) if len(places) == 2 else routes


def one(places, mode="car", number=0, hold=None):
    """The one of them that is picked: the held one, else by its number"""
    ways = route(places, mode, hold)
    at = holdway.which(ways, hold) if hold and len(places) == 2 else None
    if at is None and number >= len(ways):
        raise fetch.Error("That route is no longer available.")
    return ways[number if at is None else at]
