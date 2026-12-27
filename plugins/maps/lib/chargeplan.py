"""Where to charge on a route the car's charge doesn't last (#6035): the stops with which the whole trip, driving and charging
together, is the fastest, how long at each and what is left. Only a proposal: app/ChargePlan.qml, `maps route` and Claude's tool
tell it, and the route changes when the user says so.

The chargers beside the way are weighed first without asking anyone: what each costs in time and charge comes from the way itself
and how far aside it is. Only the chain that wins is routed, as the service is a free public one, and what that tells (a motorway's
charger on the other side) is weighed again, CALLS times at most
(and once for each looser try, when the user's wish below can't be kept to whole).

What the user has said about it (#6060) is kept to: a stop they have accepted is charged at, to what it was accepted with at least, and
the wish is of the proposal's own stops: { want: those picked in another's place, not: those they were picked for, only: the
others there may be beside, so that picking one doesn't change them all, most: how many new stops in all }, each { lat, lng, at:
seconds along the way }. chargeswap.py tells what there is to pick.

Only where the chargers are known (chargesources.py), over a border by each country's own; a way that goes elsewhere gets words of which part
that is, not half a plan."""
import bisect
import json
import math
import sys

import car as cars
import chargers
import fetch
import holdway
import valhalla

source = chargers.source
CALLS = 4                   # ways asked of the route service for a plan, at most
GAIN = 120                  # seconds: a chain that may be this much quicker than the one routed isn't worth asking about
DC, AC = 20, 11             # kW: a slower charger is no stop on the way, for a car that takes DC and one that doesn't
WIDE, BEST = 3, 2           # of each so many per cent of the battery along the way, the best chargers weighed
ROUND, SLOW = 1.4, 40 / 3.6         # a road to one aside is that much longer than as the crow flies, at so many m/s
REAL = 10                   # per cent: a charger picked by the user is charged at by this much at least, not stopped by for show
NEAR = chargers.NEAR


def fitting(mine):
    """The plug and the least power of the chargers the car stops at, as chargers.py's fit takes them"""
    return mine["plug"], AC if mine["plug"] == "type2" else DC


class Gone:
    """What has gone by at each metre of a way: per cent of the battery, and seconds"""
    def __init__(self, way, mine):
        each = mine["use"] * (1 + mine["winter"] / 100) / mine["usable"] / 1000
        self.metres, self.charge, self.seconds = [0], [0], [0]
        for s in way["steps"]:
            self.metres.append(self.metres[-1] + s["metres"])
            self.charge.append(self.charge[-1] + s["drive"] * each)
            self.seconds.append(self.seconds[-1] + s["seconds"])
        self.starts = [*(p["step"] for p in way["parts"]), len(way["steps"])]       # each place's, among those

    def at(self, metres):
        i = min(max(1, bisect.bisect_left(self.metres, metres)), len(self.metres) - 1)
        long = self.metres[i] - self.metres[i - 1]
        share = min(1, max(0, (metres - self.metres[i - 1]) / long)) if long else 0
        return tuple(v[i - 1] + (v[i] - v[i - 1]) * share for v in (self.charge, self.seconds))

    def place(self, n):
        return self.charge[self.starts[n]], self.seconds[self.starts[n]]


def nearby(way):
    """What the sources along a way know (chargesources.known)"""
    d = source.known(source.around(way["line"], chargers.ASIDE))
    # Without a country's on the way a plan would pass by what is there, one accepted too, and not say so
    lost = [s for s in d["sources"] if s.get("failed") and any(source.inside(lng, lat, s["area"]["outline"]) for lng, lat, _ in chargers._thin(way["line"], 1000))]
    if lost:
        raise fetch.Error(" ".join(dict.fromkeys(s["trouble"] for s in lost)))
    return d


def _working(site, states):
    """A site without its points known to be out of order"""
    return {**site, "stations": [{**s, "points": [p for p in s["points"] if states.get(p[0], "?")[0] != "x"]} for s in site["stations"]]}


