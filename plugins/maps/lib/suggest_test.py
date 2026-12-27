#!/usr/bin/env python3
"""A stop suggested on the way (suggest.py, waytiles.py, #6062), on made-up ways straight north from Helsinki's middle, against
stand-ins for the map's tiles, Nominatim and the route service: which place is proposed, what is asked and how much of it, and the
terminal's and Claude's words."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import charge_service  # noqa: E402
import fetch  # noqa: E402
import nominatim  # noqa: E402
import route_service  # noqa: E402
import services  # noqa: E402
import suggest  # noqa: E402
import tile_service  # noqa: E402

LAT, LNG = tile_service.MIDDLE
SPEED = 25              # m/s
NOON = datetime(2026, 9, 9, 12, tzinfo=ZoneInfo("Europe/Helsinki")).timestamp()       # a Wednesday
OPEN = {"opening_hours": "24/7"}


def north(metres):
    return LAT + metres / 110574        # as chargers.py measures


def way(km):
    """Straight north, a step for each kilometre"""
    line = [[LNG, north(m)] for m in range(0, km * 1000 + 1, 100)]
    steps = [{"metres": 1000, "seconds": 1000 / SPEED, "drive": 1000} for _ in range(km)]
    return {"line": line, "steps": steps, "parts": [{"step": 0, "point": 0, "metres": km * 1000, "seconds": km * 1000 / SPEED}], "metres": km * 1000, "seconds": km * 1000 / SPEED}


class Suggest(unittest.TestCase):
    def setUp(self):
        base, self.asked = tile_service.start(self)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.env = {"PATH": os.environ["PATH"], "HOME": tmp.name, "XDG_CACHE_HOME": tmp.name + "/cache", "LANG": "C.UTF-8", "no_proxy": "*", "MAPS_TILES": base, "MAPS_NOMINATIM": base}
        self.routed, self.detours = [], {}

        def route(points, mode="car", hold=None):
            self.routed.append(points[1:-1])
            if self.busy:
                raise fetch.Error("The route service is busy.")
            more = next((v for k, v in self.detours.items() if any(abs(p[0] - north(k)) < 1e-3 for p in points[1:-1])), 60)
            return [{**self.way, "seconds": self.way["seconds"] + more}]
        self.busy = False
        for patch in (mock.patch.dict(os.environ, self.env, clear=True), mock.patch.object(services, "TILES", base), mock.patch.object(nominatim, "BASE", base),
                      mock.patch.object(nominatim, "GAP", 0), mock.patch.object(suggest.valhalla, "route", route)):
            patch.start()
            self.addCleanup(patch.stop)

    def trip(self, km, charges=(), mode="car", now=NOON):
        self.way = way(km)
        return suggest.Trip(self.way, [{"lat": LAT, "lng": LNG}, {"lat": north(km * 1000), "lng": LNG}], mode, list(charges), now)

    def places(self, *rows, towns=None):
        """Restaurants, (name, km on the way, metres aside, its tags), each in a town of its own"""
        self.asked.places = [(f"N{i}", "restaurant", name, km * 111320 / 110.574, aside, tags) for i, (name, km, aside, tags) in enumerate(rows, 1)]
        self.asked.towns = [("town", f"T{km}", km * 111320 / 110.574, 0) for _, km, *_ in rows] if towns is None else towns

    def paths(self, start):
        return [p for p, *_ in self.asked if p.startswith(start)]

    def names(self, d):
        return [p["name"] for p in [d["place"], *d["others"]] if p]

    def test_a_good_place_a_sensible_part_of_the_way_on(self):
        self.places(("At the start", 5, 100, OPEN), ("Shut", 178, 100, {"opening_hours": "Mo-Su off"}), ("Good", 185, 100, OPEN), ("Hours unknown", 181, 100, {}),
                    ("Aside", 180, 2000, OPEN), ("Far on", 380, 100, OPEN), ("At the end", 497, 100, OPEN))
        d = suggest.suggest(self.trip(500), "food")
        p = d["place"]
        self.assertEqual((p["name"], p["more"], p["rough"], p["open"], p["leg"], p["charge"], d["trouble"]), ("Good", 60, False, True, 0, None, ""))
        self.assertAlmostEqual(p["metres"], 185000, delta=500)
        self.assertAlmostEqual(p["at"], 185000 / SPEED, delta=30)
        self.assertFalse({"Shut", "At the start", "At the end"} & set(self.names(d)))
        self.assertEqual(self.names(d)[1], "Hours unknown")
        self.assertIsNone(d["others"][0]["open"])
        self.assertTrue(d["others"][0]["rough"], "only the one proposed is routed")
        self.assertEqual(len(self.routed), 1)
        self.assertLessEqual(len(self.paths("/new/14/")), 60, "not the whole way's tiles")
        self.assertLessEqual(len(self.paths("/lookup")), 1)

    def test_earlier_and_later(self):
        self.places(("One", 130, 100, OPEN), ("Two", 180, 100, OPEN), ("Three", 235, 100, OPEN))
        trip = self.trip(500)
        at = suggest.suggest(trip, "food")["place"]
        self.assertEqual(at["name"], "Two")
        self.assertEqual(self.names(suggest.suggest(trip, "food", at=at["at"] - 1800, before=at["at"] - 600)), ["One"])
        self.assertEqual(self.names(suggest.suggest(trip, "food", at=at["at"] + 1800, after=at["at"] + 600)), ["Three"])
        self.assertEqual(suggest.suggest(trip, "food", before=4000)["trouble"], "No restaurants found earlier on the route.")

    def test_open_when_one_gets_there(self):
        # From noon some two hours on
        self.places(("Lunch only", 180, 100, {"opening_hours": "Mo-Su 11:00-13:00"}), ("Closes soon", 181, 100, {"opening_hours": "Mo-Su 08:00-14:10"}), ("Evenings", 185, 100, {"opening_hours": "Mo-Su 14:00-22:00"}))
        d = suggest.suggest(self.trip(500), "food")
        self.assertEqual((self.names(d), d["place"]["until"]), (["Evenings"], "22:00"))
        # An hour of charging before it counts
        early = suggest.suggest(self.trip(500, [{"lat": north(60000), "lng": LNG, "name": "C", "at": 2400, "metres": 60000, "seconds": 9 * 3600, "place": None}]), "food")
        self.assertEqual((early["place"], early["trouble"]), (None, "The restaurants found near the route are closed when you would get there."))

    def test_beside_the_charger_it_is_no_stop_more(self):
        self.places(("Good", 180, 100, OPEN), ("By the charger", 200, 160, OPEN), ("Too far to walk", 200, 900, OPEN))
        charge = {"lat": north(200000), "lng": LNG, "name": "Charger", "at": 8000, "metres": 200000, "seconds": 1500, "place": 3}
        d = suggest.suggest(self.trip(500, [charge]), "food")
        p = d["place"]
        self.assertEqual((p["name"], p["more"], p["charge"]["name"], p["charge"]["seconds"], p["charge"]["place"], p["charge"]["metres"]), ("By the charger", 0, "Charger", 1500, 3, 190))
        self.assertEqual((self.names(d)[1], self.routed), ("Good", []), "nothing to route")

    def test_beside_a_charger_that_is_on_the_route(self):
        self.places(("In its yard", 100, 40, OPEN))
        trip = self.trip(200, [{"lat": north(100000), "lng": LNG, "name": "Charger", "at": 4000, "metres": 100000, "seconds": 1500, "place": 1}])
        trip.places.insert(1, {"lat": north(100000), "lng": LNG})
        self.assertEqual(suggest.suggest(trip, "food")["place"]["name"], "In its yard")

    def test_the_rest_of_the_chargers_town(self):
        self.places(("In town", 10.7, 100, OPEN), ("Too", 10.9, 100, OPEN))
        d = suggest.suggest(self.trip(20, [{"lat": north(10000), "lng": LNG, "name": "Charger", "at": 400, "metres": 10000, "seconds": 1500, "place": None}]), "food")
        self.assertEqual((d["place"]["name"], d["place"]["charge"]), ("In town", None))

    def test_the_charger_far_on_before_a_long_way_round(self):
        self.places(("Over the river", 180, 100, OPEN), ("By the charger", 400, 300, {}))
        self.detours = {180000: 1500}
        d = suggest.suggest(self.trip(500, [{"lat": north(400000), "lng": LNG, "name": "Charger", "at": 16000, "metres": 400000, "seconds": 1500, "place": None}]), "food")
        self.assertEqual(self.names(d), ["By the charger", "Over the river"])

    def test_one_far_from_the_time_wanted_among_many_junctions(self):
        self.places(("Lonely", 245, 100, OPEN), towns=[("village", f"V{k}", k * 111320 / 110.574, 0) for k in range(100, 260, 4)] + [("town", "T", 245 * 111320 / 110.574, 0)])
        self.assertEqual(self.names(suggest.suggest(self.trip(500), "food")), ["Lonely"])
        self.assertLessEqual(len(self.paths("/new/14/")), 160)

    def test_the_open_ones_behind_many_closed(self):
        shut = {"opening_hours": "Mo-Su off"}
        self.places(*[(f"Shut {i}", 6, 20 + i, shut) for i in range(30)], *[(f"Open {i}", 6, 400 + 40 * i, OPEN) for i in range(3)])
        self.assertEqual(suggest.suggest(self.trip(12), "food")["place"]["name"], "Open 0")

    def test_one_big_town_leaves_the_next_their_turn(self):
        towns = [("town", "T", 180000 * 111320 / 110574, 0)] + [("village", f"V{k}", k * 111320 / 110.574, 0) for k in range(156, 204, 6)]
        for tags in (OPEN, {"opening_hours": "Mo-Su off"}):
            self.places(*[(f"Town {i}", 180, 1000 + 5 * i, tags) for i in range(90)], ("Roadside", 192, 100, OPEN), towns=towns)
            with tempfile.TemporaryDirectory() as cache, mock.patch.dict(os.environ, {"XDG_CACHE_HOME": cache}):
                d = suggest.suggest(self.trip(500), "food")
            self.assertEqual(d["place"] and d["place"]["name"], "Roadside", tags)

    def test_the_clock_over_a_change_of_it(self):
        late = datetime(2026, 10, 24, 23, tzinfo=ZoneInfo("Europe/Helsinki")).timestamp()
        self.assertEqual(self.trip(500, now=late).clock({"lat": LAT, "lng": LNG}, "fi", 8 * 3600).hour, 6)

    def test_a_charger_not_routed_yet_tells_its_charge_too(self):
        trip = self.trip(200)
        mine = suggest.cars.read({"car": {"usable": 60, "use": 18, "plug": "ccs", "dc": 150, "ac": 11}, "carStart": 80})
        row = {"kw": 150, "leg": 0, "metres": 100000, "at": 4000}
        self.assertEqual([suggest._thought(trip, row, mine)[k] for k in ("had", "to")], [50, 80])
        self.assertIsNone(suggest._thought(trip, {**row, "metres": 200000}, {**mine, "start": 20}))

    def test_a_long_way_round_gives_way(self):
        self.places(("Over the river", 180, 100, OPEN), ("Beside it", 180.3, 100, OPEN), ("Next", 188, 150, OPEN))
        self.detours = {180000: 1500, 180300: 1500}
        d = suggest.suggest(self.trip(500), "food")
        self.assertEqual((d["place"]["name"], d["place"]["more"], len(self.routed)), ("Next", 60, 2))

    def test_when_a_service_fails(self):
        self.places(("Good", 180, 100, OPEN))
        self.busy = True
        p = suggest.suggest(self.trip(500), "food")["place"]
        self.assertEqual((p["name"], p["rough"]), ("Good", True), "as thought, and said so")
        fetch_all = Path(self.env["XDG_CACHE_HOME"])
        for f in fetch_all.rglob("*.json"):
            f.unlink()
        self.asked.refuse = ("/lookup",)
        d = suggest.suggest(self.trip(500), "food")
        self.assertEqual((d["place"]["name"], d["place"]["open"]), ("Good", None))
        self.assertIn("503", d["trouble"])
        for f in fetch_all.rglob("*.json"):
            f.unlink()
        self.asked.refuse = ("/new",)
        with self.assertRaisesRegex(fetch.Error, "503"):        # not that there are none
            suggest.suggest(self.trip(500), "food")

    def test_none(self):
        self.places(towns=[("village", "V", 180000, 0)])
        d = suggest.suggest(self.trip(500), "cafe")
        self.assertEqual((d["place"], d["others"], d["trouble"]), (None, [], "No cafes found near the route."))
        self.assertLessEqual(len(self.paths("/new/14/")), 40)
        with self.assertRaisesRegex(fetch.Error, "by car"):
            suggest.suggest(self.trip(20, mode="bike"), "charge")

    def test_a_place_of_the_routes_isnt_suggested_again(self):
        self.places(("Good", 180, 100, OPEN), ("Other", 190, 100, OPEN))
        trip = self.trip(500)
        first = suggest.suggest(trip, "food")["place"]
        trip.places.insert(1, first)
        self.assertEqual(self.names(suggest.suggest(trip, "food")), ["Other"])

    def test_the_table_of_kinds(self):
        """One row is all a new kind takes: its services are kinds.json's, and its key is in the key sheet"""
        sheet = (HERE.parent / "app/KeyHelp.qml").read_text()
        ids = [k["id"] for k in suggest.KINDS]
        self.assertEqual(len(ids), len(set(ids)))
        for k in suggest.KINDS:
            self.assertTrue(all(k.get(f) for f in ("label", "glyph", "after", "one", "many")), k)
            self.assertTrue(k["id"] == "charge" or services._kind(k["kind"])["tags"])
            self.assertIn(k.get("key", ""), sheet)
        with mock.patch.object(suggest, "KINDS", [*suggest.KINDS, {"id": "wc", "label": "WC", "glyph": "toilet", "after": 60, "one": "toilet", "many": "toilets", "kind": "toilets", "unnamed": True}]):
            self.places(("", 180, 50, {}))
            self.asked.places = [(i, "toilets", *rest) for i, _, *rest in self.asked.places]
            self.assertEqual(suggest.suggest(self.trip(500), "wc", at=7200)["place"]["name"], "Toilets")


