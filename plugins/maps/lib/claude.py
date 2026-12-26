#!/usr/bin/env python3
"""Maps' commands for Claude's tools (../mcp.json, #5934), all JSON out: what cli.py and favourites.py give, without what only the
map needs (a route's line has thousands of points) and without what the user keeps from Claude.

  search [--near LAT,LNG] [--limit N] -- WORDS   places and addresses
  search --kind KIND --near LAT,LNG [--open]     the nearest restaurants, petrol stations … (services.py)
  place PLACE                                    all of one
  route [--mode MODE] [--charge PERCENT] -- FROM TO [STOP …]        the way there, by the stops in their order
  suggest [--mode MODE] [--charge PERCENT] [--around MINUTES] -- KIND FROM TO [STOP …]   a stop on the way (suggest.py)
  chargers --near LAT,LNG | --route FROM TO [--via STOP …]   charging points [--power N] [--connector C]
  traffic --near LAT,LNG | --route FROM TO [--via STOP …]    accidents, road works and closed roads (traffic.py)
  favourites                                     those saved in Maps
  save [--name NAME] [--note TEXT] -- PLACE      puts one in Favourites
  unsave KEY UPDATED                             save's undo, while it is as save left it

PLACE is an id search gave (N1378007268) or LAT,LNG; a route's end may be a favourite's name or an address too.
Where the user's Places are (home, work) is never told, as `nightdrive places list --for-claude` leaves it out: not by a
favourite of a Place's name or at one, nor by a route to or by one, nor by a search that begins where the map was left, which is
often home. The other favourites, whose names and addresses tell where one goes, come only with Access › Maps › Your
favourites on (NIGHTDRIVE_MCP_OPTIONS); with it off they are as if they weren't there.
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime

import car as cars
import cli
import favourites
import fetch
import homework
import nominatim
import osmplace
import photon
import prefs
import valhalla

STEPS = 60          # of the best way; a drive across a country has hundreds
CHARGERS = 60       # along a route, from its start
JAMS = 40           # on a route, accidents first
CLOSED = ("The user hasn't let Claude see their favourites (Settings › Claude › Access › Maps › Your favourites). "
          "Ask them for an address instead.")
PLACE = "%s is one of the user's Locations, and where those are isn't told to Claude. Ask them for an address, or tell them Maps shows it."


def allowed():
    """Whether Access lets Claude see the favourites; a run by hand, without the tools' server, isn't Claude's"""
    if not os.environ.get("NIGHTDRIVE_MCP"):
        return True
    try:
        return json.loads(os.environ.get("NIGHTDRIVE_MCP_OPTIONS") or "{}").get("favourites") is True
    except (ValueError, AttributeError):
        return False


def at(p):
    return f"{p['lat']:.5f},{p['lng']:.5f}"


def short(p):
    return {"place": p["id"] or at(p), "name": p["name"], "kind": osmplace.OLD_KINDS.get(p["kind"], p["kind"]), "where": p["brief"], "at": at(p)}


def whole(p):
    d = p.get("details") or {}
    hours = d.get("hours") or {}
    out = {**short(p), "address": p.get("full") or p["address"]}
    del out["where"]
    for k in ("phones", "website", "email", "cuisine", "description", "wheelchair", "wifi"):
        if d.get(k):
            out[k] = d[k]
    if hours:
        out["hours"] = hours["raw"]                 # as OpenStreetMap has them
        out["holiday"] = hours["holiday"]           # they may not hold today
    if hours.get("now"):
        out["open_now"] = hours["now"]["open"]
        out["until"] = hours["now"]["time"]         # there; "" when it doesn't change within a week
    return out


def known():
    """(the names of the user's Places, their favourites Claude may see). One at a Place under another name ("Our house") is
    left out without a word: that it is there would tell as much."""
    mine = favourites.places.load()
    circles = [(favourites.metres({"lat": c["lat"], "lng": c["lon"]}, f), c["radius"], f["key"]) for c in (r.get("centre") for r in mine) if c
               for f in favourites.store.every()]
    at_one = {key for far, radius, key in circles if far <= max(favourites.NEAR, radius)}
    names = [r["name"] for r in mine]
    return names, [f for f in favourites.store.every() if allowed() and f["key"] not in at_one and not is_place(f["name"], names)]


def is_place(name, names):
    """Whether it is one of the Places' names, or another word for their home or work (koti)"""
    which = homework.which_of(name)
    return any(favourites.places.same(name, n) or which and which == homework.which_of(n) for n in names)


