"""One good place to stop at on a route, and a few others (#6062): a restaurant, a cafe or a fast charger (suggest.json, a kind a
row; `kind` is one of kinds.json's). Good is little time more, open when one gets there, and a sensible part of the way: not beside
its start or its end. Only a proposal, as chargeplan.py's.

The places are read from the map's tiles only round a few towns and junctions near the time wanted (waytiles.py), the hours of the
best of them asked of Nominatim in one request, and only the one proposed is routed, for what it really adds: a motorway's other
side shows only there. With a stop to charge at, a place a short walk from the charger comes first: it is no stop more."""
import json
import math
import sys
import time
from datetime import datetime
from pathlib import Path

import car as cars
import chargeplan
import chargers
import fetch
import holdway
import hours
import services
import valhalla
import waytiles
import zone

KINDS = json.loads(Path(__file__).with_name("suggest.json").read_text())
CHOICES = [k["id"] for k in KINDS]
# By how one goes: metres aside at most, metres a second there, and seconds off the road and back on it
ASIDE = {"car": (2500, 30 / 3.6, 120), "bike": (1000, 15 / 3.6, 0), "foot": (400, 4.8 / 3.6, 0)}
EDGE = 0.12             # of the way, at its start and end, where no stop is wanted,
EDGES = 1800            # but no more seconds than this
WIDE = 1800             # seconds each way of the time wanted that are looked through first
WALK = 500              # metres from a charger as the crow flies; the walk is ROUND longer
ROUND = 1.25
ENOUGH, GOOD = 4, 420   # so many that take at most so many seconds more, and no more spots are looked round
TILES, ASKED = 60, 3    # detailed tiles after which no more spots are looked round, near and further off, and requests for hours, at most
OTHERS = 5
CALLS = 4               # ways asked of the route service for one proposal, at most
BESIDE = 800            # metres: two places as near each other take as long to go to
SAME = 30               # metres
CLEAR = 120             # seconds: another that may be this much better isn't worth asking about
FULL = 80               # per cent: what a charger is stopped at for, when the plan doesn't need it


def kind_of(name):
    return next(k for k in KINDS if k["id"] == name)


class Trip:
    """A way with what is known of the time on it. charges: the stops to charge at, { lat, lng, name, at: seconds of driving there,
    seconds: there, place: which of the route's places, None while only proposed }. hold: the way picked, to keep to (holdway.py)"""
    def __init__(self, way, places, mode, charges, now=None, hold=None):
        self.way, self.places, self.mode, self.charges, self.now = way, places, mode, charges, now or time.time()
        self.hold = hold
        self.by = waytiles.Way(way)
        self.seconds = self.by.seconds
        edge = min(EDGES, self.seconds * EDGE)
        self.start, self.end = edge, self.seconds - edge
        self.zones = {}

    def there(self, at):
        """Seconds from the start with the charging before it"""
        return at + sum(c["seconds"] for c in self.charges if c["at"] < at)

    def clock(self, p, cc, at):
        """The time there when one comes, or None"""
        spot = (cc, round(p["lat"], 1), round(p["lng"], 1))
        if spot not in self.zones:
            self.zones[spot] = zone.of(*spot)
        there = self.zones[spot]
        return there and datetime.fromtimestamp(self.now + self.there(at), there)


def _opening(raw, when, stay):
    """{open: True, False or None (not known), until, holiday}: False too when it closes before one has been there `stay` minutes"""
    rules = hours.parse(raw) if raw and when else None
    if not rules:
        return {"open": None, "until": "", "always": False, "holiday": False}
    s = hours.state(rules, when)
    soon = s["open"] and s["time"] and s["changes"] < stay * 60
    return {"open": s["open"] and not soon, "until": s["time"] if s["open"] and not s["days"] or s["open"] and s["days"] == 1 and s["changes"] < 43200 else "",
            "always": s["always"], "holiday": hours.holiday(when.date()) and not s["always"]}


def _cost(row, target):
    """In seconds, as if of driving"""
    far = abs(row["at"] - target)
    if row["charge"]:
        return far * 0.05 - 600 + row["charge"]["metres"] / 2 + (row["open"] is None) * 180
    slow = max(0, 150 - row["kw"]) * 2 + {"free": 0, "unknown": 120, "taken": 240}[row["state"]] if "kw" in row else (row["open"] is None) * 180
    return row["more"] + far * 0.15 + slow


