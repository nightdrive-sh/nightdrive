#!/usr/bin/env python3
"""Maps' search and places: for the window (app/Lookup.qml) and `maps search` (bin/maps), as JSON or as lines to read."""
import argparse
import json
import math
import os
import sys
from pathlib import Path

import fetch
import geolink
import nominatim
import photon


def point(text):
    try:
        lat, lng = (float(v) for v in text.split(","))
    except ValueError:
        lat = math.nan
    if not (abs(lat) <= 90 and abs(lng) <= 180):
        raise argparse.ArgumentTypeError(f"not a place on the map: {text} (60.17,24.94)")
    return lat, lng


def limit(text):
    if not text.isdecimal() or not 1 <= int(text) <= 20:
        raise argparse.ArgumentTypeError("1 to 20")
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
    print(f"{p['name']}  ({p['kind']}{', ' + p['brief'] if p['brief'] else ''})  {where}")


def main():
    language = (os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or "").split("_")[0]
    ap = argparse.ArgumentParser(prog="maps", allow_abbrev=False)
    sub = ap.add_subparsers(dest="do", required=True)

    def command(name, words):
        s = sub.add_parser(name, help=words, allow_abbrev=False)
        s.add_argument("--json", action="store_true")
        s.add_argument("--lang", default=language if language.isalpha() and len(language) in (2, 3) else "")
        return s
    s = command("search", "places and addresses by their name")
    s.add_argument("words", nargs="+")
    s.add_argument("--at", type=point, help="LAT,LNG: those near it first (default: where Maps was left)")
    s.add_argument("--zoom", type=float)
    s.add_argument("--limit", type=limit, default=8)
    s = command("place", "all of one, by its id in OpenStreetMap (N1378007268)")
    s.add_argument("id")
    s = command("here", "what is at a point")
    s.add_argument("point", type=point)
    s.add_argument("--zoom", type=float, default=18)
    s = command("link", "a geo: link read")
    s.add_argument("uri")
    a = ap.parse_args()

    try:
        if a.do == "search":
            at, zoom = (a.at, a.zoom) if a.at else last()
            found = photon.search(" ".join(a.words), at, zoom, a.limit, a.lang)
        elif a.do == "place":
            found = nominatim.lookup(a.id, a.lang)
        elif a.do == "here":
            found = nominatim.here(*a.point, a.zoom, a.lang)
        else:
            found = geolink.read(a.uri)
    except fetch.Error as e:
        print(e, file=sys.stderr)
        return 1
    if a.json or a.do == "link":
        print(json.dumps(found, ensure_ascii=False))
    elif not found:
        print("Nothing found.", file=sys.stderr)
    else:
        for p in found if isinstance(found, list) else [found]:
            tell(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