def find(ref, lang):
    """The place of an id or a point"""
    if nominatim.ID.fullmatch(ref):
        found = nominatim.lookup(ref, lang)
        if not found:
            raise fetch.Error(f"OpenStreetMap doesn't have {ref} any more.")
        return found
    try:
        return nominatim.here(*cli.point(ref), lang=lang)
    except argparse.ArgumentTypeError as e:
        raise fetch.Error(f"{ref} is no place: give one as maps_search has it (N1378007268), or LAT,LNG.") from e


def told(words, names, shown, lang):
    """A route's end that needs no search: a favourite, an id or a point; else None"""
    if is_place(words, names):
        raise fetch.Error(PLACE % words)
    for f in shown:
        if f["name"].casefold() == words.casefold():
            return f
    if homework.which_of(words):
        raise fetch.Error("Where the user's %s is isn't told to Claude. Ask them for an address." % homework.which_of(words))
    if nominatim.ID.fullmatch(words):
        return find(words, lang)
    try:
        return osmplace.spot(*cli.point(words))
    except argparse.ArgumentTypeError:
        return None


def places(a):
    """A route's, in their order; one that is searched for, near another that is known: the one before it first"""
    names, shown = known()
    if len(a.via) > valhalla.STOPS:
        raise fetch.Error(f"Too many stops: at most {valhalla.STOPS}.")
    words = [" ".join(w.split()) for w in (a.start, *a.via, a.end)]
    out = [told(w, names, shown, a.lang) for w in words]
    for i in range(len(out)):
        # There and back: the same words are the same place, not one of that name near the far end
        out[i] = out[i] or next((out[n] for n in range(i) if words[n].lower() == words[i].lower()), None)
        if not out[i]:
            other = next((p for p in (*reversed(out[:i]), *out[i + 1:]) if p), None)
            found = photon.search(words[i], other and (other["lat"], other["lng"]), None, 1, a.lang)
            if not found:
                raise fetch.Error(f"Nothing found for {words[i]}.")
            out[i] = found[0]
    return out


def way(r):
    return {"minutes": round(r["seconds"] / 60), "km": round(r["metres"] / 1000, 1), "via": r["via"], "toll": r["toll"], "ferry": r["ferry"], **charge(r)}


def charge(r):
    """What is left of the charge at the end of a way, or with stops at each of them too (parts tell it)"""
    if "charge" not in r:
        return {}
    out = r["charge"]["out"]
    return {"charge_at_end": r["charge"]["at"][-1], "runs_out_after_km": None if out is None else round(out / 1000, 1)}


def charging_stops(d):
    """chargeplan.py's proposal: where to charge, for how long, and the trip with it"""
    if d["trouble"]:
        return {"trouble": d["trouble"]}
    return {"stops": [{**{k: v for k, v in charging(p).items() if k != "km_aside"}, "charge_on_coming": p["arrive"], "charge_on_leaving": p["leave"], "minutes": round(p["seconds"] / 60)}
                      for p in d["stops"]],
            "minutes_at_stops": round(d["charging"] / 60), "minutes_in_all": round(d["seconds"] / 60), "km": round(d["metres"] / 1000, 1), "charge_at_end": d["end"],
            "power_guessed": d["guessed"]}


def route(a):
    by, mode = places(a), a.mode or prefs.mode()
    d = cli.planned(cli.charged({"mode": mode, "routes": valhalla.route([(p["lat"], p["lng"]) for p in by], mode)}, a.charge), by)
    ways, mine = d["routes"], d.get("car")
    steps = [{"text": s["text"], "metres": s["metres"]} for s in ways[0]["steps"]]
    parts = [{"from": by[i]["name"], "to": by[i + 1]["name"], "minutes": round(p["seconds"] / 60), "km": round(p["metres"] / 1000, 1), "first_step": p["step"] + 1,
              **({"charge_at_end": ways[0]["charge"]["at"][i + 1]} if mine else {})}
             for i, p in enumerate(ways[0]["parts"])]
    return {"mode": mode, "from": short(by[0]), "to": short(by[-1]), **({"stops": [short(p) for p in by[1:-1]], "parts": parts} if len(by) > 2 else {}),
            **({"car": {"name": mine["name"], "charge_at_start": mine["start"], "kwh": mine["usable"], "kwh_100km": mine["use"], "winter_extra_percent": mine["winter"],
                         "least_at_charger": mine["least_stop"], "least_on_arrival": mine["least_end"]}} if mine else {}),
            **way(ways[0]), **({"charging": charging_stops(d["plan"])} if "plan" in d else {}), "steps": steps[:STEPS],
            "steps_left_out": max(0, len(steps) - STEPS), "other_ways": [way(r) for r in ways[1:]]}


