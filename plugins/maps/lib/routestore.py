"""Where Maps' saved routes are kept (savedroutes.py, #6083): a file a route beside the favourites (favstore.py, whose lock and
way of writing they share), route-KEY.json, which the Hub carries as it does those (config/hub/lib/maps_rule.py).

{ key, name, places: [{ id, name, glyph, kind, lat, lng, charge, near, planned }], mode, pick: the way picked (RoutePick.qml's
kept) or null, start: the car's charge in per cent and winter: whether its extra was on, null without a car, way: { seconds,
metres } as it was found then, enough: whether the car's charge lasted it then, null when that isn't known, created, updated }

A key is made up, not taken from the places: the same ones may be saved under two names. The places are as an open route has
them, so an address of the user's own is in them: mode 600, as the favourites.
"""
import json
import re
import secrets

import favstore as store

NAME = re.compile(r"route-([0-9a-f]{16})\.json")
MODES = ("car", "bike", "foot")
PLACES = 10             # the ends and valhalla.py's STOPS
MOST = 100000           # bytes of a file: far over what ten places take
OWN = ("key", "name", "created", "updated")         # what isn't the route itself


def new_key():
    return secrets.token_hex(8)


def file(key):
    if not isinstance(key, str) or not store.KEY.fullmatch(key):
        raise ValueError(f"{key!r} isn't a saved route's key. See the keys with: maps routes --json")
    return store.root() / f"route-{key}.json"


def _point(p):
    return isinstance(p, dict) and store.number(p.get("lat"), 90) and store.number(p.get("lng"), 180)


def _place(p):
    if not _point(p) or not isinstance(p.get("name"), str) or not 0 < len(p["name"]) <= 1000:
        return False
    if not all(isinstance(p.get(k, ""), str) for k in ("id", "kind", "glyph")) or not store.GLYPH.fullmatch(p.get("glyph", "")):
        return False
    c, near = p.get("charge"), p.get("near")
    if c is not None and not (isinstance(c, dict) and _within(c.get("to"), 0, 100) and _within(c.get("kw"), 0.1, 5000)):
        return False
    return near is None or _point(near) and isinstance(near.get("name"), str)


def _within(v, least, most):
    return store.number(v, most) and v >= least


def _pick(p):
    """RoutePick's kept: { from, to, mode, hold: [[lat, lng, heading or null] …] } (holdway.py)"""
    if p is None:
        return True
    hold = p.get("hold") if isinstance(p, dict) else None
    return (isinstance(hold, list) and 1 < len(hold) <= 200 and _point(p.get("from")) and _point(p.get("to")) and p.get("mode") in MODES
            and all(isinstance(h, list) and len(h) == 3 and store.number(h[0], 90) and store.number(h[1], 180) and (h[2] is None or store.number(h[2], 360)) for h in hold))


def valid(d):
    """Whether d is a route the window can open"""
    if not isinstance(d, dict) or not isinstance(d.get("name"), str) or not 0 < len(d["name"].strip()) <= store.MAX_NAME:
        return False
    if not isinstance(d.get("key"), str) or not store.KEY.fullmatch(d["key"]) or d.get("mode") not in MODES:
        return False
    places, way = d.get("places"), d.get("way")
    if not isinstance(places, list) or not 2 <= len(places) <= PLACES or not all(_place(p) for p in places) or not _pick(d.get("pick")):
        return False
    if d.get("start") is not None and not _within(d["start"], 1, 100) or any(d.get(k) not in (None, True, False) for k in ("winter", "enough")):
        return False
    if way is not None and not (isinstance(way, dict) and all(_within(way.get(k), 0, 1e9) for k in ("seconds", "metres"))):
        return False
    return store.moment(d.get("created")) is not None and store.moment(d.get("updated")) is not None


def parse(data, key):
    """The route in a file's bytes, or None where they aren't the one of that key"""
    if len(data) > MOST:
        return None
    try:
        d = json.loads(data.decode("utf-8"))
        store.dump(d).encode("utf-8")       # as favstore.parse
        return d if valid(d) and d["key"] == key else None
    except (ValueError, RecursionError):
        return None


def read(key):
    try:
        return parse(file(key).read_bytes(), key)
    except OSError:
        return None


def write(d):
    store.put(file(d["key"]), store.dump(d))


def every():
    """All of them, by name"""
    if not store.root().is_dir():
        return []
    names = (NAME.fullmatch(p.name) for p in store.root().glob("route-*.json"))
    found = (read(m[1]) for m in names if m)
    return sorted((d for d in found if d), key=lambda d: (d["name"].casefold(), d["key"]))


def merge(base, mine, theirs):
    """One route of two computers' edits, the same whichever of them asks. The name is one thing and the route itself another, taken
    whole: one's stops with the other's way would be a route nobody made. What only one changed since base is that one's, else
    the later's."""
    older, newer = sorted((mine, theirs), key=lambda d: (store.moment(d["updated"]), store.dump(d)))

    def itself(d):
        return {k: v for k, v in d.items() if k not in OWN}
    name = older if base and newer["name"] == base["name"] else newer
    body = older if base and itself(newer) == itself(base) else newer
    return {**itself(body), "key": newer["key"], "name": name["name"], "created": min(older["created"], newer["created"]), "updated": newer["updated"]}
