#!/usr/bin/env python3
"""Maps' search, places and routes: for the window (app/Lookup.qml, app/Route.qml) and `maps search` (bin/maps), as JSON or as
lines to read."""
import argparse
import json
import math
import os
import re
import sys
import time
from pathlib import Path

import car as cars
import fetch
import geolink
import holdway
import nominatim
import osmplace
import photon
import prefs
import valhalla


def point(text):
    try:
        lat, lng = (float(v) for v in text.split(","))
    except ValueError:
        lat = math.nan
    if not (abs(lat) <= 90 and abs(lng) <= 180):
        raise argparse.ArgumentTypeError(f"not valid coordinates: {text} (use LAT,LNG, such as 60.17,24.94)")
    return lat, lng


def limit(text):
    if not text.isdecimal() or not 1 <= int(text) <= 20:
        raise argparse.ArgumentTypeError("must be from 1 to 20")
    return int(text)


def last():
    """Where the map was left (AppPlace), for a search from a terminal: near that first."""
    try:
        home = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
        view = json.loads((home / "maps/place.json").read_text())["rest"]["view"]
        return (float(view["lat"]), float(view["lng"])), float(view["zoom"])
    except (OSError, ValueError, KeyError, TypeError):
        return None, None


def tell(p):
    where = f"{p['lat']:.5f},{p['lng']:.5f}"
    print(f"{p['name']}  ({', '.join(t for t in (p['kind'], p['brief']) if t)})  {where}")


def end(words, lang):
    """A route's end: coordinates, a favourite by its name, or the first place the search finds."""
    try:
        return osmplace.spot(*point(words))         # whole degrees too, which in the search are words
    except argparse.ArgumentTypeError:
        pass
    import favourites           # here: the search as one types has no use for it
    import homework
    mine = homework.named(favourites.every(), words)
    if mine:
        return mine
    if homework.which_of(words):        # what the search would find by that word is no one's home
        raise fetch.Error(f"Your {homework.which_of(words)} address isn't set. Add it with: maps address {homework.which_of(words)}")
    found = photon.search(words, *last(), 1, lang)
    if not found:
        raise fetch.Error(f"Nothing found for {words}.")
    return found[0]


def far(metres, imperial):
    if imperial:
        miles = metres / 1609.344
        return f"{round(metres / 0.3048, -1):.0f} ft" if miles < 0.1 else f"{miles:.1f} mi" if miles < 99.95 else f"{miles:.0f} mi"
    return f"{metres} m" if metres < 1000 else f"{metres / 1000:.1f} km" if metres < 99950 else f"{metres / 1000:.0f} km"


def long(seconds):
    minutes = max(1, round(seconds / 60))
    return f"{minutes // 60} h {minutes % 60} min" if minutes >= 60 else f"{minutes} min"


def held(text):
    """The way picked in the window (holdway.py)"""
    hold = holdway.read(json.loads(text))       # argparse has the words for a ValueError
    if not hold:
        raise ValueError
    return hold


def places(start, via, last, lang):
    """A route's places in their order"""
    if len(via) > valhalla.STOPS:       # before each is searched for
        raise fetch.Error(f"Too many stops: at most {valhalla.STOPS}.")
    return [end(w, lang) for w in (start, *via, last)]


def through(d):
    return " → ".join(p["name"] for p in (d["from"], *d["stops"], d["to"]))


def letter(n):
    """The n:th place of a route, as the window has it"""
    return chr(ord("A") + n)


def percent(text):
    if not text.isdecimal() or not 1 <= int(text) <= 100:
        raise argparse.ArgumentTypeError("must be from 1 to 100")
    return int(text)


def minutes(text):
    if not text.isdecimal() or not 1 <= int(text) <= 6000:
        raise argparse.ArgumentTypeError("must be whole minutes, such as 90")
    return int(text)


def charged(found, charge):
    """The answer of a route by car with what is left in the user's electric car: car, and each way's charge (car.py's arrive)"""
    mine = prefs.car()
    if found["mode"] != "car" or not mine:
        if charge:
            raise fetch.Error("Give your electric car in Maps' settings first (⌘, then y)." if found["mode"] == "car" else "--charge is for a route by car.")
        return found
    mine["start"] = charge or mine["start"]
    for r in found["routes"]:
        r["charge"] = cars.arrive(r, mine)
    return {**found, "car": mine}


