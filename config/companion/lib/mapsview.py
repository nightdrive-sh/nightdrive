"""The Maps view's own places (#6020, protocol.md › Maps): Home, Work and Favourites, read and changed through Maps' own command
(plugins/maps/lib/favourites.py), so the desktop's window, its rules and the Hub's sync see a change from the phone as
one made at the desk.

    GET  /api/maps                   {host, places, routes, settings}: the list as the window's sidebar has it, Home and Work first, and those
                                     of Maps' settings that hold on the page too (plugins/maps/lib/prefs.py). routes: those saved
                                     (plugins/maps/lib/savedroutes.py), null when they can't be read
    GET  /api/maps/traffic?box=W,S,E,N[&seen=STAMP]      the traffic's disturbances for the map (plugins/maps/lib/traffic.py's layer, #6064) and their `stamp`;
                                     only {same: true} when that is the one seen, as the page asks every other minute.
                                     The box is in the query as the recorded demo answers any by the path alone (demosnap.py)
    POST /api/maps/save {place}      a new one, or {key, name …, was, whole} changes one
    POST /api/maps/remove {key}
    POST /api/maps/address {which, lat, lng, address, move}      Home's or Work's
    POST /api/maps/noaddress {which}
    POST /api/maps/back {undo}       an address given or taken undone
    POST /api/maps/route, saveroute, removeroute      a route's ways, and the saved ones (mapsroute.py)
    POST /api/maps/suggest, chargeplan, chargeswap      a stop suggested on it, and where to charge (mapssuggest.py)
                                     → {ok, places, saved | removed | undo}; 400 with why when it is refused

Each POST has op, an id of the page's own for the change. The phone may lose the connection after the change was done and
before it hears so: the same op again gets the same answer, and isn't done twice.

The map, the search and a place's details aren't the computer's: the page gets those from the map services itself
(web/mapsnet.js), so they work with the computer off. The disturbances are, as each country's come from a source of its own, in a shape of its own:
the computer knows them, and the page only what lib/traffic.py makes of them. The places go to nobody else: not to the Hub's copies
(snapshot.py), a log or Claude.
"""
import hashlib
import json
import os
import re
import socket
import subprocess
import threading
from collections import OrderedDict
from pathlib import Path

import mapsroute
import mapssuggest

REPO = Path(__file__).resolve().parents[3]
COMMAND = REPO / "plugins/maps/lib/favourites.py"
ROUTES = REPO / "plugins/maps/lib/savedroutes.py"
WAYS = REPO / "plugins/maps/lib/cli.py"
SETTINGS = REPO / "plugins/maps/lib/prefs.py"
TRAFFIC = REPO / "plugins/maps/lib/traffic.py"
STOPS = {what: REPO / "plugins/maps/lib" / file for what, file in mapssuggest.COMMANDS.items()}
BOX = re.compile(r"-?\d{1,3}(\.\d{1,6})?(,-?\d{1,3}(\.\d{1,6})?){3}")
KEPT = 200              # changes whose answers are remembered
TIMEOUT = 40            # s: `places` alone has 30 there
WHICH = ("home", "work")


class Refused(Exception):
    """Can't be done, said for the user"""


class Failed(Exception):
    """Didn't work this time: the page keeps the change and tries again"""


def run(*args, given=None, command=COMMAND):
    try:
        done = subprocess.run(["python3", str(command), *args], capture_output=True, text=True, timeout=TIMEOUT,
                              input=None if given is None else json.dumps(given), stdin=subprocess.DEVNULL if given is None else None)
    except (OSError, subprocess.SubprocessError) as e:
        raise Failed("Maps didn't answer") from e
    if done.returncode == 1 and "Traceback" not in done.stderr:
        raise Refused((done.stderr.strip().splitlines() or ["It didn't work"])[-1])
    try:
        return json.loads(done.stdout)
    except ValueError:
        raise Failed("Maps didn't answer") from None


def asked(what, body):
    """A change's (arguments, input) for the command, or None when it isn't one"""
    if what == "save":
        return ["save"], body
    if what == "back":
        return (["back"], body["undo"]) if isinstance(body.get("undo"), dict) else None
    if what == "remove":
        key = body.get("key")
        return (["remove", key], None) if isinstance(key, str) and len(key) == 16 and key.isalnum() else None
    if what in ("address", "noaddress") and body.get("which") in WHICH:
        return [what, body["which"]], {k: v for k, v in body.items() if k != "which"} if what == "address" else None
    return None


def host():
    return socket.gethostname().split(".")[0]


