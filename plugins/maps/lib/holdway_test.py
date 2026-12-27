#!/usr/bin/env python3
"""A route keeps to the way picked for it through the stops put on it (holdway.py, #6082), in every command that finds the way again."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hold_service as service  # noqa: E402
import holdway  # noqa: E402
import valhalla  # noqa: E402

FROM, TO = service.FROM, service.TO
MID = 60.32
STOP = (MID, service.WEST + 0.005)      # a few hundred metres off the west road


def text(p):
    return f"{p[0]},{p[1]}"


def side(way, lat=MID, part=0):
    """The longitude a way is at, at a latitude"""
    return min(way["line"][way["parts"][part]["point"]:], key=lambda p: abs(p[1] - lat))[0]


class Hold(unittest.TestCase):
    def setUp(self):
        base, self.asked = service.start(self)
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.env = {**os.environ, "HOME": home.name, "XDG_CACHE_HOME": home.name + "/cache", "XDG_STATE_HOME": home.name + "/state", "XDG_DATA_HOME": home.name + "/data",
                    "XDG_CONFIG_HOME": home.name + "/config", "MAPS_VALHALLA": base, "MAPS_PHOTON": "http://127.0.0.1:9", "MAPS_NOMINATIM": "http://127.0.0.1:9", "no_proxy": "*"}
        for it in (mock.patch.dict(os.environ, self.env), mock.patch.object(valhalla, "BASE", base), mock.patch.object(valhalla, "GAP", 0)):
            it.start()
            self.addCleanup(it.stop)
        self.best, self.west, self.east = valhalla.route([FROM, TO])

    def pins(self, hold):
        return [p for p in hold if p[2] is not None]

    def near(self, way, lng, **at):
        self.assertAlmostEqual(side(way, **at), lng, delta=0.004)

    def test_its_points_are_where_no_other_goes(self):
        for way, lng in ((self.west, service.WEST), (self.east, service.EAST)):
            pins = self.pins(way["hold"])
            self.assertEqual((len(way["hold"]), len(pins)), (holdway.SAMPLES, holdway.PINS))
            self.assertTrue(all(abs(p[1] - 25.1) > 0.003 for p in pins), pins)
            self.assertIn(0, [p[2] for p in pins], "north, as the road goes")

    def test_a_stop_on_it_and_one_aside(self):
        free, = valhalla.route([FROM, STOP, TO])
        self.assertGreater(side(free, lat=60.44), 25.06, "the straight road")
        for stop in (STOP, (60.3, 25.07)):
            held, = valhalla.route([FROM, stop, TO], hold=self.west["hold"])
            self.near(held, service.WEST, lat=60.25)
            self.near(held, service.WEST, lat=60.40)
            self.assertEqual(len(held["parts"]), 2, "a point gone through is no stop")
            self.assertEqual(sum(s["glyph"] == "flag" for s in held["steps"]), 2)

    def test_none_beside_a_stop(self):
        first, last = holdway.between(self.west["hold"], [FROM, (MID, 25.09), TO])
        off = (25.09 - service.WEST) * 111320 * 0.495
        self.assertTrue(first and last)
        for p in first + last:
            self.assertGreater(holdway._apart(p, (MID, 25.09)), off - 1)

    def test_back_again_and_on_from_the_end(self):
        hold = self.west["hold"]
        there, back = holdway.between(hold, [FROM, TO, FROM])
        self.assertEqual((len(there), back), (holdway.PINS, []), "the way back is the service's own")
        there, on = holdway.between(hold, [FROM, TO, (60.6, 25.1)])
        self.assertEqual((len(there), on), (holdway.PINS, []))

    def test_as_many_stops_as_there_can_be(self):
        stops = [(60.21 + n * 0.028, service.WEST) for n in range(valhalla.STOPS)]
        with mock.patch.object(holdway, "CLEAR", 0):
            held, = valhalla.route([FROM, *stops, TO], hold=self.west["hold"])
        self.assertEqual(len(held["parts"]), valhalla.STOPS + 1)
        self.assertGreater(len(self.asked), 2, "in more than one request")
        self.assertTrue(all(len(a) <= valhalla.LOCATIONS for a in self.asked))
        self.assertEqual(self.asked.clients, [valhalla.CLIENT] * len(self.asked), "each names the app")
        self.assertEqual([p["point"] for p in held["parts"]], sorted({p["point"] for p in held["parts"]}))
        for (lat, lng), part in zip(stops, held["parts"][1:]):
            self.assertAlmostEqual(held["line"][part["point"]][1], lat, 4)

    def test_a_road_closed_since(self):
        self.assertNotIn("free", valhalla.route([FROM, (60.31, 25.0), TO], hold=self.west["hold"])[0])
        self.asked.refuse = True
        free, = valhalla.route([FROM, STOP, TO], hold=self.west["hold"])
        self.assertTrue(free["free"], "and it is told")
        self.assertGreater(side(free, lat=60.44), 25.06, "the straight road")

    def test_which_it_is(self):
        ways = [self.best, self.west, self.east]
        self.assertEqual([holdway.which(ways, w["hold"]) for w in ways], [0, 1, 2])
        self.assertIsNone(holdway.which([self.best, self.east], self.west["hold"]))
        self.assertIs(valhalla.one([FROM, TO], hold=self.west["hold"])["seconds"] == self.west["seconds"], True, "whatever its number")

    def test_a_short_stretch_of_its_own(self):
        """Beside a way far off all along, what parts it from the nearer one is still told"""
        def made(*corners):
            line = [[lng + (lng2 - lng) * i / 40, lat + (lat2 - lat) * i / 40] for (lat, lng), (lat2, lng2) in zip(corners, corners[1:]) for i in range(40)]
            return {"line": [*line, [corners[-1][1], corners[-1][0]]], "steps": []}
        far = made((60, 25), (60.05, 26), (60.95, 26), (61, 25))
        for wide in (0.05, 0.08, 0.12):
            for n in range(2, int((0.98 - wide) * 100)):
                at = 60 + n / 100
                aside = made((60, 25), (at, 25), (at + 0.002, 25.04), (at + wide - 0.002, 25.04), (at + wide, 25), (61, 25))
                ways = holdway.mark([made((60, 25), (61, 25)), aside, far])
                self.assertEqual([holdway.which(ways, w["hold"]) for w in ways], [0, 1, 2], (wide, at))
                self.assertLessEqual(len(self.pins(aside["hold"])), valhalla.LOCATIONS - 2)

    def test_the_only_way_and_a_ferry(self):
        alone = holdway.mark([{**self.west}])[0]["hold"]
        self.assertEqual(len(self.pins(alone)), holdway.PINS)
        steps = [{"first": 0, "last": len(self.west["line"]) // 2, "glyph": "ship"}]
        pins = self.pins(holdway.mark([{**self.west, "steps": steps}])[0]["hold"])
        self.assertTrue(pins and all(p[0] > 60.3 for p in pins), pins)
        self.assertEqual(holdway.mark([{**self.west, "line": [[25, 60], [25, 60]]}])[0]["hold"], [], "of no length")

    def test_what_isnt_one(self):
        for value in (None, 5, [], [[1, 2]], [[1, 2, 3]], [[1, 2, "x"], [1, 2, 3]], [[100, 2, 3], [1, 2, 3]], {"a": 1}):
            self.assertIsNone(holdway.read(value), value)
        self.assertEqual(holdway.read([[60, 25, None], [61, 25, 360]]), [[60.0, 25.0, None], [61.0, 25.0, 0]])

    def test_the_command(self):
        def ask(*args):
            r = subprocess.run([sys.executable, HERE / "cli.py", "route", "--json", *args, "--", text(FROM), text(TO)], env=self.env, capture_output=True, text=True, timeout=30)
            return r.returncode, json.loads(r.stdout) if r.returncode == 0 else r.stderr
        hold = "--hold=" + json.dumps(self.west["hold"])
        self.assertEqual(ask(hold)[1]["held"], 1)
        d = ask(hold, "--via", text(STOP))[1]
        self.assertEqual((len(d["stops"]), len(d["routes"])), (1, 1), "the points are no places of it")
        self.near(d["routes"][0], service.WEST, lat=60.4)
        self.assertNotIn("held", d)
        self.assertNotIn("held", ask()[1])
        for bad in ("--hold=x", "--hold=[]", "--hold=[[1,2]]"):
            self.assertEqual(ask(bad)[0], 2)

    def test_a_charging_plan_keeps_to_it(self):
        import chargeplan
        import chargeplan_test as made
        mine, seen = made.mine(car={"usable": 8, "use": 20}, carStart=60), []
        real = valhalla.route

        def route(*args):
            seen.append(real(*args))
            return seen[-1]
        near = {**made.site("West", 0, 100), "lat": MID, "lng": service.WEST}
        places = [{"lat": FROM[0], "lng": FROM[1]}, {"lat": TO[0], "lng": TO[1]}]
        known = {"sites": [near], "tariffs": {}, "states": {p[0]: ["f", 1] for p in near["stations"][0]["points"]}, "trouble": "", "failed": "", "sources": made.SOURCES}
        with mock.patch.object(chargeplan.source, "known", lambda *_: known), mock.patch.object(chargeplan.valhalla, "route", route):
            d = chargeplan.plan(self.west, places, mine, hold=self.west["hold"])
        self.assertEqual(([s["name"] for s in d["stops"]], d["trouble"]), (["West"], ""))
        self.near(seen[-1][0], service.WEST, lat=60.4)


if __name__ == "__main__":
    unittest.main()