def suggested(a):
    """A stop on the way (suggest.py), or for charge the plan's own when the car's charge doesn't last"""
    import suggest
    by, mode = places(a), a.mode or prefs.mode()
    d = suggest.asked_for(a.kind, by, mode, a.lang, a.charge, a.around)

    def row(p):
        c = p["charge"]
        return {**(charging(p) if "kw" in p else {**short(p), "km": round(p["metres"] / 1000, 1), "open_on_arrival": p["open"], "until": p["until"], "holiday": p["holiday"]}),
                "minutes_from_start": round(p["arrive"] / 60), "minutes_more": round(p["more"] / 60), "minutes_more_estimated": p["rough"],
                "beside_charger": c and {"name": c["name"], "at": at(c), "metres": c["metres"], "minutes_charging": round(c["seconds"] / 60)}}
    ends = {"mode": mode, "from": short(by[0]), "to": short(by[-1])}
    if "plan" in d:
        return {**ends, "charging": charging_stops(d["plan"])}
    return {**ends, "suggestion": d["place"] and row(d["place"]), "others": [row(p) for p in d["others"]], "trouble": d["trouble"]}


def charging(p):
    """A charging point in short; what isn't known is null, never 0 free"""
    known = p["state"] != "unknown"
    out = {"place": at(p), "name": p["name"], "where": p["brief"], "operators": p["operators"], "kw": p["kw"], "points": p["total"],
           "free": p["free"] if known else None, "free_kw": p["kw_free"] if known else None,
           "price": p["price"] or None, "price_notes": p["price_notes"], "km": round(p["metres"] / 1000, 1)}
    return {**out, "km_aside": round(p["aside"] / 1000, 1)} if "aside" in p else out


def chargers_of(a):
    import chargers
    if a.route:
        a.start, a.end = a.route
        by = places(a)
        d = chargers.between(by, a.connector, a.power, mine=prefs.car())
        rows = [charging(p) for p in d["sites"]]
        return {"from": short(by[0]), "to": short(by[-1]), **({"stops": [short(p) for p in by[1:-1]]} if a.via else {}), "at_least_kw": d["power"], "plug": d["connector"], "chargers": rows[:CHARGERS],
                "left_out": max(0, len(rows) - CHARGERS), "country": d["country"], "outside": d["outside"], "trouble": d["trouble"]}
    if a.via:
        raise fetch.Error("Stops need from and to.")
    d = chargers.near(*a.near, a.connector, a.power or 0, a.limit)
    return {"chargers": [charging(p) for p in d["sites"]], "country": d["country"], "trouble": d["trouble"]}


def traffic_of(a):
    """The disturbances on a route or near a point. The times as they are here, with the offset"""
    import traffic
    names = {k["id"]: k["label"] for k in traffic.KINDS}

    def row(i):
        when = {k: datetime.fromtimestamp(i[k]).astimezone().isoformat(timespec="minutes") if i[k] else None for k in ("start", "end")}
        return {"kind": names[i["kind"]], "title": i["title"], "details": i["details"], "language": i["language"], "since": when["start"], "until": when["end"],
                "severity": i["severity"] or None, "at": f"{i['at'][1]:.5f},{i['at'][0]:.5f}", "km": round(i["metres"] / 1000, 1), "link": i["link"]}
    ends = {}
    if a.route:
        a.start, a.end = a.route
        by = places(a)
        d = traffic.along(valhalla.route([(p["lat"], p["lng"]) for p in by], "car")[:1])[0]
        ends = {"from": short(by[0]), "to": short(by[-1]), **({"stops": [short(p) for p in by[1:-1]]} if a.via else {})}
    elif a.via:
        raise fetch.Error("Stops need from and to.")
    else:
        d = traffic.near(*a.near, a.limit)
    return {**ends, "disturbances": [row(i) for i in d["items"][:JAMS]], "left_out": max(0, len(d["items"]) - JAMS) + d.get("more", 0), "covers": d["covers"],
            "covered": "yes" if d["here"] and d.get("all", True) else "partly" if d["here"] else "no", "trouble": d["trouble"],
            "credit": [f"{s['credit']['text']}, {s['credit']['licence']}" for s in d["sources"] if s["asked"]]}


