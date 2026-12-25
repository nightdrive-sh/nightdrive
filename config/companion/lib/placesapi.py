"""The user's places and their phone (#5790; protocol.md › Places): the app watches a circle around each place with a
centre (region monitoring, off until the user turns it on) and says only that the phone came or went, never where it
is. The one position it sends is a place's centre, when the user presses "Set to where I am now".

  GET  /api/places          the places and their circles, and where this computer's file is on the Hub
  POST /api/places/watch    {device, name, places: [{place, here}]}         what the phone watches; none: nothing
  POST /api/places/event    {device, place, event, made, left?}             it came (arrive) or went (leave)
  POST /api/places/centre   {place, lat, lon, radius?} or {place, centre: null}

Each is a `places` command (config/hypr/scripts/places), in a process of its own, as its state and lock are shared with
the computer's own checks and its signals go to the desktop's bus. A request it refuses is a 400 with why, an event of a
place that isn't watched (removed, its circle taken off) a 404: the app asks for the list again.
"""
import json
import os
import subprocess

HERE = os.path.dirname(os.path.realpath(__file__))
PLACES = os.path.realpath(os.path.join(HERE, "../../hypr/scripts/places"))
TIMEOUT = 15        # seconds: it waits for a check's lock, never for the network


def run(args, given=None):
    """places with args, given as JSON on its stdin → (exit code, stdout, stderr). The tests put their own in place."""
    p = subprocess.run([PLACES, *args], input=json.dumps(given or {}), capture_output=True, text=True, timeout=TIMEOUT)
    return p.returncode, p.stdout, p.stderr


def number(v):
    """One float() takes: JSON's integers may be of any length. `places` says which are a position."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and -1e9 < v < 1e9


class Places:
    def __init__(self, run=run):
        self.run = run

    def _do(self, args, given=None):
        try:
            code, out, err = self.run(args, given)
            if code == 0:
                return 200, json.loads(out)
        except (OSError, subprocess.SubprocessError, ValueError) as e:
            return 500, {"error": f"places: {e}"}
        why = err.strip().splitlines()[-1] if err.strip() else "places failed"
        # 1 is a request it can't do (PlaceError), in a line; anything else is its own failure (3, a traceback's 1),
        # which the app tries again
        if code != 1 or why == "places failed" or "Traceback" in err:
            return 500, {"error": why}
        return 404 if why.startswith(("No location called", "No place called")) else 400, {"error": why}

    def get(self):
        return self._do(["phone", "list"])

    def post(self, parts, body):
        body = body if isinstance(body, dict) else {}
        if parts in (["watch"], ["event"]):
            code, answer = self._do(["phone", parts[0]], body)
            return code, {"ok": True, **answer} if code == 200 else answer
        if parts != ["centre"]:
            return 404, {"error": "No such request"}
        name, lat, lon, radius = (body.get(k) for k in ("place", "lat", "lon", "radius"))
        if not isinstance(name, str) or not name.strip() or name.strip().startswith("-"):
            return 400, {"error": "place: its name"}
        if "centre" in body and body["centre"] is None:
            args = ["none"]
        elif number(lat) and number(lon) and (radius is None or number(radius)):
            args = [repr(float(v)) for v in (lat, lon, radius) if v is not None]
        else:
            return 400, {"error": "lat, lon and radius: numbers"}
        code, answer = self._do(["centre", name, *args, "--json"])
        if isinstance(answer.get("centre"), dict):      # its address (Maps') is no matter of the phone's
            answer["centre"] = {k: v for k, v in answer["centre"].items() if k != "address"}
        return code, {"ok": True, **answer} if code == 200 else answer


class Demo(Places):
    """The demo's (and the app's simulator test's): two places of its own, kept in memory, every request said on
    stdout, which the test reads."""

    def __init__(self):
        super().__init__(run=self._run)
        self.places = {"home": {"lat": 60.1699, "lon": 24.9384, "radius": 150}, "work": None}

    def _run(self, args, given=None):
        print("companion: places: " + " ".join(args) + (" " + json.dumps(given, sort_keys=True) if given else ""), flush=True)
        if args[0] == "centre":
            created = args[1] not in self.places
            self.places[args[1]] = None if args[2] == "none" else dict(zip(("lat", "lon", "radius"), [
                *map(float, args[2:-1]), 150]))
            return 0, json.dumps({"place": args[1], "centre": self.places[args[1]], "created": created}), ""
        if args[1] == "list":
            return 0, json.dumps({"host": "demo", "hub": None, "places": [
                {"place": n, "centre": c} for n, c in self.places.items()]}), ""
        if args[1] == "event":
            if not self.places.get(given.get("place")):
                return 1, "", f"No place called {given.get('place')!r} with a circle to watch"
            return 0, json.dumps({"place": given["place"], "event": given.get("event"), "told": True}), ""
        return 0, json.dumps({"watching": [p.get("place") for p in given.get("places") or []]}), ""
