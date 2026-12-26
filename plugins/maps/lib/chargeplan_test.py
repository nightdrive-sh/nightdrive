#!/usr/bin/env python3
"""Where to charge on a route the charge doesn't last (#6035): chargeplan.py on a made-up straight road, against every chain there
is, with chargers that are broken, of another plug or on the wrong side of the road, and as `maps route` and Claude's tool tell it."""
import itertools
import json
import os
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import areas  # noqa: E402
import car as cars  # noqa: E402
import charge_service  # noqa: E402
import chargeplan  # noqa: E402
import chargers  # noqa: E402
import route_service  # noqa: E402

FROM, TO = (",".join(map(str, p)) for p in (route_service.FROM, route_service.TO))
KM = 1 / 110.574        # degrees of latitude: the road goes straight north, inside Finland
START = 61.0
SOURCES = [{"id": "fintraffic", "area": areas.FINLAND}]
CAR = {"name": "Test car", "usable": 100, "use": 20, "plug": "ccs", "dc": 200, "ac": 11}       # 0.2 % a kilometre, at 90 km/h


def mine(**more):
    return cars.read({"car": {**CAR, **more.pop("car", {})}, "carStart": 80, **more})


def spot(km, aside=0.0):
    return {"lat": START + km * KM, "lng": 26.0 + aside}


def site(name, km, kw, plug="ccs", points=2):
    return {**spot(km, 0.0002), "source": "fintraffic", "stations": [{"name": name, "operator": "", "website": "", "phone": "", "street": "", "postcode": "", "city": "", "hours": "",
                                              **spot(km, 0.0002), "points": [[f"{name}-{i}", [[plug, kw, []]]] for i in range(points)]}]}


def way(places, slow=()):
    """valhalla.route's for the straight road, in steps of 5 km at 90 km/h. slow: { a site's name: kilometres it adds }, half on
    coming to it and half on leaving"""
    line, steps, parts = [], [], []
    for a, b in zip(places, places[1:]):
        far = abs(b[0] - a[0]) / KM
        more = sum(km / 2 for lat, km in slow if lat in (a[0], b[0]))
        parts.append({"metres": round((far + more) * 1000), "seconds": round((far + more) * 40), "step": len(steps), "point": len(line)})
        many = max(1, round(far / 5))
        for i in range(many):
            metres = round((far + more) * 1000 / many)
            steps.append({"metres": metres, "drive": metres, "seconds": round(metres / 25)})
        line += [[a[1] + (b[1] - a[1]) * i / many, a[0] + (b[0] - a[0]) * i / many] for i in range(many + 1)]
    return {"metres": sum(p["metres"] for p in parts), "seconds": sum(p["seconds"] for p in parts), "line": line, "steps": steps, "parts": parts}


