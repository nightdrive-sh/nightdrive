#!/usr/bin/env python3
"""What is under a route's ways in Maps' sidebar, a row a matter that opens one at a time (#6075): its charging with all the chargers on the
way, and its steps, closed at first (#6077); the keys, which pass over the ways and pick with ⏎; and that the chargers
of the whole country never come on the map by it, however the list is closed. Offscreen and without QtWebEngine, against stand-ins
(lib/charge_service.py, route_service.py)."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "plugins/maps/lib")]
import appkeys  # noqa: E402
import charge_service  # noqa: E402
import route_service  # noqa: E402

HERE, THERE = route_service.FROM, route_service.TO
CAR = {"name": "Test", "usable": 60, "use": 18, "plug": "ccs", "dc": 100, "ac": 11}
SMALL = {**CAR, "usable": 2, "use": 20, "dc": 50}       # chargeplan_test.py's: the way needs a stop
ALONG = ["Stockmann Helsinki", "Alvar Aallon katu", "Kuortaneenkatu"]
STEPS, WAYS, ALL = 12, 2, 6
CLOSED = WAYS + 2           # with the rows Charging and Steps
OPEN = CLOSED + 1           # and in Charging, All chargers on the way


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class RouteSide(unittest.TestCase):
    def open(self, route=True, kept=None, **settings):
        points, self.asked = charge_service.start(self)
        ways, self.routes = route_service.start(self)

        def fill(home, env):
            state = home / ".local/state/maps"
            state.mkdir(parents=True, exist_ok=True)
            folder = home / ".config/nightdrive/settings"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "maps.json").write_text(json.dumps({"homeAsked": True, "car": CAR, **settings}))
            at = {"view": {"lat": 60.17, "lng": 24.94, "zoom": 13}, "shade": "", **(kept or {})}
            (state / "place.json").write_text(json.dumps({"closed": True, "tries": 0, "rest": at, "place": at, "at": 1}))
        app = appkeys.App("plugins/maps/app", fill, env={"QS_WEBENGINE": "", "MAPS_TRAFFIC": "", "MAPS_TESTS": "1", "MAPS_AFIR": points, "MAPS_VALHALLA": ways, "MAPS_PHOTON": "http://127.0.0.1:9", "MAPS_NOMINATIM": ways},
                          stays=("favourites.py watch", "--lang=en-POSIX"))
        self.addCleanup(app.close)
        app.until(lambda s: self.where(app).get("zoom"))
        if route:
            self.go(app)
        return app

    def go(self, app, mode="car"):
        app.call("maps", "way", *HERE, *THERE, mode)
        self.found(app)

    def found(self, app):
        app.until(lambda s: (self.where(app)["route"] or {}).get("ways"))

    def where(self, app):
        return json.loads(app.call("maps", "where"))

    def side(self, app):
        return self.where(app)["route"]["side"]

    def points(self, app):
        return self.where(app)["chargers"]

    def view(self, app):
        at = self.where(app)
        return at["lat"], at["lng"], at["zoom"], at["route"]["index"], at["route"]["ways"]

    def along(self, app):
        """The route's chargers, once they are listed: those alone are on the map"""
        app.until(lambda s: self.points(app)["beside"])
        p = self.points(app)
        self.assertEqual([n for n, _ in p["beside"]], ALONG)
        self.assertEqual(len(p["marks"]), len(ALONG))

    def none(self, app, why=None):
        p = self.points(app)
        self.assertEqual((p["on"], p["marks"], p["beside"]), (False, [], None), why)

    def rows(self, app):
        return len(app.state()["nav"])

    def row(self, app):
        return self.where(app)["route"]["row"]

    def test_both_closed_and_one_open_at_a_time(self):
        app = self.open()
        self.assertEqual((self.side(app), self.rows(app)), ("", CLOSED))
        self.none(app)
        self.assertTrue({"Steps", "Charging"} <= set(app.state()["texts"]))
        self.assertFalse({"All chargers on the way", "At the start"} & set(app.state()["texts"]))
        app.press("S")
        self.assertEqual((self.side(app), self.rows(app)), ("steps", CLOSED + STEPS))
        app.press("Tab", "G")
        self.assertEqual(self.where(app)["route"]["step"], STEPS - 1)
        app.press("e")
        self.along(app)
        self.assertEqual((self.side(app), self.rows(app), self.where(app)["route"]["step"]), ("chargers", OPEN + len(ALONG), -1))
        texts = app.state()["texts"]
        self.assertIn("180 kW · 1/2 free · 0.35 €/kWh", texts)
        self.assertIn("3  ·  50 kW or more, CCS, within 2.0 km of the route", texts)
        app.press("e")
        self.assertEqual((self.side(app), self.rows(app)), ("charging", OPEN), "only the list in it closes")
        self.none(app)

    def test_the_keys_pass_over_the_ways(self):
        app = self.open()
        app.press("Tab", "j")
        self.assertEqual((self.row(app), self.where(app)["route"]["index"]), (["way", 1], 0), "not picked by it")
        app.press("j")
        self.assertEqual((self.row(app), self.where(app)["route"]["index"]), (["fold", "charging"], 0))
        app.press("Return")
        self.assertEqual((self.side(app), self.row(app)), ("charging", ["fold", "charging"]))
        app.press("j", "Return")
        self.along(app)
        self.assertEqual((self.side(app), self.row(app)), ("chargers", ["fold", "chargers"]))
        app.press("G", "Return")
        self.assertEqual((self.side(app), self.row(app)), ("steps", ["fold", "steps"]), "in Charging's place")
        app.press("Return")
        self.assertEqual((self.side(app), self.rows(app)), ("", CLOSED))
        app.press("k", "k", "Return")
        self.assertEqual((self.row(app), self.where(app)["route"]["index"]), (["way", 1], 1), "⏎ picks it")
        app.press("k")
        self.assertEqual((self.row(app), self.where(app)["route"]["index"]), (["way", 0], 1))
        app.press("1")
        self.assertEqual((self.row(app), self.where(app)["route"]["index"]), (["way", 0], 0), "and so does its number")
        app.press("j", "b")
        self.found(app)
        self.assertEqual(self.row(app), ["way", 0], "a route found anew begins at the one picked")

    def test_charging_closes_at_once_and_its_keys_open_it(self):
        app = self.open(car=SMALL, carStart=40, carLeastStop=5)
        app.press("e")
        self.along(app)
        app.press("Tab", "k", "Return")
        self.assertEqual((self.row(app), self.side(app)), (["fold", "charging"], ""), "with the list open in it")
        app.press("<")
        self.assertEqual(self.side(app), "charging", "what the key changed shows")
        self.assertIn("35 %", app.state()["texts"])
        app.press("S", "W")
        self.assertEqual(self.side(app), "steps", "but not in another's place")
        app.press("W", "G")
        app.until(lambda s: (self.where(app)["route"]["plan"] or {}).get("stops"))
        self.assertEqual(self.where(app)["route"]["step"], STEPS - 1)
        app.press("E")
        r = self.where(app)["route"]
        self.assertEqual((r["side"], r["step"], bool(r["tile"])), ("charging", -1, True), "a step's mark goes with the steps")

    def test_steps_take_the_chargers_off_the_map(self):
        app = self.open()
        at = self.view(app)
        app.press("e")
        self.along(app)
        app.press("S")
        self.none(app, "Jari's: the whole country's were left on")
        self.assertEqual(self.view(app), at, "the route and the map are where they were")

    def test_a_layer_of_the_users_own_stays_as_it_was(self):
        app = self.open(route=False)
        app.press("e")
        app.until(lambda s: self.points(app)["count"] == ALL)
        self.go(app)
        self.assertEqual(len(self.points(app)["marks"]), ALL)
        app.press("e")
        self.along(app)
        app.press("S")
        self.assertEqual((self.points(app)["on"], len(self.points(app)["marks"])), (True, ALL))
        app.press("Escape")
        self.assertEqual(len(self.points(app)["marks"]), ALL)
        app.press("e")
        self.none(app)

    def test_every_way_out_of_the_list(self):
        app = self.open()
        app.press("e")
        self.along(app)
        app.press("2")                              # another way keeps it open, and never shows them all meanwhile
        self.assertLessEqual(len(self.points(app)["marks"]), len(ALONG))
        self.along(app)
        app.press("b")                              # so does a changed place
        self.assertEqual(self.points(app)["marks"], [])
        self.along(app)
        app.press("m")
        self.none(app, "by bike")
        self.found(app)
        self.assertEqual(self.side(app), "")
        self.assertNotIn("Charging", app.state()["texts"])
        self.assertIn("Steps", app.state()["texts"])
        app.press("m", "m")
        self.found(app)
        self.none(app, "by car again")
        app.press("e")
        self.along(app)
        app.press("Escape")
        self.assertIsNone(self.where(app)["route"])
        self.none(app, "the route is closed")
        self.go(app)
        self.assertEqual(self.side(app), "", "a new one begins closed")

    def test_the_steps_stay_open_over_a_change(self):
        app = self.open()
        app.press("S", "b")
        self.found(app)
        self.assertEqual(self.side(app), "steps")
        app.press("m")
        self.found(app)
        self.assertEqual((self.side(app), self.rows(app)), ("steps", WAYS + 1 + STEPS), "by bike there is no Charging")
        app.press("S")
        self.assertEqual((self.side(app), self.rows(app)), ("", WAYS + 1))

    def test_without_an_electric_car_only_steps(self):
        app = self.open(car=None)
        self.assertNotIn("Charging", app.state()["texts"])
        self.assertIn("Steps", app.state()["texts"])
        app.press("e")
        app.until(lambda s: self.points(app)["count"] == ALL)
        self.assertEqual((self.side(app), self.points(app)["beside"]), ("", None), "e is the map's then")

    def test_a_reopened_window(self):
        app = self.open()
        app.press("e")
        self.along(app)
        disk = app.home / ".local/state/maps/place.json"
        app.until(lambda s: json.loads(disk.read_text())["place"].get("side") == "chargers")
        self.assertFalse(json.loads(disk.read_text())["place"]["chargers"], "the layer isn't the user's")
        self.assertNotIn("side", json.loads(disk.read_text())["rest"], "the route goes with the user's own close")
        app.proc.kill()
        app.proc.wait()
        app.start()
        self.found(app)
        self.assertEqual(self.side(app), "chargers")
        self.along(app)
        app.press("S")
        self.none(app)

    def test_the_car_gone_meanwhile(self):
        ends = [{"name": n, "lat": lat, "lng": lng} for n, (lat, lng) in (("A", HERE), ("B", THERE))]
        app = self.open(route=False, car=None, kept={"route": {"from": ends[0], "to": ends[1], "stops": []}, "side": "chargers", "mode": "car"})
        self.found(app)
        self.none(app)
        self.assertNotIn("Finding charging points…", app.state()["texts"])
        app.press("S")
        self.assertEqual((self.side(app), self.rows(app)), ("steps", WAYS + 1 + STEPS))

    def test_no_way_found(self):
        app = self.open(route=False)
        app.press("e")
        app.until(lambda s: self.points(app)["count"] == ALL)
        self.go(app)
        app.press("e")
        self.along(app)
        self.routes.refuse = (400, {"error_code": 442, "error": "No path"})
        app.press("b")
        app.until(lambda s: self.where(app)["route"]["trouble"])
        self.assertEqual(len(self.points(app)["marks"]), ALL, "nothing to list: the user's own layer shows")
        app.press("e")
        self.none(app, "and e is the layer's")
        self.routes.refuse = None
        app.press("ctrl+r")
        self.found(app)
        self.along(app)

    def test_one_left_by_an_older_version(self):
        app = self.open(route=False, kept={"chargers": True, "besides": True})
        self.none(app)

    def test_the_stops_proposed_and_taken_stay(self):
        app = self.open(car=SMALL, carStart=35, carLeastStop=5)
        app.until(lambda s: (self.where(app)["route"]["plan"] or {}).get("stops") and self.points(app)["marks"])
        self.assertEqual((self.side(app), len(self.points(app)["marks"])), ("", 1))
        texts = app.state()["texts"]
        self.assertTrue(any(t.startswith("1 stop, ") for t in texts) and any(t.endswith(" with charging") for t in texts) and "Add stop" in texts, texts)
        app.press("e")
        app.until(lambda s: self.points(app)["beside"])
        app.press("e")
        self.assertEqual((self.points(app)["on"], len(self.points(app)["marks"])), (False, 1))
        app.press("N")
        app.until(lambda s: (self.where(app)["route"]["charge"] or {}).get("charging") and self.points(app)["marks"])
        self.assertEqual((len(self.where(app)["route"]["stops"]), len(self.points(app)["marks"])), (1, 1))

    def test_the_keys_go_to_a_charger(self):
        app = self.open()
        app.press("e")
        self.along(app)
        app.press("Tab", "j", "j")
        app.until(lambda s: self.where(app)["place"])
        self.assertEqual(self.where(app)["place"]["name"], ALONG[1], "on from the row that opened them, the second")


if __name__ == "__main__":
    unittest.main()