class Commands(unittest.TestCase):
    """On the route service's own way across Helsinki"""
    def setUp(self):
        base, self.asked = tile_service.start(self)
        self.asked.places = [("N1", "cafe", "Corner", 600, 0, OPEN), ("N2", "cafe", "Shut", 650, 0, {"opening_hours": "Mo-Su off"})]
        ways, self.routes = route_service.start(self)
        points, self.points = charge_service.start(self)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.env = {"PATH": os.environ["PATH"], "HOME": tmp.name, "XDG_CACHE_HOME": tmp.name + "/cache", "XDG_STATE_HOME": tmp.name + "/state", "LANG": "C.UTF-8",
                    "no_proxy": "*", "MAPS_TILES": base, "MAPS_NOMINATIM": base, "MAPS_VALHALLA": ways, "MAPS_AFIR": points, "MAPS_PHOTON": "http://127.0.0.1:9", "NIGHTDRIVE_PLACES_WIFI": ""}
        self.ends = [",".join(map(str, p)) for p in (route_service.FROM, route_service.TO)]

    def run_it(self, script, *args):
        r = subprocess.run([sys.executable, str(HERE / script), *args], env=self.env, capture_output=True, text=True, timeout=60)
        return r.stdout, r.stderr, r.returncode

    def test_the_terminal(self):
        out, err, code = self.run_it("cli.py", "suggest", "cafe", *self.ends)
        self.assertEqual((code, err), (0, ""))
        self.assertRegex(out, r"Corner.*from the start  .*open 24 hours")
        self.assertNotIn("Shut", out)
        d = json.loads(self.run_it("cli.py", "suggest", "charge", *self.ends, "--json")[0])
        self.assertEqual((d["kind"], d["place"]["kind"], d["place"]["kw"] >= 50), ("charge", "Charging point", True))
        self.assertEqual(self.run_it("cli.py", "suggest", "charge", *self.ends, "--mode", "foot")[1:], ("Charge is for a route by car.\n", 1))
        out, err, code = self.run_it("cli.py", "suggest", "food", *self.ends)
        self.assertEqual((code, err), (0, "No restaurants found near the route.\n"))
        self.assertGreater(len(self.routes), 1, "the route, and by a stop")
        self.assertEqual((set(self.routes.clients), {agent for *_, agent in self.routes}), ({"nightdrive.sh"}, {fetch.UA}))

    def test_claude(self):
        d = json.loads(self.run_it("claude.py", "suggest", "--", "cafe", *self.ends)[0])
        s = d["suggestion"]
        self.assertEqual((s["name"], s["open_on_arrival"], s["beside_charger"], d["others"], d["trouble"]), ("Corner", True, None, [], ""))
        self.assertTrue({"place", "km", "minutes_from_start", "minutes_more", "minutes_more_estimated"} <= set(s))
        tools = {t["name"]: t for t in json.loads((HERE.parent / "mcp.json").read_text())["tools"]}
        self.assertEqual(tools["maps_suggest_stop"]["inputSchema"]["properties"]["kind"]["enum"], suggest.CHOICES)

    def test_with_a_car_that_has_to_charge(self):
        folder = Path(self.env["HOME"]) / ".config/nightdrive/settings"
        folder.mkdir(parents=True)
        (folder / "maps.json").write_text(json.dumps({"car": {"name": "Small", "usable": 2, "use": 20, "plug": "ccs", "dc": 50, "ac": 11}, "carStart": 35, "carLeastStop": 5}))
        # Without the charger at the very start, where one doesn't eat
        self.points.locations = [f for f in self.points.locations if abs(f["geometry"]["coordinates"][1] - charge_service.STOCKMANN[0]) > 0.001]
        out = self.run_it("cli.py", "suggest", "charge", *self.ends)[0]
        self.assertIn("Charging: 1 stop", out)
        d = json.loads(self.run_it("cli.py", "suggest", "cafe", *self.ends, "--json")[0])
        self.assertEqual((d["place"]["name"], d["place"]["more"]), ("Corner", 0))
        self.assertGreater(d["place"]["charge"]["seconds"], 0)
        self.assertTrue(re.search(r"charging \d+ min\) is \d+ m away", self.run_it("cli.py", "suggest", "cafe", *self.ends)[0]))


if __name__ == "__main__":
    unittest.main()