def services_of(a):
    """The nearest of a kind; open_now is null where the hours aren't known. Never near where the map was left, as cli.py has
    it: that is often home"""
    import services
    if a.words or not a.near or a.kind not in services.CHOICES:
        raise fetch.Error("Give either words, or kind and near (LAT,LNG).")
    d = services.near(a.kind, *a.near, a.limit, a.open, a.lang)
    rows = []
    for p in d["places"]:
        h = p["hours"] or {}
        rows.append({**short(p), "km": round(p["metres"] / 1000, 2), "open_now": p["open"], "until": (h.get("now") or {}).get("time") or "", "hours": h.get("raw") or ""})
    return {"places": rows, "within_km": d["within"] / 1000, "trouble": d["trouble"]}


def mine():
    if not allowed():
        raise fetch.Error(CLOSED)
    names, shown = known()
    return {"favourites": [{**short(f), "note": f.get("note") or "", "is_place": False} for f in shown]
            + [{"name": n, "is_place": True} for n in names]}


def save(a):
    p = find(a.place, a.lang)
    p.pop("details", None)              # read anew each time, as the window does
    key = favourites.store.key_of(p)
    if favourites.store.read(key):      # changed instead, its undo would take away what the user had saved
        # Its name only where Claude may have it: "as Home" would tell where that is
        name = next((", as " + f["name"] for f in known()[1] if f["key"] == key), "")
        raise fetch.Error(f"It is in Favourites already{name}.")
    d = favourites.save({**p, **({"name": a.name} if a.name else {}), "note": a.note or ""})
    return {"key": d["key"], **short(d), "note": d["note"], "updated": d["updated"]}


def main():
    ap = argparse.ArgumentParser(prog="maps claude", allow_abbrev=False)
    sub = ap.add_subparsers(dest="do", required=True)

    def command(name):
        s = sub.add_parser(name, allow_abbrev=False)
        s.set_defaults(lang="en")
        return s
    s = command("search")
    s.add_argument("words", nargs="?", default="")
    s.add_argument("--kind")
    s.add_argument("--open", action="store_true")
    s.add_argument("--near", type=cli.point)
    s.add_argument("--limit", type=cli.limit, default=8)
    command("place").add_argument("place")
    s = command("route")
    s.add_argument("start")
    s.add_argument("end")
    s.add_argument("via", nargs="*")
    s.add_argument("--charge", type=cli.percent)
    s.add_argument("--mode", choices=valhalla.MODES)
    s = command("suggest")
    s.add_argument("kind")
    s.add_argument("start")
    s.add_argument("end")
    s.add_argument("via", nargs="*")
    s.add_argument("--charge", type=cli.percent)
    s.add_argument("--around", type=cli.minutes)
    s.add_argument("--mode", choices=valhalla.MODES)
    s = command("chargers")
    where = s.add_mutually_exclusive_group(required=True)
    where.add_argument("--near", type=cli.point)
    where.add_argument("--route", nargs=2)
    s.add_argument("--via", nargs="+", default=[])
    s.add_argument("--power", type=cli.power)
    s.add_argument("--connector", choices=("ccs", "type2", "chademo"), default="")
    s.add_argument("--limit", type=cli.limit, default=8)
    s = command("traffic")
    where = s.add_mutually_exclusive_group(required=True)
    where.add_argument("--near", type=cli.point)
    where.add_argument("--route", nargs=2)
    s.add_argument("--via", nargs="+", default=[])
    s.add_argument("--limit", type=cli.limit, default=8)
    command("favourites")
    s = command("save")
    s.add_argument("place")
    s.add_argument("--name")
    s.add_argument("--note")
    s = command("unsave")
    s.add_argument("key")
    s.add_argument("updated")
    # South of the equator a point begins as an option does (cli.py)
    a = ap.parse_args([" " + v if re.match(r"-\d", v) else v for v in sys.argv[1:]])
    try:
        if a.do == "search" and (a.kind or a.open):
            out = services_of(a)
        elif a.do == "search":
            if not a.words:
                raise fetch.Error("Give words, or kind and near (LAT,LNG).")
            out = {"places": [short(p) for p in photon.search(a.words, a.near, None, a.limit, a.lang)]}
        elif a.do == "place":
            out = whole(find(a.place.strip(), a.lang))
        elif a.do == "route":
            out = route(a)
        elif a.do == "suggest":
            out = suggested(a)
        elif a.do == "chargers":
            out = chargers_of(a)
        elif a.do == "traffic":
            out = traffic_of(a)
        elif a.do == "favourites":
            out = mine()
        elif a.do == "save":
            a.place = a.place.strip()
            out = save(a)
        else:
            gone = favourites.remove(a.key, a.updated)
            out = {"removed": gone["name"] if gone else ""}
    except (fetch.Error, favourites.Refused, OSError) as e:
        print(e, file=sys.stderr)
        return 1
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
