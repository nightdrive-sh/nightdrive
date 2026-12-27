"""The demo's suggested stops in the Maps view (#6115): made-up places by the demo's routes (mapsroute_demo.py), in the shapes suggest.py,
chargeplan.py and chargeswap.py answer. Nothing is asked of anyone."""
import mapsroute_demo as routes

KINDS = {"food": ("Restaurant", "utensils", ("Example Kitchen", "Lakeside Grill", "Old Mill", "Corner Diner")),
         "cafe": ("Cafe", "coffee", ("Example Cafe", "Birch Bakery", "Station Coffee", "Blue Cup")),
         "charge": ("Charging point", "ev-charger", ("Example Charging, Yard", "Crossroads Charging", "Hilltop Charging", "Shore Charging"))}


def _way(given):
    return routes._way([[p["lng"], p["lat"]] for p in given["places"]], given.get("mode", "car"), -0.12 if given["way"] else 0.05, "", 1.09 if given["way"] else 1)


def _at(way, share, kind, n):
    lng, lat = way["line"][min(len(way["line"]) - 1, round(share * (len(way["line"]) - 1)))]
    words, icon, names = KINDS[kind]
    return {"id": "" if kind == "charge" else f"N{len(kind)}{n}{round(share * 100)}", "name": names[n % len(names)], "kind": words, "glyph": icon, "lat": lat, "lng": lng, "address": [], "full": [],
            "brief": "Example Road 1", "cc": "fi", "zoom": 16, "box": None, "metres": round(way["metres"] * share)}


def _charger(row, n=0):
    return {**row, "kw": 150 + 50 * (n % 3), "kw_free": 150, "state": "taken" if n == 2 else "free", "total": 4, "free": 0 if n == 2 else 3, "taken": 1, "broken": 0, "unknown": 0, "price": "0.39 €/kWh",
            "operators": ["Example Charging"]}


def _leg(way, metres):
    gone = 0
    for n, p in enumerate(way["parts"]):
        gone += p["metres"]
        if metres < gone:
            return n
    return len(way["parts"]) - 1


def _suggest(given, way):
    if given.get("want"):
        return {"kind": given["kind"], "place": {**given["want"], "rough": False}, "others": [], "trouble": ""}
    kind, whole, low, high = given["kind"], way["seconds"], given.get("before"), given.get("after")
    first = min(0.8, max(0.15, (given["at"] if given.get("at") is not None else min(7200, whole / 2)) / whole))
    beside = next((c for c in given["charges"] if kind != "charge" and (low is None or c["at"] < low) and (high is None or c["at"] > high)), None)
    rows = []
    for n in range(4):
        share = min(0.88, first + (0, 0.02, -0.03, 0.05)[n])
        at = round(whole * share)
        if low is not None and at >= low or high is not None and at <= high:
            continue
        row = {**_at(way, share, kind, n), "at": at, "arrive": at + sum(c["seconds"] for c in given["charges"] if c["at"] < at), "leg": _leg(way, way["metres"] * share), "charge": None,
               "more": 180 + 60 * n, "rough": n > 0, "open": None if n == 2 else True, "until": "" if n == 2 else "21:00", "always": False, "holiday": False}
        if beside and n < 2:
            row.update(lat=beside["lat"] + 0.001 * (n + 1), lng=beside["lng"] + 0.001, at=beside["at"], arrive=beside["at"], metres=beside["metres"], more=0, rough=False,
                       charge={"name": beside["name"], "lat": beside["lat"], "lng": beside["lng"], "seconds": beside["seconds"], "place": beside.get("place"), "metres": 200 + 150 * n})
        if kind == "charge":
            row = {**_charger(row, n), "had": 45, "to": 80, "seconds": 1500}
        rows.append(row)
    if not rows:
        return {"kind": kind, "place": None, "others": [], "trouble": f"None found {'earlier' if low is not None else 'later'} on the route."}
    return {"kind": kind, "place": rows[0], "others": rows[1:], "trouble": ""}


def _stop(way, share, n):
    at = round(way["seconds"] * share)
    return {**_charger(_at(way, share, "charge", n), n), "place": 0, "old": False, "arrive": 22, "leave": 80, "seconds": 1620, "by": {"at": at, "come": [0, 60], "away": [0, 60]}}


def _plan(given, way):
    """One stop, or on a long way two. What is picked takes the nearest one's place; those on the route already stay"""
    wish, whole = given.get("wish") or {}, way["seconds"]
    new = [_stop(way, share, n) for n, share in enumerate((0.3, 0.62) if way["metres"] > 500000 else (0.45,))]
    if wish.get("only") is not None or sum(bool(p.get("to")) for p in given["places"]) > 1:       # two are enough, with more charge
        new = []
    picked = [{**_stop(way, min(0.98, p["at"] / whole), 1), "lat": p["lat"], "lng": p["lng"]} for p in (*(wish.get("want") or ()), *(wish.get("only") or ()))]
    for s in picked[:len(new)]:
        new.remove(min(new, key=lambda o: abs(o["by"]["at"] - s["by"]["at"])))
    new += picked
    starts = [0]
    for part in way["parts"]:
        starts.append(starts[-1] + part["seconds"])
    old = [{**_stop(way, starts[n] / whole, 0), "lat": p["lat"], "lng": p["lng"], "old": True, "leave": max(80, p["to"]), "at": n} for n, p in enumerate(given["places"]) if p.get("to")]
    new = sorted(new, key=lambda s: s["by"]["at"])
    leg = lambda s: max(n for n, at in enumerate(starts[:-1]) if at <= s["by"]["at"])      # noqa: E731
    for i, s in enumerate(new):
        s["place"] = leg(s) + 1 + i
    for s in old:
        n = s.pop("at")
        s["place"] = n + sum(leg(o) < n for o in new)
    stops = sorted([*old, *new], key=lambda s: s["place"])
    charging = sum(s["seconds"] for s in stops)
    return {"stops": stops, "seconds": whole + charging, "charging": charging, "metres": way["metres"], "end": 24, "guessed": False, "trouble": "", "dropped": False}


def answer(what, given):
    way = _way(given)
    if what == "suggest":
        return _suggest(given, way)
    if what == "chargeplan":
        return _plan(given, way)
    current, wish = given["current"], given.get("wish") or {}
    # One on the route already is left out of its places: before the middle of the part it was on, where the demo's car still gets
    before, on = way["parts"][:current.get("leg", 0)], way["parts"][current.get("leg", 0)]
    share = current.get("at", sum(p["seconds"] for p in before) + on["seconds"] * 0.3) / way["seconds"]
    rows = [_stop(way, min(0.95, share + 0.02 * n), n) for n in (1, 2, 3)]
    point = lambda s: {"lat": s["lat"], "lng": s["lng"], "at": s["by"]["at"]}      # noqa: E731
    others = [point(s) for s in given["stops"] if (s["lat"], s["lng"]) != (given["current"]["lat"], given["current"]["lng"])]
    return {"others": [{**r, "more": 120 * n, "wish": {"want": [*(wish.get("want") or []), point(r)], "not": [], "only": others, "most": 1 + len(others)}} for n, r in enumerate(rows, 1)]}