def planned(found, by):
    """That with the best way's charging stops (chargeplan.py), when the charge doesn't last it"""
    mine = found.get("car")
    if not mine or cars.lasts(found["routes"][0]["charge"], mine):
        return found
    import chargeplan
    return {**found, "plan": chargeplan.plan(found["routes"][0], by, mine)}


def left(percent):
    return "not enough charge" if percent is None else f"about {percent} %"


def tell_charge(d, r):
    """The charge at the end, and where it runs out"""
    out = r["charge"]["out"]
    return left(r["charge"]["at"][-1]) + (f": it runs out after {far(out, prefs.imperial())}" if out is not None else " on arrival")


def tell_plan(d):
    imperial = prefs.imperial()
    if d["trouble"]:
        print(f"  Charging: {d['trouble']}")
        return
    many = len(d["stops"])
    print(f"  Charging: {many} {'stop' if many == 1 else 'stops'}, about {long(d['charging'])}; {long(d['seconds'])} in all, about {d['end']} % on arrival")
    for s in d["stops"]:
        print(f"  {far(s['metres'], imperial):>8}  {s['name']}, {s['brief']}  {s['kw']:g} kW  {s['arrive']} → {s['leave']} %, {long(s['seconds'])}  {s['lat']:.5f},{s['lng']:.5f}")


def tell_route(d):
    imperial = prefs.imperial()
    print(f"{through(d)}, {valhalla.WORDS[d['mode']]}")
    for i, r in enumerate(d["routes"]):
        more = [f"via {r['via']}"] * bool(r["via"]) + ["toll"] * r["toll"] + ["ferry"] * r["ferry"]
        print(f"{'' if i == 0 else 'or '}{long(r['seconds'])}, {far(r['metres'], imperial)}{'  (' + ', '.join(more) + ')' if more else ''}")
        if "car" in d:
            print(f"  {d['car']['name']}, {d['car']['start']} % at the start{', winter +%g %%' % d['car']['winter'] if d['car']['winter'] else ''}: {tell_charge(d, r)}")
        if i == 0 and "plan" in d:
            tell_plan(d["plan"])
        heads = {p["step"]: (n, p) for n, p in enumerate(r["parts"])} if d["stops"] else {}
        for at, s in enumerate(r["steps"] if i == 0 else []):
            if at in heads:
                n, p = heads[at]
                print(f"{letter(n)} → {letter(n + 1)}  {long(p['seconds'])}, {far(p['metres'], imperial)}{', ' + left(r['charge']['at'][n + 1]) if 'car' in d else ''}")
            print(f"  {far(s['metres'], imperial) if s['metres'] else '':>8}  {s['text']}")


def power(text):
    if not text.isdecimal() or int(text) > 5000:
        raise argparse.ArgumentTypeError("must be whole kilowatts, such as 150")
    return int(text)


def chargers(a):
    import chargers as points
    if a.route:
        all_of = places(a.route[0], a.via, a.route[1], a.lang)
        return {"from": all_of[0], "to": all_of[-1], "stops": all_of[1:-1], **points.between(all_of, a.connector, a.power, a.way, prefs.car(), a.hold)}
    if a.via:
        raise fetch.Error("--via needs --route FROM TO.")
    at = a.near or last()[0]
    if not at:
        raise fetch.Error("Give a location: --near LAT,LNG or --route FROM TO.")
    return points.near(*at, a.connector, a.power or 0, a.limit)


def tell_chargers(d):
    import chargers as points
    imperial = prefs.imperial()
    if "way" in d:
        print(f"{through(d)}, {far(d['way']['metres'], imperial)}: {d['power']} kW or more{', ' + points.words(d['connector']) if d['connector'] else ''}")
    for s in d["sites"]:
        free = f"{s['free']} of {s['total']} free" if s["state"] in ("free", "taken") else "out of order" if s["state"] == "broken" else "availability unknown"
        slower = f" ({s['kw_free']:g} kW)" if 0 < s["kw_free"] < s["kw"] else ""
        print(f"  {far(s['metres'], imperial):>8}  {s['name']}, {s['brief']}  {s['kw']:g} kW  {free}{slower}  {s['price'] or 'price unknown'}  {s['lat']:.5f},{s['lng']:.5f}")
    if not d["sites"]:
        none, many = f"No charging points {'along the route' if 'way' in d else 'nearby'}.", " and " in d["country"]
        print(f"{none} Only {d['country']} {'are' if many else 'is'} covered." if d["country"] and not d.get("outside") else none)
    if d.get("outside"):
        print(d["outside"])
    if d["trouble"]:
        print(d["trouble"], file=sys.stderr)


