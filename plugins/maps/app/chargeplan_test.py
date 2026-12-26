#!/usr/bin/env python3
"""The charging stops Maps proposes in its window (#6035): shown when the charge doesn't last the route, all added with one key and
back with Undo, changed with the least charges, and kept over a restart. Offscreen and without QtWebEngine, against the stand-ins
(lib/charge_service.py, route_service.py), whose way is as long again for each stop."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "plugins/maps/lib")]
import appkeys  # noqa: E402
import charge_service  # noqa: E402
import route_service  # noqa: E402

SMALL = {"name": "Small", "usable": 2, "use": 20, "plug": "ccs", "dc": 50, "ac": 11}     # the way takes some 27 % of it


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class ChargePlan(unittest.TestCase):
    def open(self, **settings):
        ways, self.routes = route_service.start(self)
        points, self.asked = charge_service.start(self)

        def fill(home, env):
            state = home / ".local/state/maps"
            state.mkdir(parents=True, exist_ok=True)
            folder = home / ".config/nightdrive/settings"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "maps.json").write_text(json.dumps({"homeAsked": True, "car": SMALL, "carStart": 35, "carLeastStop": 5, **settings}))
            at = {"view": {"lat": 60.17, "lng": 24.94, "zoom": 12}, "shade": ""}
            (state / "place.json").write_text(json.dumps({"closed": True, "tries": 0, "rest": at, "place": at, "at": 1}))
        app = appkeys.App("plugins/maps/app", fill, env={"QS_WEBENGINE": "", "MAPS_TRAFFIC": "", "MAPS_TESTS": "1", "MAPS_VALHALLA": ways, "MAPS_AFIR": points, "MAPS_PHOTON": "http://127.0.0.1:9", "MAPS_NOMINATIM": ways},
                          stays=("favourites.py watch", "--lang=en-POSIX"))
        self.addCleanup(app.close)
        app.until(lambda s: self.where(app).get("zoom"))
        app.call("maps", "way", *route_service.FROM, *route_service.TO, "car")
        app.until(lambda s: (self.route(app) or {}).get("charge"))
        return app

    def where(self, app):
        return json.loads(app.call("maps", "where"))

    def route(self, app):
        return self.where(app)["route"]

    def plan(self, app):
        """Once it has come"""
        app.until(lambda s: (self.route(app)["plan"] or {}).get("stops"))
        return self.route(app)["plan"]

    def has(self, app, start):
        texts = app.state()["texts"]
        self.assertTrue(any(t.startswith(start) for t in texts), (start, texts))

    def test_proposed_added_and_undone(self):
        app = self.open()
        plan = self.plan(app)
        (name, arrive, leave), = plan["stops"]
        self.assertEqual((self.route(app)["stops"], arrive, plan["trouble"]), ([], 8, ""), "the route is as it was")
        self.has(app, "1 stop, 6 min")
        self.has(app, "25 min with charging")
        self.assertNotIn(name, app.state()["texts"], "Charging is closed at first")
        # Opened by the keys, from the first way past the second
        app.press("Tab", *"jj", "Return")
        self.has(app, name)
        self.assertTrue(any(f"8 → {leave} % · 6 min" in t for t in app.state()["texts"]), app.state()["texts"])
        self.has(app, "About ")
        self.assertFalse(self.where(app)["chargers"]["on"], "only its own chargers are on the map")

        app.press("j")
        app.until(lambda s: self.route(app)["tile"])
        self.assertEqual((self.route(app)["tile"]["name"], self.where(app)["place"]), (name, None), "its tile on the map, not the card")
        self.assertTrue(self.where(app)["chargers"]["mark"], "picked on the map, with the layer off")
        app.press("j")
        self.assertEqual((self.route(app)["tile"], self.route(app)["row"]), (None, ["fold", "chargers"]))
        app.press("k")
        self.assertTrue(self.route(app)["tile"])
        app.press("S", "j")
        self.assertEqual((self.route(app)["tile"], self.route(app)["step"]), (None, 0), "on to the steps")

        app.press("N")
        app.until(lambda s: (self.route(app)["charge"] or {}).get("charging"))
        r = self.route(app)
        self.assertEqual((r["stops"], r["plan"], r["charge"]["at"]), ([name], None, [35, 8, plan["end"]]))
        self.assertEqual(r["charge"]["there"][1]["to"], leave)
        self.has(app, "Charging stop added")
        self.has(app, f"8 → {leave} %")
        self.has(app, f"Charge to {leave} %, about 6 min")
        self.has(app, "25 min")
        self.has(app, "5.3 km")
        app.press("ctrl+z")
        app.until(lambda s: self.route(app)["plan"])
        self.assertEqual(self.route(app)["stops"], [])

    def test_kept_over_a_restart_and_weighed_again(self):
        app = self.open(carWinter=10)
        (name, _, leave), = self.plan(app)["stops"]
        app.press("N")
        app.until(lambda s: (self.route(app)["charge"] or {}).get("charging"))
        app.until(lambda s: '"charge":{' in (app.home / ".local/state/maps/place.json").read_text().replace(" ", ""))
        app.proc.kill()
        app.proc.wait()
        app.start()
        app.until(lambda s: ((self.route(app) or {}).get("charge") or {}).get("charging"))
        self.assertEqual((self.route(app)["stops"], self.route(app)["charge"]["there"][1]["to"]), ([name], leave))
        texts = app.press("W")["texts"]             # in winter that isn't enough: the same stop, charged fuller there
        self.assertTrue(any(t == "25 min" or t.endswith("with charging") for t in texts), ("the charging there is counted, with a new plan or before it", texts))
        stop, = self.plan(app)["stops"]
        self.assertEqual((stop[0], stop[2] > leave), (name, True))
        self.has(app, "Update")
        app.press("N")
        app.until(lambda s: not self.route(app)["plan"] and self.route(app)["charge"])
        self.assertEqual((self.route(app)["stops"], self.route(app)["charge"]["there"][1]["to"]), ([name], stop[2]))
        self.has(app, "Charging updated")

    def test_the_least_charges_are_the_users(self):
        app = self.open()
        before = self.plan(app)
        app.call("maps", "openCar")
        app.press(*["Tab"] * 5, "ctrl+a", *"60", "Return")      # from the consumption: DC, AC, winter, its switch, at a charger
        self.has(app, "Give the least charge at a charger as 0 to 50 %")
        app.press("ctrl+a", *"5", "Tab", "ctrl+a", *"60", "Return")
        app.until(lambda s: (self.route(app)["plan"] or {}).get("end") not in (None, before["end"]))
        self.assertGreaterEqual(self.route(app)["plan"]["end"], 60)
        kept = json.loads((app.home / ".config/nightdrive/settings/maps.json").read_text())
        self.assertEqual((kept["carLeastStop"], kept["carLeastEnd"]), (5, 60))

    def test_charging_that_isnt_needed_any_more(self):
        app = self.open(carLeastStop=5)
        self.plan(app)
        app.press("N")
        app.until(lambda s: (self.route(app)["charge"] or {}).get("charging"))
        app.press(*[">"] * 8)           # 75 %: both parts of the way on that, but the charger is come to with 48 %
        app.call("maps", "openCar")
        app.press(*["Tab"] * 5, "ctrl+a", *"50", "Return")
        app.until(lambda s: "No need to charge on the way" in s["texts"])
        self.assertIn("Update", app.state()["texts"])
        app.press("N")
        app.until(lambda s: not self.route(app)["plan"] and self.route(app)["charge"])
        self.assertNotIn("there", self.route(app)["charge"])
        self.assertEqual(len(self.route(app)["stops"]), 1, "the stop is the user's to take away")

    def test_nothing_when_it_lasts_and_why_when_there_is_none(self):
        app = self.open(carStart=80)
        self.assertEqual((self.route(app)["plan"], self.asked), (None, []), "nothing is asked of the chargers' service")
        self.assertFalse(any("harging stop" in t or "with charging" in t or "Add stops" in t for t in app.state()["texts"]))
        app.press(*["<"] * 14)      # 10 %: no charger can be reached
        app.until(lambda s: (self.route(app)["plan"] or {}).get("trouble"))
        self.has(app, "No stops to propose")
        self.has(app, "No charging points on the way")
        app.press("N")
        self.assertEqual(self.route(app)["stops"], [])


if __name__ == "__main__":
    unittest.main()
