"""Another charger in the place of one proposed or accepted on a route (#6060): what there is to pick, for the tile's Change
(app/ChargeSwap.qml). Each is told with what the whole trip takes with it, the other stops weighed anew, from what is known here:
the way there is and how far aside each is (chargeplan.py). The public route service is asked for the one picked alone."""
import json
import statistics
import sys

import car as cars
import chargeplan
import chargers

source = chargers.source
SHOWN = 5
BEST = 3                    # of each stretch of the way, weighed with the whole trip: chargeplan's few takes fewer


def others(way, places, mine, asked):
    """The quickest first, SHOWN at most: [{ a charger as chargeplan.plan's stops have them, more: seconds the trip takes more
    than now, wish: what the plan with it is asked by }].
    asked: { current: { lat, lng, at or leg }, stops: the new ones proposed now with their `by` (the current one too, unless it is accepted
    and left out of places), wish, seconds: the trip now }"""
    now, base = chargeplan.nearby(way), chargeplan.Gone(way, mine)
    every, whole = chargeplan.candidates(way, places, base, mine, now), base.place(len(places) - 1)
    known, current = [], asked["current"]
    for p in asked["stops"]:            # what the route service has told of these already
        s = chargeplan.spotted(every, {**p, "at": p["by"]["at"]})
        if s:
            known.append((p["by"]["come"][1] + p["by"]["away"][1] - s["come"][1] - s["away"][1], s))
            s.update(come=tuple(p["by"]["come"]), away=tuple(p["by"]["away"]))
    # The road to a charger is longer than as the crow flies: by about as much for the others as it was for these
    usual = max(0, statistics.median([more for more, _ in known])) / 2 if known else 0
    it, leg = chargeplan.spotted(every, current), current.get("leg", 0)
    at = it["seconds"] if it else current.get("at", sum(base.place(n)[1] for n in (leg, leg + 1)) / 2)
    beside = [s for _, s in known if s is not it]
    # Between the stops before and after it, or it wouldn't be in its place
    near = [s["seconds"] for s in beside] + [base.place(n)[1] for n, p in enumerate(places) if p.get("to")]
    since, until = max((v for v in near if v < at), default=-1), min((v for v in near if v > at), default=float("inf"))
    pool = chargeplan.few([s for s in every if s["place"] is None and s is not it and since < s["seconds"] < until], mine, BEST)
    point = lambda s: {"lat": s["site"]["lat"], "lng": s["site"]["lng"], "at": round(s["seconds"])}        # noqa: E731
    wish = asked.get("wish") or {}
    picked = [s for s in beside if any(chargeplan.spotted(every, p) is s for p in wish.get("want") or ())]
    never = [*(wish.get("not") or ()), *([point(it)] if it else [])]
    many, out = len(beside) + 1, []
    # As the others are; then with any others; and with a stop more only where it can't be done with as many
    for only, most in ((beside, many), (None, many), (None, many + 1)):
        for s in pool:
            given = {"want": [point(o) for o in [*picked, s]], "not": [p for p in never if chargeplan.spotted(every, p) is not s],
                     "only": None if only is None else [point(o) for o in only], "most": most}
            stops = chargeplan.few(chargeplan.wished(every, given), mine)
            for r in stops:
                if r["place"] is None and not any(r["seconds"] == o["seconds"] and r["site"] is o["site"] for o in beside):
                    r.update(come=(r["come"][0], r["come"][1] + usual), away=(r["away"][0], r["away"][1] + usual))
            found = chargeplan.fastest(stops, whole, mine, most)
            if found:
                out.append((found[0], *next((to, had) for i, to, had in found[1] if stops[i]["site"] is s["site"] and stops[i]["leg"] == s["leg"]), s, given))
        if out:
            break
    out.sort(key=lambda o: o[0])
    rows = []
    for seconds, to, had, s, given in out[:SHOWN]:
        rows.append({**chargers.told(s["site"], now["states"], now["tariffs"], *chargeplan.fitting(mine)), "kw": s["kw"], "metres": _metres(base, s["seconds"]), "old": False,
                     "arrive": had, "leave": to, "seconds": round(cars.between(cars.filling(mine, s["kw"]), had, to) + cars.SETTLE),
                     "by": {"at": round(s["seconds"]), "come": s["come"], "away": s["away"]}, "more": round(seconds - asked["seconds"]), "wish": given})
    return {"others": rows}


def _metres(gone, seconds):
    """How far along the way that is"""
    for i in range(1, len(gone.seconds)):
        if gone.seconds[i] >= seconds:
            took = gone.seconds[i] - gone.seconds[i - 1]
            return round(gone.metres[i - 1] + (gone.metres[i] - gone.metres[i - 1]) * ((seconds - gone.seconds[i - 1]) / took if took else 1))
    return gone.metres[-1]


def rows(points, mine):
    """The chargers at points as they are now, by the car's plug: [a charger as a list has it, or None where there is none]. failed: some
    source couldn't be read, so None may only mean that"""
    if not points:
        return {"rows": []}
    now, out = source.known(source.around([[p["lng"], p["lat"]] for p in points], chargers.NEAR)), []
    for p in points:
        site = min(now["sites"], key=lambda s: source.metres(p, s), default=None)
        out.append(chargers.told(site, now["states"], now["tariffs"], *chargeplan.fitting(mine)) if site and source.metres(p, site) <= chargers.NEAR else None)
    return {"rows": out, "failed": bool(now["failed"])}


def main():
    """The window's, one argument: { points, values } for rows, or what chargeplan.told takes and others' asked"""
    asked = json.loads(sys.argv[1])
    if "points" not in asked:
        return chargeplan.told(asked, lambda way, places, mine: others(way, places, mine, asked))
    try:
        mine = cars.read(asked["values"])
        print(json.dumps(rows(asked["points"], mine) if mine else {"rows": []}, ensure_ascii=False, separators=(",", ":")))
    except chargeplan.fetch.Error as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