def traffic(a):
    import traffic as known
    if a.route:
        all_of = places(a.route[0], a.via, a.route[1], a.lang)
        ways = valhalla.route([(p["lat"], p["lng"]) for p in all_of], "car", a.hold)
        if a.ways:
            return {"ways": known.along(ways)}
        return {"from": all_of[0], "to": all_of[-1], "stops": all_of[1:-1], "way": {k: ways[0][k] for k in ("metres", "seconds")}, **known.along(ways[:1])[0]}
    if a.via:
        raise fetch.Error("--via needs --route FROM TO.")
    at = a.near or last()[0]
    if not at:
        raise fetch.Error("Give a location: --near LAT,LNG or --route FROM TO.")
    return known.near(*at, a.limit)


def moment(at, end=False):
    """The day, and the time when it isn't the day's own start or end"""
    t = time.localtime(at)
    if end and (t.tm_hour, t.tm_min) == (0, 0):
        t = time.localtime(at - 60)
    return time.strftime("%Y-%m-%d" if (t.tm_hour, t.tm_min) == ((23, 59) if end else (0, 0)) else "%Y-%m-%d %H:%M", t)


def tell_traffic(d):
    """A route's in the order they matter, or a place's by distance"""
    import traffic as known
    imperial, names = prefs.imperial(), {k["id"]: k["label"] for k in known.KINDS}
    if "way" in d:
        print(f"{through(d)}, {far(d['way']['metres'], imperial)}")
    for i in d["items"]:
        when = ", ".join([f"since {moment(i['start'])}"] * bool(i["start"]) + [f"until {moment(i['end'], True)}"] * bool(i["end"]))
        print(f"  {far(i['metres'], imperial):>8}  {names[i['kind']]}: {i['title']}{'  (' + when + ')' if when else ''}  {i['at'][1]:.5f},{i['at'][0]:.5f}")
        for line in i["details"].splitlines():
            print(f"            {line}")
    if d.get("more"):
        print(f"  and {d['more']} more further off")
    if not d["items"] and d["here"] and not d["trouble"]:
        print(f"No traffic disturbances {'on the route' if 'way' in d else 'nearby'}.")
    if not d["here"] or "all" in d and not d["all"]:
        print(f"Traffic information covers only {d['covers']}." if d["covers"] else "There is no traffic information.")
    if d["trouble"]:
        print(d["trouble"], file=sys.stderr)
    for c in [s["credit"] for s in d["sources"] if any(i["source"] == s["id"] for i in d["items"])]:
        print(f"Source: {c['text']}, {c['licence']}")


def suggested(a):
    """A stop on the way there (suggest.py), with the user's electric car as a route has it. A plan's chargers are the answer to charge"""
    import suggest
    all_of, mode = places(a.start, a.via, a.end, a.lang), a.mode or prefs.mode()
    return suggest.asked_for(a.kind, all_of, mode, a.lang, a.charge, a.around)


def tell_suggested(d):
    imperial = prefs.imperial()
    print(f"{through(d)}, {valhalla.WORDS[d['mode']]}")
    if "plan" in d:
        tell_plan(d["plan"])
        return
    for i, p in enumerate([d["place"]] * bool(d["place"]) + d["others"]):
        more = f"{p['charge']['name']} (charging {long(p['charge']['seconds'])}) is {far(p['charge']['metres'], imperial)} away" if p["charge"] else f"+{long(p['more'])}" if p["more"] >= 30 else "no extra time"
        state = f"{p['kw']:g} kW, {p['free']}/{p['total']} free" if "kw" in p else "hours unknown" if p["open"] is None else "open 24 hours" if p["always"] else "open on arrival" + (f", until {p['until']}" if p["until"] else "")
        print(f"{'  ' if i == 0 else '  or '}{p['name']}{', ' + p['brief'] if p['brief'] else ''}  {long(p['arrive'])}, {far(p['metres'], imperial)} from the start  {'about ' * (p['rough'] and p['more'] >= 30)}{more}  {state}  {p['lat']:.5f},{p['lng']:.5f}")
    if d["trouble"]:
        print(d["trouble"], file=sys.stderr)