def candidates(way, places, gone, mine, known):
    """The chargers a stop could be at: { site, kw, leg: which part of the way, place: which of the places it is
    already or None, floor: what it was accepted to be charged to, charge, seconds: gone by there, come, away: what coming to it and going on add, (per cent, seconds) }"""
    here, states, out = known["sites"], known["states"], []

    def kw(site):
        row = chargers.fit(_working(site, states), states, *fitting(mine))
        return row["kw"] if row else 0
    # A stop of the route that is at a charger is one to charge at too, and not another beside itself: on the parts that touch it.
    # Further on, on the way back, it may be stopped at again. The same goes for the route's ends
    beside = {(n, id(s)) for n, p in ((0, places[0]), (len(places) - 2, places[-1])) for s in here if source.metres(p, s) <= NEAR}
    for n, p in enumerate(places[1:-1], 1):
        site = min(here, key=lambda s: source.metres(p, s), default=None)
        if site and source.metres(p, site) <= NEAR and kw(site):
            charge, seconds = gone.place(n)
            beside |= {(n - 1, id(site)), (n, id(site))}
            out.append({"site": site, "kw": kw(site), "leg": n, "place": n, "floor": p.get("to"), "charge": charge, "seconds": seconds, "come": (0, 0), "away": (0, 0)})
    each = mine["use"] * (1 + mine["winter"] / 100) / mine["usable"] / 1000
    ends = [*(p["point"] for p in way["parts"]), len(way["line"])]
    for n, part in enumerate(way["parts"]):         # by its parts: on the way there and back one is passed twice
        line = way["line"][ends[n]:ends[n + 1]]
        long = chargers._thin(line)[-1][2]
        first, last = (gone.metres[gone.starts[i]] for i in (n, n + 1))
        for site, metres, aside in chargers.passed(here, line):
            strong = 0 if (n, id(site)) in beside else kw(site)
            if strong:
                charge, seconds = gone.at(first + (metres / long * (last - first) if long else 0))
                off = (aside * ROUND * each, aside * ROUND / SLOW)
                out.append({"site": site, "kw": strong, "leg": n, "place": None, "charge": charge, "seconds": seconds, "come": off, "away": off})
    return out


def spotted(stops, p):
    """Which new stop is at a point: of those on the way there and back the one meant, by its place on the way (at) or its leg"""
    return min((s for s in stops if s["place"] is None and source.metres(p, s["site"]) <= NEAR),
               key=lambda s: (p.get("leg", s["leg"]) != s["leg"], abs(s["seconds"] - p.get("at", s["seconds"]))), default=None)


def wished(stops, wish, keep=True):
    """The stops by the user's wish, those it wants and (keep) those accepted not to be passed by; None when one wanted isn't there"""
    stops = [dict(s) for s in stops]
    for p in wish.get("not") or ():
        out = spotted(stops, p)
        stops = [s for s in stops if s is not out]
    for p in wish.get("want") or ():
        s = spotted(stops, p)
        if not s:
            return None
        s.update(must=True, gap=REAL)
    if wish.get("only") is not None:
        beside = [spotted(stops, p) for p in wish["only"]]
        stops = [s for s in stops if s["place"] is not None or s.get("must") or any(s is o for o in beside)]
    for s in stops if keep else ():
        if s.get("floor"):
            s["must"] = True
    return stops


def few(stops, mine, best=BEST):
    """In driving order, of each stretch the best: a chain of a hundred towns' chargers is weighed in a blink, of a thousand not"""
    tables, stretches = {}, {}

    def cost(s):
        table = tables.setdefault(s["kw"], cars.filling(mine, s["kw"]))
        return s["come"][1] + s["away"][1] + cars.between(table, mine["least_stop"], 70)
    for s in stops:
        if s["place"] is None and not s.get("must"):
            stretches.setdefault((s["leg"], int(s["charge"] / WIDE)), []).append(s)
    chosen = [s for of in stretches.values() for s in sorted(of, key=cost)[:best]] + [s for s in stops if s["place"] is not None or s.get("must")]
    return sorted(chosen, key=lambda s: (s["leg"], s["seconds"], s["charge"]))