class Finder:
    def __init__(self, trip, kind, lang="", mine=None, connector=""):
        self.trip, self.kind, self.lang, self.mine, self.connector = trip, kind, lang, mine, connector
        self.aside, self.speed, self.off = ASIDE[trip.mode]
        self.closed, self.trouble, self.outside, self.failed, self.asked = 0, "", "", "", 0

    def _row(self, p, seconds, metres, off, leg, charge=None):
        return {**p, "metres": round(metres), "at": round(seconds), "arrive": round(self.trip.there(seconds)), "leg": leg, "charge": charge,
                "more": 0 if charge else round(self.off + 2 * off * chargeplan.ROUND / self.speed), "rough": not charge,
                "open": None, "until": "", "always": False, "holiday": False}

    def _taken(self, p, places, near):
        return any(services.metres((p["lat"], p["lng"]), (o["lat"], o["lng"])) <= near for o in places)

    def _places(self, rows):
        """The tiles' rows of this kind as places, those with a name of their own unless the kind does without. Not one of the
        route's own; a charger isn't one: the restaurant may be on the same spot"""
        own = [p for n, p in enumerate(self.trip.places) if all(c.get("place") != n for c in self.trip.charges)]
        tags = services._kind(self.kind["kind"])["tags"]
        seen, out = set(), []
        for r in rows:
            if r[1] in tags and r[0] not in seen and (r[2] or self.kind.get("unnamed")):
                seen.add(r[0])
                p = services._place(r, (r[3], r[4]))
                if not self._taken(p, own, SAME):
                    out.append(p)
        return out

    def opened(self, rows):
        """Those rows that aren't known to be closed when one gets there, with their hours and street"""
        ids = list(dict.fromkeys(r["id"] for r in rows))[:services.LISTED]
        known, trouble = services._known(ids, self.lang)
        self.asked += 1
        self.trouble = self.trouble or trouble
        out = []
        for r in rows:
            k = known.get(r["id"], {"hours": "", "cc": "", "street": "", "access": ""})
            if r["id"] not in ids or k["access"] in ("private", "no"):
                continue
            r = {**r, "brief": k["street"], "cc": k["cc"], **_opening(k["hours"], self.trip.clock(r, k["cc"], r["at"]), self.kind.get("stay", 0))}
            if r["open"] is False:
                self.closed += 1
            else:
                out.append(r)
        return out

    def beside(self, around, start, end):
        """Those a walk from the chargers the car stops at"""
        stops = [c for c in self.trip.charges if start <= c["at"] <= end]
        if not stops:
            return []
        up = WALK / 111320
        corners = [(c["lat"] + i * up, c["lng"] + j * up / max(0.01, math.cos(math.radians(c["lat"])))) for c in stops for i in (-1, 0, 1) for j in (-1, 0, 1)]
        found, out = self._places(around.services(waytiles._round(corners, services.ZOOM, 0))), []
        for c in stops:
            leg = next((n for n, (a, b) in enumerate(zip(self.trip.by.gone.starts, self.trip.by.gone.starts[1:])) if c["at"] <= self.trip.by.gone.seconds[b]), 0)
            near = sorted(((services.metres((c["lat"], c["lng"]), (p["lat"], p["lng"])), p) for p in found), key=lambda f: f[0])
            for far, p in [f for f in near if f[0] <= WALK][:services.LISTED // len(stops)]:
                out.append(self._row(p, c["at"], c["metres"], 0, leg, {"name": c["name"], "lat": c["lat"], "lng": c["lng"], "seconds": round(c["seconds"]),
                                                                       "place": c.get("place"), "metres": round(far * ROUND / 10) * 10}))
        return self.opened(out) if out else []

    def along(self, around, start, end, target):
        """Those along the way, the most promising spots first"""
        by, out, done = self.trip.by, [], set()
        good = lambda: sum(r["more"] <= GOOD for r in out)      # noqa: E731
        # First near the time wanted, and then further off
        for wide in (WIDE, 3 * WIDE):
            a, b, most = max(start, target - wide), min(end, target + wide), around.looked + TILES
            for tiles in waytiles.groups(around, by, a, b, target, self.aside, wide > WIDE):
                rows = [self._row(*f) for f in by.passed(self._places(around.services(tiles)), self.aside)]
                rows = sorted((r for r in rows if a <= r["at"] <= b and (r["id"], r["at"]) not in done), key=lambda r: _cost(r, target))
                # The next ones only where the best are all closed, and once: the other spots are to have their turn too
                for batch in (rows[:services.LISTED // 2], rows[services.LISTED // 2:services.LISTED]):
                    if not batch or self.asked >= ASKED + (not out):
                        break
                    done |= {(r["id"], r["at"]) for r in batch}
                    found = self.opened(batch)
                    out += found
                    if found:
                        break
                if good() >= ENOUGH or self.asked >= ASKED + (not out):
                    return out
                if around.looked >= most:
                    break
            if good() or (a, b) == (start, end):
                break
        return out

    def strong(self, start, end):
        """The fast chargers along the way, for a car whose charge lasts or that isn't known"""
        connector, power = cars.fitting(self.mine, self.connector, None, chargers.FAST)
        found = chargers.along(self.trip.way, connector, chargers.FAST if power is None else power, self.aside)
        self.trouble, self.outside, self.failed = found["trouble"], found["outside"], found["failed"]
        rows, sites = [], [s for s in found["sites"] if s["state"] != "broken" and not self._taken(s, self.trip.places, chargers.NEAR)]
        for s, seconds, metres, off, leg in self.trip.by.passed(sites, self.aside):
            if start <= seconds <= end:
                row = {**s, **self._row({}, seconds, metres, off, leg)}
                rows.append(_thought(self.trip, row, self.mine) if self.mine else row)
        return [r for r in rows if r]

    def none(self, bounded):
        many = self.kind["many"] + (f" with {chargers.words(self.connector)}" if self.kind["id"] == "charge" and self.connector and not self.mine else "")
        if self.closed:
            return f"The {many} found near the route are closed when you would get there."
        where = {-1: " earlier on the route", 1: " later on the route"}.get(bounded, " near the route")
        return f"No {many} found{where}." + (" " + self.outside if self.outside else "")


def _through(trip, row):
    """What a stop there really adds, by the route service"""
    points = [(p["lat"], p["lng"]) for p in trip.places]
    points.insert(row["leg"] + 1, (row["lat"], row["lng"]))
    real = valhalla.route(points, trip.mode, trip.hold)[0]
    return real, max(0, real["seconds"] - round(trip.seconds))


def _stops(trip, new=None):
    """The route's own stops to charge at, as cars.arrive takes them; new: where among the places another is put"""
    stops = [None] * (len(trip.places) + (new is not None))
    for c in trip.charges:
        if c.get("place") is not None and c.get("to"):
            stops[c["place"] + (new is not None and c["place"] >= new)] = {"to": c["to"], "kw": c["kw"]}
    return stops


def _thought(trip, row, mine):
    """The same as _charged before it is routed, by the way there is; None when the charge isn't enough to get there"""
    gone, n = chargeplan.Gone(trip.way, mine), row["leg"]
    came = cars.arrive(trip.way, mine, _stops(trip))
    left = came["at"][n]
    if left is None:
        return None
    stop = (came.get("there") or [None] * len(trip.places))[n]
    had = max(left, stop["to"] if stop else 0) - (gone.at(row["metres"])[0] - gone.place(n)[0])
    return _filled(row, math.floor(had + 0.5), mine) if had >= 0 else None


def _charged(trip, row, real, mine):
    """With the user's car: the charge it comes with, what it is charged to and how long that takes"""
    n = row["leg"] + 1
    had = cars.arrive(real, mine, _stops(trip, n))["at"][n]
    return row if had is None else _filled(row, had, mine)


def _filled(row, had, mine):
    to = max(FULL, min(100, had + 10))
    return {**row, "had": had, "to": to, "seconds": round(cars.between(cars.filling(mine, row["kw"]), had, to) + cars.SETTLE)}


def weighed(trip, rows, target, mine, calls=CALLS):
    """The best of them as the route service has it, and the others after it as they were thought to be. One a road leads to only by a
    long way round gives way to another"""
    cost = lambda r: _cost(r, target)       # noqa: E731
    rows, tried = sorted(rows, key=cost), []
    # On until none left could be clearly better than the best of those routed
    while rows and calls and not rows[0]["charge"] and not (tried and min(map(cost, tried)) <= cost(rows[0]) + CLEAR):
        row, calls = rows.pop(0), calls - 1
        try:
            real, more = _through(trip, row)
        except fetch.Refused:       # no road there
            continue
        except fetch.Error:         # the service is busy: told as thought
            rows.insert(0, row)
            break
        row = {**row, "more": more, "rough": False}
        # Those beside it are as far off the way: another spot is tried next
        rows = sorted(({**r, "more": max(r["more"], more)} if r["rough"] and services.metres((r["lat"], r["lng"]), (row["lat"], row["lng"])) <= BESIDE else r for r in rows), key=cost)
        tried.append(_charged(trip, row, real, mine) if mine and "kw" in row else row)
    # What is beside a charger is known as well as what was routed
    first = min([*tried, *(r for r in rows if r["charge"])], key=cost, default=None)
    return ([first] if first else []) + sorted((r for r in (*tried, *rows) if r is not first), key=cost)


def apart(rows):
    """Not five of one yard: two a spot at most, and one that is on the map twice once"""
    out = []
    for r in rows:
        beside = [o for o in out if abs(o["at"] - r["at"]) < 240]
        if len(beside) < (3 if r["charge"] else 2) \
                and not any(o["name"] == r["name"] or services.metres((o["lat"], o["lng"]), (r["lat"], r["lng"])) < SAME for o in beside):
            out.append(r)
    return out


def suggest(trip, kind, lang="", mine=None, connector="", at=None, before=None, after=None):
    """{ place: a place as the search gives one, with metres and at (seconds of driving) from the start, arrive (seconds with the
    charging before it), leg (it goes after that one of the route's places), more (seconds the trip takes more; rough: only as
    thought), open when one gets there (None: not known), until, holiday, charge: None or the charging stop it is a walk from
    { name, lat, lng, seconds, metres, place }; a charger has a charger's own too, and with a car had, to and seconds; None for none,
    others: OTHERS more, as thought, trouble: why there is none, or what isn't known of these }.
    at: seconds from the start wanted; before, after: only those earlier or later on the way than that"""
    kind = kind_of(kind)
    if trip.mode not in kind.get("modes", ASIDE):
        raise fetch.Error(f"{kind['label']} is for a route by car.")
    target = at if at is not None else min(kind["after"] * 60, trip.seconds / 2)
    start, end = max(trip.start, after or 0), min(trip.end, before if before is not None else trip.end)
    target = max(start, min(end, target))
    find = Finder(trip, kind, lang, mine, connector)
    if start >= end:
        rows = []
    elif kind["id"] == "charge":
        rows = find.strong(start, end)
        if not rows and find.failed:
            raise fetch.Error(find.failed)      # there may be some in the country that can't be read
    else:
        around = waytiles.Around(lang)
        rows = find.beside(around, start, end)
        if len(apart(rows)) <= OTHERS // 2:
            rows += [r for r in find.along(around, start, end, target) if r["id"] not in {o["id"] for o in rows}]
        find.trouble = find.trouble or around.trouble
        if not rows and find.trouble and not find.closed:
            raise fetch.Error(find.trouble)
    rows = apart(weighed(trip, rows, target, mine))
    if not rows:
        return {"kind": kind["id"], "place": None, "others": [], "trouble": find.none(-1 if before is not None else 1 if after is not None else 0)}
    return {"kind": kind["id"], "place": rows[0], "others": rows[1:OTHERS + 1], "trouble": find.trouble}


def trip_of(places, mode, number=0, charges=(), hold=None):
    return Trip(valhalla.one([(p["lat"], p["lng"]) for p in places], mode, number, hold), places, mode, list(charges), hold=hold)


def charging(plan):
    """The stops of a plan of chargeplan.py's as a Trip's charges"""
    at = lambda s: s["by"]["at"]        # noqa: E731
    # Its place among the new ones, less those put before it: there and back a charger may be two of the places
    old = lambda s: s["place"] - sum(not o["old"] and o["place"] < s["place"] for o in plan["stops"]) if s["old"] else None      # noqa: E731
    return [{"lat": s["lat"], "lng": s["lng"], "name": s["name"], "at": at(s), "metres": s["metres"], "seconds": s["seconds"], "place": old(s)} for s in plan["stops"]]


def asked_for(kind, places, mode, lang="", charge=None, around=None):
    """The terminal's and Claude's: suggest's answer on the best way through places of the search's, with the user's own car. When its
    charge doesn't last the way, what the plan proposes is counted on, and for charge it is the answer itself (plan)"""
    import cli
    ways = valhalla.route([(p["lat"], p["lng"]) for p in places], mode)
    found = cli.planned(cli.charged({"mode": mode, "routes": ways[:1]}, charge), places)
    head = {"mode": mode, "from": places[0], "to": places[-1], "stops": places[1:-1]}
    plan, mine = found.get("plan"), found.get("car")
    if plan and kind == "charge" and (plan["stops"] or plan["trouble"]):
        return {**head, "kind": kind, "plan": plan}
    trip = Trip(ways[0], places, mode, charging(plan) if plan else [])
    return {**head, **suggest(trip, kind, lang, mine, at=around and around * 60)}


def main():
    """The window's (app/SuggestStops.qml), one argument: { kind, places: [{ lat, lng }], way: which of the route's, hold: the one picked, mode, charges, lang, values: the
    settings' car, connector, at, before, after, want: one of the others, to be weighed alone,
    unkept: a place is where the phone is }. Companion's too (config/companion/lib/mapssuggest.py)"""
    asked = json.loads(sys.argv[1])
    fetch.keeps = not asked.get("unkept")
    try:
        mine = cars.read(asked["values"]) if asked["mode"] == "car" and asked.get("values") else None
        trip = trip_of(asked["places"], asked["mode"], asked["way"], asked.get("charges") or (), holdway.read(asked.get("hold")))
        if asked.get("want"):
            row, = weighed(trip, [asked["want"]], 0, mine, 1) or [None]
            found = {"kind": asked["kind"], "place": row, "others": [], "trouble": "" if row else "There is no road there."}
        else:
            found = suggest(trip, asked["kind"], asked.get("lang") or "", mine, asked.get("connector") or "",
                            asked.get("at"), asked.get("before"), asked.get("after"))
    except fetch.Error as e:
        print(e, file=sys.stderr)
        return 1
    print(json.dumps(found, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
