#!/usr/bin/env python3
"""A second source of charging points (chargesources.py, #6072): testcharge.py's made-up country, without live states and with money of its
own, on the map, in the lists, in a route's plan and in a stop's place, with nothing of it in the shared code; and a route over a border."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import areas  # noqa: E402
import charge_service  # noqa: E402
import chargeplan  # noqa: E402
import chargers  # noqa: E402
import chargesources  # noqa: E402
import chargeswap  # noqa: E402
import fetch  # noqa: E402
import fintraffic  # noqa: E402
import route_service  # noqa: E402
import suggest  # noqa: E402
import tariff  # noqa: E402
import testcharge  # noqa: E402
from chargeplan_test import CAR, KM, START, mine, spot, way  # noqa: E402

FROM, TO = (",".join(map(str, p)) for p in (route_service.FROM, route_service.TO))
NORTH = ",".join(map(str, charge_service.NORTH))


class Asked(unittest.TestCase):
    """As the window, the terminal and Claude ask"""
    def setUp(self):
        base, self.asked = charge_service.start(self)
        ways, _ = route_service.start(self)
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.settings = Path(home.name) / ".config/nightdrive/settings/maps.json"
        self.settings.parent.mkdir(parents=True)
        self.env = {"PATH": os.environ["PATH"], "HOME": home.name, "XDG_CACHE_HOME": home.name + "/cache", "LANG": "C.UTF-8", "no_proxy": "*", "MAPS_AFIR": base,
                    "MAPS_VALHALLA": ways, "MAPS_PHOTON": "http://127.0.0.1:9", "MAPS_NOMINATIM": "http://127.0.0.1:9", **charge_service.both(base)}

    def run_it(self, script, *args):
        r = subprocess.run([sys.executable, HERE / script, *args], env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def ask(self, script, *args):
        return json.loads(self.run_it(script, *args))

    def test_on_the_map(self):
        d = self.ask("chargers.py", "layer", "--box=24.9,60.1,25,60.2")
        self.assertEqual((len(d["sites"]), d["country"], d["trouble"]), (8, "Finland and Testland", ""))
        self.assertIn([24.934, 60.1848, 240, "unknown", 0, 1], d["sites"], "no state is made up")
        self.assertEqual([(s["id"], s["credit"]["text"], s["asked"]) for s in d["sources"]], [("fintraffic", "Fintraffic / digitraffic.fi", True), ("testcharge", "Testland Power", True)])
        before = len(self.asked)
        self.assertEqual(len(self.ask("chargers.py", "layer", "--box=22,60,22.5,60.5")["sites"]), 6, "the one whose area isn't in view isn't read")
        self.assertEqual(self.ask("chargers.py", "layer", "--box=-3,50,-2,51")["sites"], [])
        self.assertEqual(len(self.asked), before)

    def test_its_card(self):
        d = self.ask("chargers.py", "card", NORTH)
        self.assertEqual((d["place"]["name"], d["place"]["cc"], d["credit"]["licence"], d["states_read"]), ("North Yard", "tl", "Open Test Licence", 0))
        plug, = d["operators"][0]["plugs"]
        self.assertEqual((plug["cost"]["price"], plug["unknown"], plug["last"]), ("4.20 TLD/kWh", 1, 0))
        forest = self.ask("chargers.py", "card", "60.3,25.3")
        self.assertIsNone(forest["operators"][0]["plugs"][0]["cost"], "a price without its money isn't one")
        self.assertEqual(self.ask("chargers.py", "card", ",".join(map(str, charge_service.STOCKMANN)))["credit"]["licence"], "CC BY 4.0")

    def test_in_the_lists(self):
        d = self.ask("cli.py", "chargers", "--json", "--route", FROM, TO)
        self.assertEqual({s["name"]: s["price"] for s in d["sites"]}["North Yard"], "4.20 TLD/kWh")
        self.assertEqual(len(d["sites"]), 4)
        self.assertEqual(d["outside"], "")
        near = self.run_it("cli.py", "chargers", "--near", NORTH, "--limit=1")
        self.assertIn("North Yard,   240 kW  availability unknown  4.20 TLD/kWh", near)
        self.assertEqual(self.run_it("cli.py", "chargers", "--near=59.33,18.06"), "No charging points nearby. Only Finland and Testland are covered.\n")
        row = self.ask("claude.py", "chargers", f"--near={NORTH}", "--limit=1")["chargers"][0]
        self.assertEqual((row["name"], row["free"], row["price"]), ("North Yard", None, "4.20 TLD/kWh"))

    def test_in_a_plan_and_in_a_stops_place(self):
        self.settings.write_text(json.dumps({"car": {**CAR, "usable": 2, "dc": 250}, "carStart": 35, "carLeastStop": 5}))
        self.asked.locations = [f for f in self.asked.locations if f["properties"]["name"] == "Alvar Aallon katu"]
        asked = {"places": [dict(zip(("lat", "lng"), p)) for p in (route_service.FROM, route_service.TO)], "way": 0, "values": json.loads(self.settings.read_text())}
        plan = self.ask("chargeplan.py", json.dumps(asked))
        stop, = plan["stops"]
        self.assertEqual(plan["trouble"], "")
        current = {"lat": stop["lat"], "lng": stop["lng"], "at": stop["by"]["at"]}
        others = self.ask("chargeswap.py", json.dumps({**asked, "current": current, "stops": plan["stops"], "seconds": plan["seconds"], "wish": None}))["others"]
        self.assertEqual({stop["name"], *(s["name"] for s in others)}, {"Alvar Aallon katu", "North Yard"}, "one of each country's, either in the other's place")
        north = next(s for s in (stop, *others) if s["name"] == "North Yard")
        self.assertEqual((north["price"], north["state"]), ("4.20 TLD/kWh", "unknown"))
        if others[0]["name"] == "North Yard":
            again = self.ask("chargeplan.py", json.dumps({**asked, "wish": others[0]["wish"]}))
            self.assertEqual([s["name"] for s in again["stops"]], ["North Yard"])
        rows = self.ask("chargeswap.py", json.dumps({"points": [dict(zip(("lat", "lng"), charge_service.NORTH))], "values": asked["values"]}))["rows"]
        self.assertEqual(rows[0]["name"], "North Yard")

    def test_one_that_fails_leaves_the_other(self):
        self.asked.posts = [{"where": "Broken"}]
        d = self.ask("chargers.py", "layer")
        self.assertEqual((len(d["sites"]), d["trouble"]), (6, "Testland's chargers can't be read."))
        self.assertEqual([s["trouble"] for s in d["sources"]], ["", "Testland's chargers can't be read."])


def outline(south, north):
    """Of a country the road of chargeplan_test.py goes through, from one kilometre to another"""
    a, b = START + south * KM, START + north * KM
    return ((25, a), (27, a), (27, b), (25, b))


class Border(unittest.TestCase):
    """The straight road north of chargeplan_test.py, through two countries"""
    def setUp(self):
        cache = tempfile.TemporaryDirectory()
        self.addCleanup(cache.cleanup)
        self.south, self.north = [("South", 180, 200), ("South too", 60, 200)], [("North", 400, 200)]

        def places(which):
            def give():
                if getattr(self, which) is None:
                    raise fetch.Error("No answer.")
                return [{"name": name, **spot(km, 0.0002), "points": [["1" + name, [["ccs", kw, ["1"]]]]]} for name, km, kw in getattr(self, which)], \
                    {"1": {"currency": {"south": "EUR", "north": "SEK"}[which], "elements": [{"priceComponents": [{"type": "ENERGY", "price": 1}]}]}}
            return give
        for p in (mock.patch.dict(os.environ, {"XDG_CACHE_HOME": cache.name, "HOME": cache.name, "MAPS_CHARGERS": "fintraffic testcharge"}),
                  mock.patch.multiple(fintraffic, places=places("south"), STATES=0, AREA={**areas.FINLAND, "outline": outline(-20, 250)}),
                  mock.patch.multiple(testcharge, places=places("north"), AREA={**testcharge.AREA, "outline": outline(250, 620)}),
                  mock.patch.object(chargeplan.valhalla, "route", lambda points, *_: [way(points)])):
            p.start()
            self.addCleanup(p.stop)

    def plan(self, km):
        ends = [spot(0), spot(km)]
        return chargeplan.plan(way([(p["lat"], p["lng"]) for p in ends]), ends, mine())

    def test_each_countrys_own(self):
        d = self.plan(600)
        self.assertEqual([(s["name"], s["price"], s["cc"]) for s in d["stops"]], [("South", "1.00 €/kWh", "fi"), ("North", "1.00 SEK/kWh", "tl")])
        self.assertEqual(d["trouble"], "", "the same id of a tariff in both is a price of each")

    def test_the_part_without(self):
        d = self.plan(700)
        self.assertEqual((d["stops"], d["trouble"]), ([], "The route is outside Finland and Testland from 620 km on, and charging points are known only there."))
        with mock.patch.dict(testcharge.AREA, {"outline": outline(300, 620)}):
            self.assertRegex(self.plan(600)["trouble"], r"^The route is outside Finland and Testland between 250 km and 295 km, and")
            self.assertEqual(chargers.along(way([(spot(0)["lat"], 26.0), (spot(600)["lat"], 26.0)]))["sites"][-1]["name"], "North", "a list has those there are")
        with mock.patch.dict(os.environ, {"MAPS_CHARGERS": "testcharge"}):
            self.assertRegex(self.plan(600)["trouble"], r"^The route is outside Testland for the first 2[45]\d km, and")

    def test_one_country_cant_be_read(self):
        self.north = None
        d = self.plan(600)
        self.assertEqual((d["stops"], d["trouble"]), ([], "No answer."), "nor a plan that passes by what may be there")
        self.assertEqual(self.plan(240)["trouble"], "", "the way doesn't go there")
        there = way([(spot(0)["lat"], 26.0), (spot(600)["lat"], 26.0)])
        trip = suggest.Trip(there, [spot(0), spot(600)], "car", [])
        with self.assertRaisesRegex(fetch.Error, "No answer."):
            suggest.suggest(trip, "charge", after=trip.seconds * 0.7)

    def test_a_slip_of_one_is_its_own(self):
        for given in ({"1North": ["f", None]}, {"1North": "f"}, None):
            with self.subTest(given=given), mock.patch.multiple(testcharge, STATES=60, create=True, states=lambda *_, given=given: (given, None), feed=lambda p: ""), \
                    mock.patch("sys.stderr"):
                d = chargers.layer()
                self.assertEqual((len(d["sites"]), d["trouble"]), (3, chargesources.SLIP))
        now = datetime(2026, 12, 21, 17, 30)
        fine = {"currency": "EUR", "elements": [{"priceComponents": [{"type": "ENERGY", "price": 1}]}]}
        for slip in ({"start": "2026-01-01"}, {"elements": None}, {"elements": [{"priceComponents": [{"type": "ENERGY", "price": "1"}]}]}):
            self.assertIsNone(tariff.price([{**fine, **slip}], now, 50), slip)

    def test_one_over_its_own_border_opens(self):
        self.south.append(("At sea", -40, 200))
        self.assertIn("At sea", [s["stations"][0]["name"] for s in chargesources.known()["sites"]])
        at = spot(-40, 0.0002)
        self.assertEqual(chargers.card(at["lat"], at["lng"])["place"]["name"], "At sea")

    def test_a_disk_that_cant_be_written(self):
        self.calls = 0
        os.makedirs(chargesources.folder(), mode=0o500)

        def places():
            self.calls += 1
            return [], {}
        with mock.patch.object(fintraffic, "places", places), mock.patch.object(testcharge, "places", places), self.assertRaisesRegex(fetch.Error, "can't be kept"):
            chargesources.known()
        self.assertEqual(self.calls, 0, "a country isn't sent for again and again")

    def test_one_over_the_border_is_the_other_countrys_to_tell(self):
        self.south.append(("North by the southern", 280, 200))
        names = [s["stations"][0]["name"] for s in chargesources.known()["sites"]]
        self.assertEqual(names, ["South", "South too", "North"])
        with mock.patch.dict(os.environ, {"MAPS_CHARGERS": "fintraffic"}):
            self.assertIn("North by the southern", [s["stations"][0]["name"] for s in chargesources.known()["sites"]], "without one it is told")

    def test_swapped_for_the_other_countrys(self):
        self.south, self.north = [("South", 240, 200)], [("North", 260, 150)]
        ends = [spot(0), spot(500)]
        there, d = way([(p["lat"], p["lng"]) for p in ends]), self.plan(500)
        self.assertEqual([s["name"] for s in d["stops"]], ["South"])
        c = d["stops"][0]
        row, = chargeswap.others(there, ends, mine(), {"current": {"lat": c["lat"], "lng": c["lng"], "at": c["by"]["at"]}, "stops": d["stops"], "wish": None, "seconds": d["seconds"]})["others"]
        self.assertEqual((row["name"], row["price"]), ("North", "1.00 SEK/kWh"))
        self.assertEqual([s["name"] for s in chargeplan.plan(there, ends, mine(), row["wish"])["stops"]], ["North"])


if __name__ == "__main__":
    unittest.main()