def fastest(stops, whole, mine, room=None):
    """The quickest chain: (seconds in all, [(which of stops, the charge it is left with, and come to with) …]), or None when there is
    none. One that must be isn't passed by. In whole per cents, what a stretch takes rounded up. whole: (per cent, seconds) of the way. room: how many new stops there may be, None
    for any; only then are chains told apart by how many they have, as it takes longer."""
    never, layers = float("inf"), 1 if room is None else room + 1
    ends = [*stops, {"charge": whole[0], "seconds": whole[1], "come": (0, 0), "place": 0}]       # the last is where the route ends
    came = [[{} for _ in range(layers)] for _ in ends]      # by layer {charge on coming: (seconds, from: (stop, layer, charge left with, charge it came with))}
    best = never

    def go(i, k, leaving, charge, seconds, away):
        nonlocal best
        # leaving: {charge: (seconds, the charge it came with)}
        for j in range(i + 1, len(ends)):
            to = ends[j]
            if j > i + 1 and ends[j - 1].get("must"):
                break
            if to["charge"] - charge > 100:
                break
            last = j == len(stops)
            takes = math.ceil(to["charge"] - charge + away[0] + to["come"][0] - 1e-9)
            least = takes + mine["least_end" if last else "least_stop"]
            time = to["seconds"] - seconds + away[1] + to["come"][1]
            layer = k if room is None or last or to["place"] is not None else k + 1
            if least > 100 or layer >= layers:
                continue
            there, rest = came[j][layer], whole[1] - to["seconds"]
            for left, (spent, had) in leaving.items():
                if left < least or spent + time + rest >= best:
                    continue
                old = there.get(left - takes)
                if old is None or spent + time < old[0]:
                    there[left - takes] = (spent + time, (i, k, left, had))
                    if last:
                        best = spent + time
    start = math.floor(mine["start"])
    go(-1, 0, {start: (0, None)}, 0, 0, (0, 0))
    tables = {}
    for i, s in enumerate(stops):
        table, gap = tables.setdefault(s["kw"], cars.filling(mine, s["kw"])), s.get("gap", 1)
        floor = s.get("floor") if s.get("must") else 0
        for k in range(layers):
            leaving, low = {}, (never, 0)
            for charge in range(mine["least_stop"] + gap, 101):
                spent = came[i][k].get(charge - gap)
                if spent:
                    low = min(low, (spent[0] + cars.SETTLE - table[charge - gap], charge - gap))
                if low[0] < never and charge >= (floor or 0):
                    leaving[charge] = (low[0] + table[charge], low[1])
            if leaving:
                go(i, k, leaving, s["charge"], s["seconds"], s["away"])
    found = min(((spent, k, had) for k in range(layers) for had, (spent, _) in came[-1][k].items()), default=None)
    if not found:
        return None
    seconds, k, had = found
    chain, at = [], (len(stops), k, had)
    while True:
        i, k, left, had = came[at[0]][at[1]][at[2]][1]
        if i < 0:
            return seconds, chain[::-1]
        chain.append((i, left, had))
        at = (i, k, had)


def _through(places, chain):
    """The route's places with a chain's new stops among them, each { lat, lng, stop: the chain's or None }"""
    out = []
    for n, p in enumerate(places):
        out.append({"lat": p["lat"], "lng": p["lng"], "stop": next((s for s in chain if s["place"] == n), None), "old": n})
        out += [{"lat": s["site"]["lat"], "lng": s["site"]["lng"], "stop": s, "old": None} for s in chain if s["place"] is None and s["leg"] == n]
    return out