def services_of(a):
    import services
    if a.words:
        raise fetch.Error("Give either words or --kind, not both.")
    at = a.at or last()[0]
    if not at:
        raise fetch.Error("Give a location: --at LAT,LNG.")
    return services.near(a.kind, *at, a.limit, a.open, a.lang)


def tell_services(d):
    imperial = prefs.imperial()
    for p in d["places"]:
        state = "hours unknown" if p["open"] is None else "open" if p["open"] else "closed"
        print(f"  {far(p['metres'], imperial):>8}  {p['name']}{', ' + p['brief'] if p['brief'] else ''}  {state}  {p['lat']:.5f},{p['lng']:.5f}")
    if not d["places"]:
        print(f"Nothing found within {far(d['within'], imperial)}.", file=sys.stderr)
    if d["trouble"]:
        print(d["trouble"], file=sys.stderr)


def locate(a):
    import here
    # The user keeps where they are from Claude: its tools have no such thing, nor has its shell. The window, whoever's shell
    # it was started from, takes these away from its own question (app/Here.qml)
    if (os.environ.get("CLAUDECODE") or os.environ.get("NIGHTDRIVE_MCP")):
        raise fetch.Error("Where the user is isn't told to Claude. Ask them for an address.")
    return here.find({"yes": True, "no": False}.get(a.lookup)) if a.window else here.known()


def tell_where(d):
    spot = f"{d['lat']:.5f},{d['lng']:.5f}"
    if d["place"]:
        print(f"At {d['place']}  {spot}")
    else:
        print(f"{'Approximate: within' if d['rough'] else 'Within'} {far(d['accuracy'], prefs.imperial())} of  {spot}")