class Plan(unittest.TestCase):
    def plan(self, places, sites, car=None, states=None, slow=None, fails=None):
        """fails: by which call of the route service, what it raises"""
        self.routed = []

        def route(points, *_):
            self.routed.append(points)
            if len(self.routed) in (fails or {}):
                raise fails[len(self.routed)]
            return [way(points, [(s["lat"], (slow or {})[s["stations"][0]["name"]]) for s in sites if s["stations"][0]["name"] in (slow or {})])]
        every = {p[0]: ["f", 1] for s in sites for p in s["stations"][0]["points"]}
        with mock.patch.object(chargeplan.source, "known", lambda *_: {"sites": sites, "tariffs": {}, "states": {**every, **(states or {})}, "trouble": "", "failed": "", "sources": SOURCES}), \
                mock.patch.object(chargeplan.valhalla, "route", route):
            return chargeplan.plan(way([(p["lat"], p["lng"]) for p in places]), places, car or mine())

    def names(self, d):
        return [s["name"] for s in d["stops"]]

    def test_one_stop(self):
        d = self.plan([spot(0), spot(440)], [site("Early", 60, 200), site("Late", 320, 200), site("Slow", 325, 50)])
        self.assertEqual((self.names(d), d["trouble"]), (["Late"], ""))
        s, = d["stops"]
        self.assertEqual((s["arrive"], s["place"], s["old"], s["kw"]), (16, 1, False, 200))
        self.assertTrue(34 <= s["leave"] <= 36 and 10 <= d["end"] <= 12, (s["leave"], d["end"]))
        self.assertEqual(d["charging"], s["seconds"])
        self.assertAlmostEqual(d["seconds"], 440 * 40 + d["charging"], delta=60)
        self.assertEqual(len(self.routed), 1, "only the best chain is routed")

    def test_the_least_charges(self):
        sites = [site(f"At {km}", km, 200) for km in range(40, 440, 40)]
        low = self.plan([spot(0), spot(440)], sites)
        high = self.plan([spot(0), spot(440)], sites, mine(carLeastStop=40, carLeastEnd=60))
        self.assertTrue(all(s["arrive"] >= 10 for s in low["stops"]) and low["end"] >= 10)
        self.assertTrue(all(s["arrive"] >= 40 for s in high["stops"]) and high["end"] >= 60)
        self.assertGreater(high["charging"], low["charging"])

    def test_which_chargers_do(self):
        sites = [site("Broken", 320, 300), site("Other plug", 321, 300, "chademo"), site("Taken", 322, 150), site("AC", 319, 22, "type2")]
        states = {"Broken-0": ["x", 1], "Broken-1": ["x", 1], "Taken-0": ["t", 1], "Taken-1": ["t", 1]}
        d = self.plan([spot(0), spot(440)], sites, states=states)
        self.assertEqual([(s["name"], s["state"]) for s in d["stops"]], [("Taken", "taken")])
        d = self.plan([spot(0), spot(440)], sites, mine(car={"plug": "type2"}))
        self.assertEqual([(s["name"], s["kw"]) for s in d["stops"]], [("AC", 22)])
        self.assertGreater(d["charging"], 3600, "at the car's own 11 kW")

    def test_one_the_road_doesnt_lead_to(self):
        d = self.plan([spot(0), spot(440)], [site("Wrong side", 320, 200), site("Right side", 318, 190)], slow={"Wrong side": 30})
        self.assertEqual(self.names(d), ["Right side"])
        self.assertLessEqual(len(self.routed), chargeplan.CALLS)

    def test_none_that_gets_there(self):
        d = self.plan([spot(0), spot(440)], [site("Too far", 400, 200)])
        self.assertEqual((d["stops"], d["trouble"]), ([], "No charging points on the way get you there with the charge you want left."))
        self.assertEqual(self.routed, [])
        small = mine(car={"usable": 10})
        d = self.plan([spot(0), spot(440)], [site(str(km), km, 200) for km in range(20, 440, 10)], small)
        self.assertEqual(d["trouble"], "Charging on the way would take more stops than a route can have (8).")
        d = self.plan([{"lat": 60.2, "lng": 25.0}, {"lat": 59.3, "lng": 18.1}], [])
        self.assertEqual(d["trouble"], "The route is outside Finland from 74.4 km on, and charging points are known only there.")

    def test_there_and_back(self):
        places = [spot(0), spot(300), spot(0)]
        d = self.plan(places, [site("Halfway", 150, 200)], mine(carStart=50))
        self.assertEqual([(s["name"], s["place"]) for s in d["stops"]], [("Halfway", 1), ("Halfway", 3)], "by it both ways")
        self.assertEqual(len(self.routed[-1]), 5)

    def test_a_stop_again_on_the_way_back(self):
        charger = {**spot(150), "lng": 26.0002}
        d = self.plan([spot(0), charger, spot(350), spot(0)], [site("Only", 150, 200)], mine(carStart=50))
        self.assertEqual([(s["name"], s["place"], s["old"]) for s in d["stops"]], [("Only", 1, True), ("Only", 3, False)])
        d = self.plan([charger, spot(350), charger], [site("Only", 150, 200)], mine(carStart=50))
        self.assertEqual((d["stops"], bool(d["trouble"])), ([], True), "not beside itself where the route begins and ends")

    def test_when_the_route_service_says_no(self):
        sites, slow = [site("Wrong side", 320, 200), site("Right side", 318, 190)], {"Wrong side": 12}
        busy, refused = chargeplan.fetch.Error("Busy."), chargeplan.fetch.Refused("There is no road.")
        d = self.plan([spot(0), spot(440)], sites, slow=slow, fails={2: busy})
        self.assertEqual((self.names(d), d["trouble"]), (["Wrong side"], ""), "the one routed already")
        self.assertEqual(self.plan([spot(0), spot(440)], sites, fails={1: busy})["trouble"], "Busy.")
        self.assertEqual(self.names(self.plan([spot(0), spot(440)], sites, fails={1: refused})), ["Right side"], "without the one no road leads to")

    def test_it_doesnt_say_there_are_none_when_it_gave_up(self):
        far = {f"Far {km}": 160 for km in range(300, 335, 5)}
        d = self.plan([spot(0), spot(440)], [site(n, int(n[4:]), 200) for n in far], slow=far)
        self.assertEqual((d["stops"], len(self.routed)), ([], chargeplan.CALLS))
        self.assertIn("too far by road", d["trouble"])

    def test_a_stop_that_isnt_needed(self):
        d = self.plan([spot(0), {**spot(150), "lng": 26.0002}, spot(300)], [site("Mine", 150, 200)], mine(carStart=79, carLeastStop=50))
        self.assertEqual((d["stops"], d["trouble"], d["end"]), ([], "", 19), "it would be come to with less than wanted, for nothing")

    def test_a_stop_at_a_charger_already(self):
        places = [spot(0), {**spot(320), "lng": 26.0002}, spot(440)]
        d = self.plan(places, [site("Mine", 320, 200)])
        self.assertEqual([(s["name"], s["place"], s["old"]) for s in d["stops"]], [("Mine", 1, True)])
        self.assertEqual(len(self.routed[-1]), 3, "not twice in a row")

    def test_no_chain_is_quicker(self):
        """The search against every chain and every charge by whole tens, on small made-up roads"""
        dice = random.Random(6035)
        car = mine(car={"dc": 150})
        for _ in range(12):
            stops, at = [], 0
            for _ in range(4):
                at += dice.randint(10, 60)
                off = (dice.choice((0, 1)), dice.choice((0, 120)))
                stops.append({"kw": dice.choice((50, 100, 300)), "charge": at, "seconds": at * 180, "come": off, "away": off, "place": None})
            whole = (at + dice.randint(10, 60), (at + 60) * 180)
            found = chargeplan.fastest(stops, whole, car)
            tables = [cars.filling(car, s["kw"]) for s in stops]
            best = float("inf")
            for many in range(5):
                for chain in itertools.combinations(range(4), many):
                    for levels in itertools.product(range(20, 101, 10), repeat=many):
                        left, spent, had, away = 80, whole[1], 0, (0, 0)
                        for i, to in [*zip(chain, levels), (None, 0)]:
                            s = stops[i] if i is not None else {"charge": whole[0], "come": (0, 0)}
                            left -= s["charge"] - had + away[0] + s["come"][0]
                            if left < 10 or i is not None and to <= left:
                                break
                            if i is not None:
                                spent += away[1] + s["come"][1] + cars.SETTLE + tables[i][to] - tables[i][left]
                                left, had, away = to, s["charge"], s["away"]
                        else:
                            best = min(best, spent + away[1])
            self.assertEqual(found is None, best == float("inf"))
            if found:
                self.assertLessEqual(found[0], best + 1e-6)
                room = chargeplan.fastest(stops, whole, car, len(found[1]))
                self.assertAlmostEqual(room[0], found[0], msg="with just enough room the same")
                less = chargeplan.fastest(stops, whole, car, len(found[1]) - 1) if found[1] else None
                self.assertTrue(less is None or less[0] >= found[0] and len(less[1]) < len(found[1]))