def _measure(by, real, base, mine):
    """What a routed chain's stops really add, in their come and away. What a stretch between two new ones adds can't be told
    apart: half to each"""
    gone, new = Gone(real, mine), lambda p: p["old"] is None
    spot = lambda p: (p["stop"]["charge"], p["stop"]["seconds"]) if new(p) else base.place(p["old"])        # noqa: E731
    for n, (a, b) in enumerate(zip(by, by[1:])):
        more = [(gone.place(n + 1)[i] - gone.place(n)[i]) - (spot(b)[i] - spot(a)[i]) for i in (0, 1)]
        share = tuple(m / (new(a) + new(b) or 1) for m in more)
        if new(a):
            a["stop"]["away"] = share
        if new(b):
            b["stop"]["come"] = share


def _plan(every, base, places, mine, wish, keep, calls, hold=None):
    """hold: the way picked, which the chain keeps to (holdway.py). calls: [how many ways may still be asked]. (the routed way, its places as _through has them, { place: charge left with }), or None"""
    stops, whole, room = wished(every, wish, keep), base.place(len(places) - 1), valhalla.STOPS - (len(places) - 2)
    if stops is None:
        return None
    stops, most = few(stops, mine), wish.get("most")

    def weigh(of):
        if most is not None:
            return fastest(of, whole, mine, max(0, min(most, room)))
        found = fastest(of, whole, mine)
        if found and sum(of[i]["place"] is None for i, *_ in found[1]) > room:
            found = fastest(of, whole, mine, room)
            if not found:
                raise Unable(f"Charging on the way would take more stops than a route can have ({valhalla.STOPS}).")
        return found
    for n, s in enumerate(stops):
        s["key"] = n
    routed = {}         # by the chain's keys: what the service gave, the places, and the stops as they were measured on it

    def ready():
        """The quickest of those routed, (seconds, key, chain), or None: one may have turned out not to get there"""
        out = []
        for key, (_, _, measured) in routed.items():
            found = fastest(measured, whole, mine)
            if found and len(found[1]) == len(measured):
                out.append((found[0], key, [(measured[i], to) for i, to, _ in found[1]]))
        return min(out, key=lambda r: r[0], default=None)
    for _ in range(max(1, calls[0])):
        found, had = weigh(stops), ready()
        if not found or had and had[0] - found[0] < GAIN:
            break
        chain = [stops[i] for i, *_ in found[1]]
        key = tuple(s["key"] for s in chain)
        if key in routed:
            break
        by = _through(places, chain)
        calls[0] -= 1
        try:
            real = valhalla.route([(p["lat"], p["lng"]) for p in by], "car", hold)[0]
        except fetch.Refused:       # no road to one of them: without those not on a way yet
            fine = {k for keys in routed for k in keys}
            left = [s for s in stops if s["key"] not in key or s["key"] in fine or s["place"] is not None]
            if any(s.get("gap") for s in stops if s not in left):
                return None         # maybe the one the user picked
            stops = left
            continue
        except fetch.Error:
            if had:                 # the service is busy: the one routed does
                break
            raise
        _measure(by, real, base, mine)
        routed[key] = (real, by, [dict(s) for s in chain])
    had = ready()
    if not had:
        if found:
            raise Unable("Those nearest the route turned out to be too far by road. Pick one yourself among the route's chargers (e).")
        return None
    real, by, _ = routed[had[1]]
    left = {s["key"]: to for s, to in had[2]}
    return real, by, {n: left[p["stop"]["key"]] for n, p in enumerate(by) if p["stop"]}


class Unable(Exception):
    """Why there is no plan, in words for the user"""