def main():
    language = (os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or "").split("_")[0]
    kinds = json.loads(Path(__file__).with_name("kinds.json").read_text())
    ap = argparse.ArgumentParser(prog="maps", allow_abbrev=False)
    sub = ap.add_subparsers(dest="do", required=True)

    def command(name, words):
        s = sub.add_parser(name, help=words, allow_abbrev=False)
        s.add_argument("--json", action="store_true")
        s.add_argument("--lang", default=language if language.isalpha() and len(language) in (2, 3) else "")
        return s
    s = command("search", "find places and addresses, or services near a location")
    s.add_argument("words", nargs="*")
    s.add_argument("--kind", choices=[k["id"] for k in kinds if k["tags"]], help="the nearest of a kind, instead of words")
    s.add_argument("--open", action="store_true", help="with --kind: without those known to be closed now")
    s.add_argument("--at", type=point, help="LAT,LNG: nearest first (default: the last map view)")
    s.add_argument("--zoom", type=float)
    s.add_argument("--limit", type=limit, default=8)
    s = command("place", "details of a place, by its OpenStreetMap ID (N1378007268)")
    s.add_argument("id")
    s = command("here", "what is at these coordinates")
    s.add_argument("point", type=point)
    s.add_argument("--zoom", type=float, default=18)
    s = command("link", "read a geo: link")
    s.add_argument("uri")
    def via(s):
        s.add_argument("--via", action="append", default=[], metavar="STOP", help=f"a stop on the way, in their order (repeatable, at most {valhalla.STOPS})")
        s.add_argument("--hold", type=held, help=argparse.SUPPRESS)      # the window's: the way picked, to keep to
    s = command("route", "directions from one place to another")
    s.add_argument("start", metavar="FROM", help="LAT,LNG, home, work, a favourite's name, an address or a place")
    s.add_argument("end", metavar="TO")
    via(s)
    s.add_argument("--mode", choices=valhalla.MODES, help="default: the one in Maps' settings, or car")
    s.add_argument("--charge", type=percent, metavar="PERCENT", help="your electric car's charge at the start (default: the one last used in Maps)")
    s.add_argument("--traffic", action="store_true", help=argparse.SUPPRESS)     # Companion's: the disturbances on each of the ways too
    s.add_argument("--unkept", action="store_true", help=argparse.SUPPRESS)      # Companion's: the phone's own location is in it
    s.add_argument("--no-plan", action="store_true", help="don't propose charging stops when your electric car's charge isn't enough")
    s = command("suggest", "suggest a stop on the way: charging, food or a cafe")
    s.add_argument("kind", choices=[k["id"] for k in json.loads(Path(__file__).with_name("suggest.json").read_text())])
    s.add_argument("start", metavar="FROM", help="as in maps route")
    s.add_argument("end", metavar="TO")
    via(s)
    s.add_argument("--mode", choices=valhalla.MODES)
    s.add_argument("--charge", type=percent, metavar="PERCENT", help="your electric car's charge at the start")
    s.add_argument("--around", type=minutes, metavar="MINUTES", help="how far from the start (default: about 2 hours, or halfway)")
    s = command("chargers", "charging points near a place or along a driving route")
    where = s.add_mutually_exclusive_group()
    where.add_argument("--near", type=point, help="LAT,LNG (default: the last map view)")
    where.add_argument("--route", nargs=2, metavar=("FROM", "TO"), help="along a route; FROM and TO as in maps route")
    via(s)
    s.add_argument("--power", type=power, help="minimum kW (default: any, or 50 along a route)")
    s.add_argument("--connector", choices=("ccs", "type2", "chademo"), default="")
    s.add_argument("--limit", type=limit, default=10, help="how many to list near a place")
    s.add_argument("--way", type=int, choices=(0, 1, 2), default=0, help=argparse.SUPPRESS)      # the window's: which of the route's
    s = command("traffic", "accidents, road works and closed roads near a place or on a driving route")
    where = s.add_mutually_exclusive_group()
    where.add_argument("--near", type=point, help="LAT,LNG (default: the last map view)")
    where.add_argument("--route", nargs=2, metavar=("FROM", "TO"), help="on a route; FROM and TO as in maps route")
    via(s)
    s.add_argument("--limit", type=limit, default=10, help="how many to list near a place")
    s.add_argument("--ways", action="store_true", help=argparse.SUPPRESS)      # the window's: those on each of the route's
    s = command("where", "this computer's location")
    s.add_argument("--window", action="store_true", help=argparse.SUPPRESS)     # what is missing as an answer, for its question
    s.add_argument("--lookup", choices=("yes", "no"), help=argparse.SUPPRESS)
    # South of the equator a place begins as an option does; with a space before it, argparse takes it for what it is
    a = ap.parse_args([" " + v if re.match(r"-\d", v) else v for v in sys.argv[1:]])

    try:
        if a.do == "search" and a.kind:
            found = services_of(a)
        elif a.do == "search":
            if not a.words or a.open:
                raise fetch.Error("--open needs --kind." if a.words else "Give something to search for: words or --kind.")
            at, zoom = (a.at, a.zoom) if a.at else last()
            found = photon.search(" ".join(a.words), at, zoom, a.limit, a.lang)
        elif a.do == "place":
            found = nominatim.lookup(a.id, a.lang)
        elif a.do == "here":
            found = nominatim.here(*a.point, a.zoom, a.lang)
        elif a.do == "route":
            fetch.keeps = not a.unkept
            all_of, mode = places(a.start, a.via, a.end, a.lang), a.mode or prefs.mode()
            found = charged({"mode": mode, "from": all_of[0], "to": all_of[-1], "stops": all_of[1:-1],
                             "routes": valhalla.route([(p["lat"], p["lng"]) for p in all_of], mode, a.hold)}, a.charge)
            if a.hold and not all_of[1:-1]:
                found["held"] = holdway.which(found["routes"], a.hold)
            found = found if a.no_plan else planned(found, all_of)
            if a.traffic and mode == "car":
                import traffic as known
                found["traffic"] = known.along(found["routes"])
        elif a.do == "chargers":
            found = chargers(a)
        elif a.do == "traffic":
            found = traffic(a)
        elif a.do == "suggest":
            found = suggested(a)
        elif a.do == "where":
            found = locate(a)
        else:
            found = geolink.read(a.uri)
    except fetch.Error as e:
        print(e, file=sys.stderr)
        return 1
    if a.json or a.do == "link":
        print(json.dumps(found, ensure_ascii=False))
    elif a.do == "search" and a.kind:
        tell_services(found)
    elif a.do == "route":
        tell_route(found)
    elif a.do == "chargers":
        tell_chargers(found)
    elif a.do == "traffic":
        tell_traffic(found)
    elif a.do == "suggest":
        tell_suggested(found)
    elif a.do == "where":
        tell_where(found)
    elif not found:
        print("Nothing found.", file=sys.stderr)
    else:
        for p in found if isinstance(found, list) else [found]:
            tell(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
