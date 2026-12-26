#!/usr/bin/env python3
"""The user's electric car in Maps' window (#6016): picked from the list, its numbers changed, the charge on a route by the keys,
and taken away again. Offscreen and without QtWebEngine, against a stand-in for the services (lib/route_service.py)."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "plugins/maps/lib")]
import appkeys  # noqa: E402
import route_service  # noqa: E402

BATTERY = chr(int(re.search(r'"battery-warning": (\d+)', (ROOT / "config/quickshell/Icons.qml").read_text())[1]))
SMALL = {"name": "Small", "usable": 2, "use": 20, "plug": "ccs", "dc": 50, "ac": 11}     # the route takes some 27 % of it


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Car(unittest.TestCase):
    def open(self, **settings):
        base, _ = route_service.start(self)

        def fill(home, env):
            state = home / ".local/state/maps"
            state.mkdir(parents=True, exist_ok=True)
            folder = home / ".config/nightdrive/settings"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "maps.json").write_text(json.dumps({"homeAsked": True, **settings}))
            at = {"view": {"lat": 60.17, "lng": 24.94, "zoom": 12}, "shade": ""}
            (state / "place.json").write_text(json.dumps({"closed": True, "tries": 0, "rest": at, "place": at, "at": 1}))
        app = appkeys.App("plugins/maps/app", fill, env={"QS_WEBENGINE": "", "MAPS_TRAFFIC": "", "MAPS_TESTS": "1", "MAPS_VALHALLA": base, "MAPS_AFIR": "http://127.0.0.1:9", "MAPS_PHOTON": "http://127.0.0.1:9", "MAPS_NOMINATIM": base},
                          stays=("favourites.py watch", "--lang=en-POSIX"))
        self.addCleanup(app.close)
        app.until(lambda s: json.loads(app.call("maps", "where")).get("zoom"))
        return app

    def kept(self, app):
        return json.loads((app.home / ".config/nightdrive/settings/maps.json").read_text())

    def charge(self, app):
        return json.loads(app.call("maps", "where"))["route"]["charge"]

    def texts(self, app):
        return app.state()["texts"]

    def reds(self, app):
        """How many red batteries (NeedsCharge.qml) show"""
        return self.texts(app).count(BATTERY)

    def test_picked_from_the_list_and_changed(self):
        app = self.open()
        app.press("ctrl+,", "y")
        app.press(*"kia ev9 gt-line")
        self.assertIn("Kia EV9 99.8 kWh GT-Line AWD", self.texts(app))
        app.press("Return")
        self.assertIn("Usable battery", self.texts(app))
        app.press(*"23,5", "Return")            # the consumption is ready to be written over
        app.until(lambda s: "car" in self.kept(app))
        self.assertEqual(self.kept(app)["car"], {"name": "Kia EV9 99.8 kWh GT-Line AWD", "usable": 96, "use": 23.5, "plug": "ccs", "dc": 210, "ac": 11})

    def test_undo_brings_all_of_it_back(self):
        app = self.open(car=SMALL)
        app.call("maps", "openCar")
        app.press("Tab", "Tab", "Tab", "ctrl+a", *"60", "Tab", "Space", "Return")
        app.until(lambda s: self.kept(app).get("carWinter") == 60)
        self.assertTrue(self.kept(app)["carWinterOn"])
        app.press("ctrl+z")
        app.until(lambda s: "carWinter" not in self.kept(app))
        self.assertEqual(self.kept(app), {"homeAsked": True, "car": SMALL})

    def test_what_is_written_stays_while_the_list_is_open(self):
        app = self.open()
        app.call("maps", "openCar")
        app.press(*"zzz", "Return", *"60")
        app.call("maps", "openCarList")
        app.press("Escape")
        self.assertIn("Usable battery", self.texts(app), "back to the numbers, not out")

    def test_one_written_by_hand_needs_its_numbers(self):
        app = self.open()
        app.call("maps", "openCar")
        app.press(*"zzz", "Return")
        self.assertIn("Name", self.texts(app))
        app.press("Return")
        self.assertIn("Give the usable battery in kWh", self.texts(app))
        app.press(*"60", "Tab", *"18", "Return")
        app.until(lambda s: "car" in self.kept(app))
        self.assertEqual(self.kept(app)["car"], {"name": "zzz", "usable": 60, "use": 18, "plug": "ccs", "dc": 0, "ac": 0})

    def test_the_charge_on_a_route(self):
        app = self.open(car=SMALL)
        app.call("maps", "way", *route_service.FROM, *route_service.TO, "car")
        app.until(lambda s: (json.loads(app.call("maps", "where"))["route"] or {}).get("charge"))
        self.assertEqual(self.charge(app), {"at": [80, 53], "out": None})
        for t in ("Charging", "About 53 % on arrival", "~53 %"):
            self.assertIn(t, self.texts(app))
        self.assertNotIn("At the start", self.texts(app))
        self.assertEqual(self.reds(app), 0)
        app.press("Tab", *"jj", "Return", "Tab")        # past the other way: Charging opened
        self.assertIn("At the start", self.texts(app))
        self.assertIn("80 %", self.texts(app))
        app.press("<")
        app.until(lambda s: self.charge(app)["at"][0] == 75)
        app.press("W")
        app.until(lambda s: self.charge(app)["at"] == [75, 42])
        self.assertIn("About 42 % on arrival", self.texts(app))
        app.press("Tab", *["<"] * 10)
        app.until(lambda s: self.charge(app)["at"] == [25, None])
        shown = self.texts(app)
        self.assertEqual(self.reds(app), 3, "at the destination and on both ways, a red battery in place of words")
        self.assertFalse(any("harge: about" in t or "No charge" in t or "winter" in t for t in shown), shown)
        app.press("S")
        self.assertTrue(any(t.startswith("The charge runs out on this stretch, about 2.0 km") for t in self.texts(app)))
        self.assertEqual((self.kept(app)["carStart"], self.kept(app)["carWinterOn"]), (25, True), "kept for the next drive")
        app.press("m")
        app.until(lambda s: json.loads(app.call("maps", "where"))["route"]["mode"] == "bike")
        self.assertNotIn("Charging", self.texts(app))
        self.assertEqual(self.reds(app), 0)


if __name__ == "__main__":
    unittest.main()