def _kept_to(every, base, places, mine, wish, hold=None):
    """_plan by the user's wish, and where that doesn't get there, by less of it: first with any others beside,
    then with as many as it takes, and with nothing picked, by none of it, and at last without what was accepted. None: what they picked can't be done"""
    tries = [(wish, True)] + [({**wish, "only": None}, True)] * (wish.get("only") is not None) + [({**wish, "only": None, "most": None}, True)] * (wish.get("most") is not None)
    if not wish.get("want"):
        tries += [({}, True)] * bool(wish.get("not")) + [({}, False)] * any(p.get("to") for p in places)
    calls = [CALLS]
    for given, keep in tries:
        why = None
        try:
            found = _plan(every, base, places, mine, given, keep, calls, hold)
        except Unable as e:
            found, why = None, e
        if found:
            return found
    if wish.get("want"):
        return None
    raise why or Unable("No charging points on the way get you there with the charge you want left.")


def plan(way, places, mine, wish=None, hold=None):
    """The stops for a way of valhalla.py's through places ({ lat, lng, to: what one accepted is charged to }), by the car with its start, winter and least charges: { stops: [{ a charger
    as chargers.along gives it, metres, place: which of the new places it is, old: it is on the route already, arrive, leave,
    seconds: there, by: { at, come, away }, for the wish and chargeswap.py }], seconds: the trip in all, charging: of it at the stops, metres, end: the charge on arrival, guessed: the car's
    power isn't known, trouble: "" or why there are none, dropped: what the wish wants can't be done, and there is no plan by it }. No stops and no trouble: the route's own charging stops aren't needed"""
    none = {"stops": [], "seconds": 0, "charging": 0, "metres": 0, "end": None, "guessed": False, "dropped": False}
    try:
        now = nearby(way)
        outside = chargers.outside(way, now["sources"])
        if outside:
            raise Unable(outside)
        base = Gone(way, mine)
        found = _kept_to(candidates(way, places, base, mine, now), base, places, mine, wish or {}, hold)
        if not found:
            return {**none, "trouble": "", "dropped": True}
    except (Unable, fetch.Error) as e:
        return {**none, "trouble": str(e)}
    real, by, levels = found
    charge = cars.arrive(real, mine, [{"to": levels[n], "kw": p["stop"]["kw"]} if n in levels else None for n, p in enumerate(by)])
    gone, out = Gone(real, mine), []
    for n in sorted(levels):
        s = by[n]["stop"]
        row = chargers.told(s["site"], now["states"], now["tariffs"], *fitting(mine))
        out.append({**row, "kw": s["kw"], "metres": gone.metres[gone.starts[n]], "place": n, "old": by[n]["old"] is not None,
                    "arrive": charge["at"][n], "leave": levels[n], "seconds": charge["there"][n]["seconds"],
                    "by": {"at": round(s["seconds"]), "come": s["come"], "away": s["away"]}})
    return {"stops": out, "seconds": real["seconds"] + charge.get("charging", 0), "charging": charge.get("charging", 0), "metres": real["metres"], "end": charge["at"][-1],
            "guessed": not mine["ac" if mine["plug"] == "type2" else "dc"], "trouble": "", "dropped": False}


def told(asked, answer):
    """What a window's process says: answer(the way, its places, the car) for { places: [{ lat, lng, to }], way: which of the route's,
    hold: the one picked, when the user did (holdway.py), values: the settings' car and its numbers, as the window has them now, unkept: a place is where the phone is (fetch.keeps) }"""
    fetch.keeps = not asked.get("unkept")
    try:
        mine, places = cars.read(asked["values"]), asked["places"]
        if not mine:
            raise fetch.Error("That route is no longer available.")
        found = answer(valhalla.one([(p["lat"], p["lng"]) for p in places], number=asked["way"], hold=holdway.read(asked.get("hold"))), places, mine)
    except fetch.Error as e:
        print(e, file=sys.stderr)
        return 1
    print(json.dumps(found, ensure_ascii=False, separators=(",", ":")))
    return 0


def main():
    """The window's (app/ChargePlan.qml): one argument, what told takes and the wish"""
    asked = json.loads(sys.argv[1])
    return told(asked, lambda way, places, mine: plan(way, places, mine, asked.get("wish"), holdway.read(asked.get("hold"))))


if __name__ == "__main__":
    sys.exit(main())
