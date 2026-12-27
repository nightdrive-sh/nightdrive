"""A route in the Maps view (#6114, protocol.md › Maps): what the page asks as arguments of Maps' own commands, and their answers as
the page gets them. mapsview.py runs them; nothing of a route is worked out here.

    POST /api/maps/route {places, mode, hold, now}      the ways through two to ten points in their order, by `maps route`
                                     (plugins/maps/lib/cli.py): their lines, times and parts, what each is kept to by, the user's electric car,
                                     and by car the accidents and road works on each. now: one of the places is where the phone is, and
                                     the route service's answer isn't kept on the disk
    POST /api/maps/saveroute {name, places …}      saved, or with a key changed (savedroutes.py). The page makes a new one's key,
                                     so one sent again after a lost answer is the same route
    POST /api/maps/removeroute {key}

A route's places go in the body, never in an address, which logs and proxies keep.
"""
import json
import math

MODES = ("car", "bike", "foot")
PLACES = 10                     # valhalla.py's LOCATIONS
SAMPLES = 200                   # of a hold, as routestore.py allows
SAVED = ("key", "name", "places", "mode", "pick", "start", "winter", "way", "enough")


def _number(v, most):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and abs(v) <= most


def _hold(hold):
    return isinstance(hold, list) and 1 < len(hold) <= SAMPLES and all(
        isinstance(h, list) and len(h) == 3 and _number(h[0], 90) and _number(h[1], 180) and (h[2] is None or _number(h[2], 360)) for h in hold)


def asked(body):
    """The route's arguments for cli.py, or None when it isn't one"""
    places, mode, hold = body.get("places"), body.get("mode"), body.get("hold")
    if mode not in MODES or not isinstance(places, list) or not 2 <= len(places) <= PLACES or hold is not None and not _hold(hold):
        return None
    if not all(isinstance(p, dict) and _number(p.get("lat"), 90) and _number(p.get("lng"), 180) for p in places):
        return None
    first, *via, last = (f"{p['lat']:.5f},{p['lng']:.5f}" for p in places)
    return ["route", "--json", "--no-plan", f"--mode={mode}", *(["--traffic"] if mode == "car" else []), *(["--unkept"] if body.get("now") else []),
            *([f"--hold={json.dumps(hold)}"] if hold else []), *(f"--via={v}" for v in via), "--", first, last]


def kept(what, body):
    """(arguments, input) for savedroutes.py, or None"""
    if what == "saveroute":
        return ["save"], {k: body[k] for k in SAVED if k in body}
    key = body.get("key")
    return (["remove", key], None) if isinstance(key, str) and len(key) == 16 and key.isalnum() else None


def told(got):
    """cli.py's answer without what the page has no use for: the steps' words, and the countries' borders"""
    out = {"mode": got["mode"], "held": got.get("held"), "car": got.get("car"), "traffic": None, "routes": [
        {**{k: r[k] for k in ("seconds", "metres", "via", "toll", "ferry", "box", "parts")}, "hold": r.get("hold"), "free": bool(r.get("free")),
         "line": [[round(lng, 5), round(lat, 5)] for lng, lat in r["line"]], "steps": [{"drive": s["drive"], "metres": s["metres"]} for s in r["steps"]]}
        for r in got["routes"]]}
    ways = got.get("traffic")
    if ways:
        out["traffic"] = {"kinds": ways[0]["kinds"], "covers": ways[0]["covers"], "sources": [{"id": s["id"], "credit": s["credit"]} for s in ways[0]["sources"]],
                          "ways": [{k: w[k] for k in ("items", "trouble", "here", "all")} for w in ways]}
    return out