class Told(unittest.TestCase):
    """The stand-ins' way is 2.65 km, a quarter of a battery of 2 kWh, and as long again for each stop"""
    def setUp(self):
        ways, self.routes = route_service.start(self)
        points, self.asked = charge_service.start(self)
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.settings = Path(home.name) / ".config/nightdrive/settings/maps.json"
        self.settings.parent.mkdir(parents=True)
        self.give(carStart=35)
        self.env = {"PATH": os.environ["PATH"], "HOME": home.name, "XDG_CACHE_HOME": home.name + "/cache", "LANG": "C.UTF-8", "no_proxy": "*",
                    "MAPS_VALHALLA": ways, "MAPS_AFIR": points, "MAPS_PHOTON": "http://127.0.0.1:9", "MAPS_NOMINATIM": "http://127.0.0.1:9"}

    def give(self, **more):
        self.settings.write_text(json.dumps({"car": {**CAR, "usable": 2, "dc": 50}, "carLeastStop": 5, **more}))

    def run_it(self, script, *args):
        r = subprocess.run([sys.executable, HERE / script, *args], env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_in_the_terminal(self):
        d = json.loads(self.run_it("cli.py", "route", "--json", FROM, TO))
        s, = d["plan"]["stops"]
        self.assertEqual((s["arrive"], s["place"], d["plan"]["trouble"]), (8, 1, ""))
        self.assertGreaterEqual(d["plan"]["end"], 10)
        said = self.run_it("cli.py", "route", FROM, TO)
        self.assertIn("  Charging: 1 stop, about 6 min; ", said)
        self.assertRegex(said, r"kW  8 → 3\d %, 6 min  60\.\d{5},24\.\d{5}")
        self.assertNotIn("Charging:", self.run_it("cli.py", "route", FROM, TO, "--no-plan"))
        self.assertNotIn("Charging:", self.run_it("cli.py", "route", FROM, TO, "--charge", "90"), "the charge lasts")
        self.asked.refuse = 503
        self.env["XDG_CACHE_HOME"] += "2"
        self.assertIn("  Charging: The charging data service returned an error (503).", self.run_it("cli.py", "route", FROM, TO))

    def test_to_claude(self):
        d = json.loads(self.run_it("claude.py", "route", "--", FROM, TO))
        self.assertEqual((d["charge_at_end"], d["car"]["least_at_charger"], d["car"]["least_on_arrival"]), (8, 5, 10))
        s, = d["charging"]["stops"]
        self.assertEqual((s["charge_on_coming"], s["minutes"], d["charging"]["minutes_at_stops"], d["charging"]["power_guessed"]), (8, 6, 6, False))
        self.assertTrue({"place", "name", "kw", "km", "charge_on_leaving", "free"} <= set(s))
        self.assertNotIn("charging", json.loads(self.run_it("claude.py", "route", "--charge", "90", "--", FROM, TO)))
        self.give(carStart=10)
        self.assertEqual(list(json.loads(self.run_it("claude.py", "route", "--", FROM, TO))["charging"]), ["trouble"])

    def test_the_windows(self):
        asked = {"places": [dict(zip(("lat", "lng"), p)) for p in (route_service.FROM, route_service.TO)], "way": 0, "values": json.loads(self.settings.read_text())}
        self.assertEqual(len(json.loads(self.run_it("chargeplan.py", json.dumps(asked)))["stops"]), 1)


if __name__ == "__main__":
    unittest.main()
