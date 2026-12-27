#!/usr/bin/env python3
"""The way picked on a route in Maps stays when a stop or its charging stops are put on it (#6082, RoutePick.qml): the others are
folded under it, another can still be taken, and it is there after an Undo and in a window opened again. Offscreen and without
QtWebEngine, against stand-ins (lib/hold_service.py, charge_service.py)."""
import json
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "plugins/maps/lib")]
import appkeys  # noqa: E402
import charge_service  # noqa: E402
import hold_service  # noqa: E402

HERE, THERE = hold_service.FROM, hold_service.TO
MID = 60.32
CAR = {"name": "Test", "usable": 8, "use": 20, "plug": "ccs", "dc": 100, "ac": 11}       # the charge to start with lasts 30 km
POSTS = [{"n": str(n), "where": name, "at": (MID, lng), "kw": 100, "money": "TLD", "costs": 4} for n, (name, lng) in
         enumerate((("West Yard", hold_service.WEST), ("Straight Yard", 25.1), ("East Yard", hold_service.EAST)))]


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Pick(unittest.TestCase):
    def open(self, **settings):
        points, asked = charge_service.start(self)
        asked.posts = POSTS
        ways, self.asked = hold_service.start(self)

        def fill(home, env):
            state, folder = home / ".local/state/maps", home / ".config/nightdrive/settings"
            for f in (state, folder):
                f.mkdir(parents=True, exist_ok=True)
            (folder / "maps.json").write_text(json.dumps({"homeAsked": True, "car": None, **settings}))
            at = {"view": {"lat": 60.3, "lng": 25.1, "zoom": 10}, "shade": ""}
            (state / "place.json").write_text(json.dumps({"place": at, "rest": at}))
        app = appkeys.App("plugins/maps/app", fill, env={"QS_WEBENGINE": "", "MAPS_TRAFFIC": "", "MAPS_TESTS": "1", "MAPS_AFIR": points, **charge_service.both(points), "MAPS_VALHALLA": ways, "MAPS_PHOTON": "http://127.0.0.1:9",
                                                         "MAPS_NOMINATIM": "http://127.0.0.1:9"}, stays=("favourites.py watch", "--lang=en-POSIX"))
        self.addCleanup(app.close)
        app.until(lambda s: self.where(app).get("zoom"))
        app.call("maps", "way", *HERE, *THERE, "car")
        self.found(app, 3)
        self.straight, self.west, self.east = (w[0] for w in self.route(app)["ways"])
        return app

    def where(self, app):
        return json.loads(app.call("maps", "where"))

    def route(self, app):
        return self.where(app)["route"] or {}

    def found(self, app, ways=1):
        app.until(lambda s: len(self.route(app).get("ways") or ()) == ways)
        r = self.route(app)
        self.assertEqual(len(r["ways"]), ways, r)
        return r

    def on(self, app, way, stops=1):
        """The route has one way, and it is that one"""
        r = self.found(app)
        self.assertEqual((len(r["stops"]), r["index"]), (stops, 0))
        self.assertAlmostEqual(r["ways"][0][0], way, delta=way * 0.03)
        return r

    def stop(self, app, lng, lat=MID):
        app.call("maps", "card", json.dumps({"name": "Yard", "lat": lat, "lng": lng}))
        app.until(lambda s: self.where(app)["place"])
        app.press("n")

    def fold(self, app):
        """Other ways opened by the keys"""
        app.press("Tab", "G")
        for _ in range(12):
            if self.route(app)["row"] == ["fold", "ways"]:
                break
            app.press("k")
        self.assertEqual(self.route(app)["row"], ["fold", "ways"])
        app.press("Return")

    def test_a_stop_keeps_to_the_way_picked(self):
        app = self.open()
        self.assertGreater(self.west, self.straight * 1.05)
        app.press("2")
        r = self.route(app)
        self.assertEqual((r["index"], r["held"], r["others"]), (1, True, None))
        self.stop(app, hold_service.WEST + 0.01)
        r = self.on(app, self.west)
        self.assertEqual((r["others"][0], [m for m, _ in r["others"][1]]), (False, [self.straight, self.east]))
        self.assertLess(r["others"][1][0][1], 0, "the best one is quicker")
        self.assertIn("Other ways", app.state()["texts"])
        self.assertEqual(r["marks"], ["A", "B", "C"], "what holds it is no stop")
        app.press("ctrl+z")
        r = self.found(app, 3)
        self.assertEqual((r["index"], r["held"], r["stops"]), (1, True, []), "picked as before the stop")

    def test_without_a_pick_the_best_way_is_free(self):
        app = self.open()
        self.stop(app, 25.11)
        r = self.on(app, self.straight)
        self.assertEqual((r["held"], [m for m, _ in r["others"][1]]), (False, [self.west, self.east]))
        self.assertFalse(any("type" in p for p in self.asked[-1]))

    def test_another_way_taken_after_a_stop(self):
        app = self.open()
        app.press("2")
        self.stop(app, hold_service.WEST + 0.01)
        self.on(app, self.west)
        app.press("3")
        self.assertEqual(self.route(app)["ways"][0][0], self.on(app, self.west)["ways"][0][0], "closed, the numbers don't take them")
        self.fold(app)
        texts = app.state()["texts"]
        self.assertTrue({"Other ways", "without stops"} <= set(texts), texts)
        self.assertTrue(any(t.startswith("−") for t in texts) and any(t.startswith("+") for t in texts), texts)
        app.press("j", "j", "Return")
        r = self.route(app)
        self.assertFalse(r["others"] and r["others"][0], "folded again")
        app.until(lambda s: self.route(app)["ways"])
        r = self.found(app)
        self.assertEqual((r["stops"], r["held"], [m for m, _ in r["others"][1]]), (["Yard"], True, [self.straight, self.west]))
        self.assertGreater(r["ways"][0][0], self.east, "by the east, and aside to the stop in the west")
        app.press("ctrl+z")
        app.until(lambda s: self.route(app)["ways"] and self.route(app)["ways"][0][0] < self.east)
        self.on(app, self.west)

    def test_the_charging_stops_and_a_way_after_them(self):
        app = self.open(car=CAR, carStart=75)
        app.press("2")
        planned = lambda s: (self.route(app)["plan"] or {}).get("stops")       # noqa: E731
        app.until(planned)
        self.assertEqual([s[0] for s in planned(None)], ["West Yard"])
        app.press("N")
        r = self.on(app, self.west)
        self.assertEqual((r["stops"], r["held"]), (["West Yard"], True))
        app.call("maps", "card", json.dumps({"name": "Mine", "lat": 60.4, "lng": 25.1}))
        app.until(lambda s: self.where(app)["place"])
        app.press("n")
        app.until(lambda s: len(self.route(app)["stops"]) == 2 and self.route(app)["ways"])
        self.fold(app)
        app.press("3")
        app.until(lambda s: self.route(app)["ways"] and planned(s))
        r = self.found(app)
        self.assertEqual((r["stops"], [s[0] for s in r["plan"]["stops"]]), (["Mine"], ["East Yard"]), "the user's own stays, the charging is proposed anew")
        app.press("ctrl+z")
        app.until(lambda s: len(self.route(app)["stops"]) == 2 and self.route(app)["ways"])
        self.assertEqual(self.route(app)["stops"], ["West Yard", "Mine"])

    def test_what_lets_go_of_it(self):
        app = self.open()
        app.press("2", "b")
        r = self.found(app, 3)
        self.assertEqual((r["index"], r["held"]), (0, False), "turned round")
        app.press("b")
        r = self.found(app, 3)
        self.assertEqual((r["index"], r["held"]), (1, True), "and back")
        app.press("m")
        r = self.found(app, 3)
        self.assertEqual((r["index"], r["held"]), (0, False), "by bike")
        app.press("m", "m")
        self.assertEqual(self.found(app, 3)["index"], 1)
        app.call("maps", "back")
        r = self.found(app)
        self.assertEqual((r["held"], len(r["others"][1])), (True, 2), "there by it, and back by the best")
        self.assertAlmostEqual(r["ways"][0][0], self.west + self.straight, delta=1500)
        app.press("Escape")
        app.call("maps", "way", *HERE, *THERE, "car")
        self.assertEqual(self.found(app, 3)["held"], False, "a route of its own")

    def test_a_way_there_is_no_more(self):
        app = self.open()
        app.press("2")
        self.again(app, lambda r: r.get("pick"))
        self.found(app, 3)
        self.asked.gone = True
        shutil.rmtree(app.home / ".cache/nightdrive/maps", ignore_errors=True)
        app.press("m")
        self.found(app, 2)
        app.press("m", "m")
        r = self.found(app, 2)
        self.assertEqual((r["index"], r["held"]), (0, False))
        self.assertTrue(any("isn't available any more" in t for t in app.state()["texts"]))

    def test_no_road_by_it_to_a_stop(self):
        app = self.open()
        app.press("2")
        self.asked.refuse = True
        self.stop(app, hold_service.WEST + 0.01)
        r = self.found(app)
        self.assertFalse(r["held"])
        self.assertEqual([m for m, _ in r["others"][1]], [self.west, self.east])

    def test_other_ways_stay_open_over_a_change(self):
        app = self.open()
        self.stop(app, 25.11)
        self.on(app, self.straight)
        self.fold(app)
        app.press("m")
        app.until(lambda s: self.route(app)["ways"] and self.route(app)["others"][1])
        r = self.route(app)
        self.assertEqual((r["mode"], r["others"][0], len(r["others"][1])), ("bike", True, 2), "asked for by bike too")

    def test_back_to_the_start_by_a_charging_stop(self):
        app = self.open(car=CAR, carStart=75)
        self.assertFalse(self.route(app)["held"])
        app.call("maps", "back")
        self.found(app)
        app.until(lambda s: (self.route(app)["plan"] or {}).get("stops"))
        app.press("N")
        app.until(lambda s: len(self.route(app)["stops"]) > 1 and self.route(app)["ways"])
        self.assertEqual([m for m, _ in self.route(app)["others"][1]], [self.west, self.east], "to the user's own destination, not the charger")

    def again(self, app, ready):
        """Its window opened anew, once what is to be in it is on the disk. Once a test: after two short ones the kit opens it empty"""
        disk = app.home / ".local/state/maps/place.json"
        app.until(lambda s: ready(json.loads(disk.read_text())["place"].get("route") or {}))
        app.proc.kill()
        app.proc.wait()
        app.start()

    def test_a_reopened_window(self):
        app = self.open()
        app.press("2")
        self.again(app, lambda r: r.get("pick"))
        r = self.found(app, 3)
        self.assertEqual((r["index"], r["held"]), (1, True))
        self.stop(app, hold_service.WEST + 0.01)
        self.on(app, self.west)

    def test_a_reopened_window_with_a_stop(self):
        app = self.open()
        app.press("2")
        self.stop(app, hold_service.WEST + 0.01)
        self.on(app, self.west)
        self.again(app, lambda r: r.get("stops"))
        r = self.on(app, self.west)
        self.assertEqual((r["held"], r["others"]), (True, [False, []]), "not known before they are asked for")
        self.fold(app)
        app.until(lambda s: self.route(app)["others"][1])
        self.assertEqual([m for m, _ in self.route(app)["others"][1]], [self.straight, self.east])


if __name__ == "__main__":
    unittest.main()
