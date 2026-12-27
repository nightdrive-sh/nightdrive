"""The files of Maps' own the page's Maps view uses as they are (#6020), served under maps/: the map (plugins/maps/app/web:
MapLibre, the style and colours, the marks), OpenStreetMap's words (lib/osmwords.json), the kinds of service (lib/kinds.json) and of a suggested stop (lib/suggest.json), and the time zones' cities, which
the desktop reads from the system (lib/zone.py), as JSON. They are ES modules already, so unlike shared/'s (sharedjs.py)
nothing is changed in them.

The map is 1.5 MB: the page imports it as Maps opens (web/maps.js), and the app's copy has it only while the computer has
Maps on (available), so a phone without it fetches nothing.
"""
import json
import os
import re

import sharedjs

MAPS = os.path.join(sharedjs.REPO, "plugins/maps")
WEB = os.path.join(MAPS, "app/web")
ZONES = "/usr/share/zoneinfo/zone.tab"
# The installed plugins that are on, a line each (state.py PLUGINS)
PLUGINS = os.path.expanduser("~/.cache/nightdrive/plugins")
FILES = {
    **{f"maps/{n}": os.path.join(WEB, n) for n in (
        "map.js", "map.css", "chargers.js", "gather.js", "here.js", "ink.js", "marks.js", "palette.js", "route.js", "services.js",
        "style.js", "traffic.js", "vendor/maplibre-gl.mjs", "vendor/maplibre-gl-worker.mjs", "vendor/LICENSE.txt")},
    "maps/osmwords.json": os.path.join(MAPS, "lib/osmwords.json"),
    "maps/kinds.json": os.path.join(MAPS, "lib/kinds.json"),
    "maps/suggest.json": os.path.join(MAPS, "lib/suggest.json"),
    "maps/zones.json": ZONES,
}


def on():
    try:
        with open(PLUGINS) as f:
            return "maps" in f.read().split()
    except OSError:
        return False


def available():
    """{name: path} of what the app's copy keeps: nothing without Maps"""
    return {n: p for n, p in FILES.items() if os.path.isfile(p)} if on() else {}


def _degrees(text):
    """+6010 or +0245800: degrees and minutes, the seconds left out (as lib/zone.py)"""
    digits = text[1:]
    cut = len(digits) - (4 if len(digits) > 5 else 2)
    return round((-1 if text[0] == "-" else 1) * (int(digits[:cut]) + int(digits[cut:cut + 2]) / 60), 4)


def zones(text):
    """zone.tab as {country: [[zone, lat, lng]]}"""
    out = {}
    for m in re.finditer(r"^([A-Z]{2})\t([+-]\d+)([+-]\d+)\t([^\t\n]+)", text, re.M):
        out.setdefault(m[1].lower(), []).append([m[4], _degrees(m[2]), _degrees(m[3])])
    return out


def served(name):
    """The bytes the page gets for one of them, or None when there is no such file"""
    try:
        with open(FILES[name], "rb") as f:
            data = f.read()
    except (KeyError, OSError):
        return None
    return json.dumps(zones(data.decode()), separators=(",", ":")).encode() if name == "maps/zones.json" else data