class Computer:
    def __init__(self):
        self.done = OrderedDict()       # op → its answer, without the places
        self.lock = threading.Lock()    # one change at a time: one sent again waits for the first

    def places(self):
        return run("list", "--json")

    def routes(self):
        """The saved ones as the window has them, or None: the page then has those it had"""
        try:
            return run("list", "--json", command=ROUTES)
        except (Refused, Failed):
            return None

    def settings(self):
        """{power, plug, car, imperial}, or None when they can't be read: the page then has those it had"""
        try:
            return run(command=SETTINGS)
        except (Refused, Failed):
            return None

    def traffic(self, box):
        """{items, sources, kinds, covers}"""
        return run("layer", box, command=TRAFFIC)

    def change(self, args, given):
        return run(*args, given=given)

    def ways(self, args):
        """A route's, as cli.py tells them"""
        return run(*args, command=WAYS)

    def stops(self, what, given):
        """A stop's, as suggest.py, chargeplan.py or chargeswap.py tells it"""
        return run(json.dumps(given), command=STOPS[what])

    def keep(self, args, given):
        """A saved route saved or removed: {saved | removed, all}"""
        return run(*args, given=given, command=ROUTES)

    def stamp(self):
        """Changes when the places or settings may have: the page then asks for them again. Three stats, as a look at the state is often"""
        data = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
        out = []
        for path in (os.path.join(data, "nightdrive/maps"), *map(os.path.expanduser, ("~/.config/nightdrive/places.json", "~/.config/nightdrive/settings/maps.json"))):
            try:
                out.append(str(os.stat(path).st_mtime_ns))
            except OSError:
                out.append("")
        return "-".join(out)

    def get(self, parts, query=None):
        """(code, body); `query` as parse_qs gives it"""
        box, seen = ((query or {}).get(k, [""])[0] for k in ("box", "seen"))
        on_traffic = parts == ["traffic"] and BOX.fullmatch(box)
        if parts and not on_traffic:
            return 404, {"error": "No such page"}
        if not COMMAND.is_file():
            return 404, {"error": "This computer has no Maps"}
        try:
            if on_traffic:
                got = self.traffic(box)
                # When it was read isn't in it, which each turn changes
                told = [got["items"], [{k: v for k, v in s.items() if k != "read"} for s in got["sources"]], got["kinds"]]
                stamp = hashlib.sha256(json.dumps(told).encode()).hexdigest()[:16]
                return 200, {"same": True} if seen == stamp else {**got, "stamp": stamp}
            return 200, {"host": host(), "places": self.places(), "routes": self.routes(), "settings": self.settings()}
        except (Refused, Failed) as e:
            return 502, {"error": str(e)}

    def on_route(self, what, body):
        """(code, body) of a request of mapsroute.py's. Not under the lock: a long way takes its time, and the saved ones have their own"""
        args = mapsroute.asked(body) if what == "route" else mapsroute.kept(what, body)
        if not args:
            return 400, {"error": "No such request"}
        try:
            if what == "route":
                return 200, mapsroute.told(self.ways(args))
            got = self.keep(*args)
            return 200, {"ok": True, "routes": got.pop("all"), **got}
        except Refused as e:
            return 400, {"error": str(e)}
        except Failed as e:
            return 502, {"error": str(e)}

    def on_stop(self, what, body):
        """(code, body) of a request of mapssuggest.py's. Not under the lock either"""
        given = mapssuggest.asked(what, body)
        if not given:
            return 400, {"error": "No such request"}
        try:
            return 200, self.stops(what, given)
        except Refused as e:
            return 400, {"error": str(e)}
        except Failed as e:
            return 502, {"error": str(e)}

    def post(self, parts, body):
        """(code, body)"""
        if len(parts) == 1 and parts[0] in mapssuggest.COMMANDS and isinstance(body, dict):
            return self.on_stop(parts[0], body) if COMMAND.is_file() else (404, {"error": "This computer has no Maps"})
        if parts in (["route"], ["saveroute"], ["removeroute"]) and isinstance(body, dict):
            return self.on_route(parts[0], body) if COMMAND.is_file() else (404, {"error": "This computer has no Maps"})
        op = body.pop("op", None) if isinstance(body, dict) else None
        what = asked(parts[0], body) if len(parts) == 1 and isinstance(body, dict) else None
        if not what:
            return 400, {"error": "No such request"}
        if not COMMAND.is_file():
            return 404, {"error": "This computer has no Maps"}
        try:
            with self.lock:
                if isinstance(op, str) and op in self.done:
                    return 200, {"ok": True, "places": self.places(), **self.done[op]}
                got = self.change(*what)
                places = got.pop("all")
                if isinstance(op, str) and len(op) <= 64:
                    self.done[op] = got
                    while len(self.done) > KEPT:
                        self.done.popitem(last=False)
        except Refused as e:
            return 400, {"error": str(e)}
        except Failed as e:
            return 502, {"error": str(e)}
        return 200, {"ok": True, "places": places, **got}
