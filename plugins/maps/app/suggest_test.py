#!/usr/bin/env python3
"""A stop suggested on the open route in Maps' window (#6062): its buttons' keys, the tile, Change, Accept and Undo, what is said when there
is none, and a cafe beside the charger the car stops at. Offscreen and without QtWebEngine, against the stand-ins (lib/tile_service.py,
route_service.py, charge_service.py), whose way across Helsinki is as long again for each stop."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "plugins/maps/lib")]
import appkeys  # noqa: E402
import charge_service  # noqa: E402
import route_service  # noqa: E402
import tile_service  # noqa: E402

SMALL = {"name": "Small", "usable": 2, "use": 20, "plug": "ccs", "dc": 50, "ac": 11}     # chargeplan_test.py's
OPEN = {"opening_hours": "24/7"}


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Suggest(unittest.TestCase):
    def open(self, **settings):
        ways, self.routes = route_service.start(self)
        points, self.points = charge_service.start(self)
        tiles, self.tiles = tile_service.start(self)
        self.tiles.places = [("N1", "cafe", "Corner", 600, 0, OPEN), ("N2", "cafe", "Second", 800, -150, {}), ("N3", "cafe", "Shut", 650, 0, {"opening_hours": "Mo-Su off"})]
        # Without the charger at the very start, where one doesn't eat
        self.points.locations = [f for f in self.points.locations if abs(f["geometry"]["coordinates"][1] - charge_service.STOCKMANN[0]) > 0.001]

        def fill(home, env):
            state = home / ".local/state/maps"
            state.mkdir(parents=True, exist_ok=True)
            folder = home / ".config/nightdrive/settings"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "maps.json").write_text(json.dumps({"homeAsked": True, **settings}))
            at = {"view": {"lat": 60.17, "lng": 24.94, "zoom": 12}, "shade": ""}
            (state / "place.json").write_text(json.dumps({"closed": True, "tries": 0, "rest": at, "place": at, "at": 1}))
        app = appkeys.App("plugins/maps/app", fill, env={"QS_WEBENGINE": "", "MAPS_TRAFFIC": "", "MAPS_TESTS": "1", "MAPS_VALHALLA": ways, "MAPS_AFIR": points, "MAPS_TILES": tiles, "MAPS_NOMINATIM": tiles, "MAPS_PHOTON": "http://127.0.0.1:9"},
                          stays=("favourites.py watch", "--lang=en-POSIX"))
        self.addCleanup(app.close)
        app.until(lambda s: self.where(app).get("zoom"))
        app.call("maps", "way", *route_service.FROM, *route_service.TO, "car")
        app.until(lambda s: (self.route(app) or {}).get("ways"))
        return app

    def where(self, app):
        return json.loads(app.call("maps", "where"))

    def route(self, app):
        return self.where(app)["route"]

    def told(self, app):
        """The suggestion, once it has come (or why there is none)"""
        app.until(lambda s: (lambda d: not d["busy"] and (d["place"] or d["trouble"]))(self.route(app)["suggested"]))
        return self.route(app)["suggested"]

    def has(self, app, start):
        texts = app.state()["texts"]
        self.assertTrue(any(t.startswith(start) for t in texts), (start, texts))

    def test_suggested_changed_accepted_and_undone(self):
        app = self.open()
        for label in ("Charge", "Food", "Cafe"):
            self.has(app, label)
        self.assertEqual([a for a in self.tiles if a[0].startswith("/new")], [], "nothing is looked for before a press")
        app.press("K")
        d = self.told(app)
        self.assertEqual((d["kind"], d["place"]["name"], d["place"]["rough"], [o["name"] for o in d["others"]]), ("cafe", "Corner", False, ["Second"]))
        self.assertEqual(self.route(app)["stops"], [], "only a proposal")
        self.has(app, "Open 24 hours")
        self.has(app, "Extra time")
        # Another by the menu
        app.press("X")
        app.until(lambda s: "Instead of Corner" in s["texts"])
        app.press("Return")
        app.until(lambda s: (self.route(app)["suggested"]["place"] or {}).get("name") == "Second" and not self.route(app)["suggested"]["place"]["rough"])
        self.has(app, "Opening hours unknown")
        # Nothing earlier: said, and the open one stays
        app.press(",")
        app.until(lambda s: any(t.startswith("No cafes found earlier") for t in s["texts"]))
        self.assertEqual(self.route(app)["suggested"]["place"]["name"], "Second")
        app.press("n")
        app.until(lambda s: self.route(app)["ways"] and self.route(app)["stops"])
        r = self.route(app)
        self.assertEqual((r["stops"], r["suggested"]["place"], r["suggested"]["kind"]), (["Second"], None, ""))
        self.has(app, "Second added as stop B")
        app.press("ctrl+z")
        app.until(lambda s: not self.route(app)["stops"])

        # Esc closes the tile alone, and then the route
        app.press("K")
        self.told(app)
        app.press("Escape")
        r = self.route(app)
        self.assertEqual((r["suggested"]["place"], bool(r["ways"])), (None, True))
        app.press("Escape")
        self.assertIsNone(self.route(app))
        self.assertNotRegex(app.output(), r"TypeError|ReferenceError|Binding loop|Unable to assign|is not a function")

    def test_none_and_a_failure_are_said(self):
        app = self.open()
        app.press("F")
        self.assertEqual(self.told(app)["trouble"], "No restaurants found near the route.")
        self.has(app, "No restaurants found near the route.")
        for f in (app.home / ".cache/nightdrive/maps/services").rglob("*.json"):
            f.unlink()
        self.tiles.refuse = ("/new",)
        app.press("K")
        app.until(lambda s: "503" in self.route(app)["suggested"]["trouble"])
        app.until(lambda s: any("503" in t for t in s["texts"]))        # not that there are none
        # On foot there is nothing to charge
        self.tiles.refuse = ()
        app.press("m", "m")
        app.until(lambda s: self.route(app)["mode"] == "foot" and self.route(app)["ways"])
        self.assertNotIn("Charge", app.state()["texts"])
        self.assertEqual(self.route(app)["suggested"]["trouble"], "")

    def test_a_fast_charger_without_a_car(self):
        app = self.open()
        app.press("E")
        d = self.told(app)
        self.assertEqual((d["kind"], d["place"]["rough"]), ("charge", False))
        self.assertTrue(self.where(app)["chargers"]["mark"], "it is marked on the map, with the layer off")
        self.assertFalse(self.where(app)["chargers"]["on"])
        app.press("n")
        app.until(lambda s: self.route(app)["stops"] and self.route(app)["ways"])
        self.assertEqual(self.route(app)["stops"], [d["place"]["name"]])

    def test_a_car_whose_charge_lasts_is_charged_there(self):
        app = self.open(car=SMALL, carStart=75)
        self.assertIsNone(self.route(app)["plan"])
        app.press("E")
        d = self.told(app)
        self.has(app, "Charging ")
        # Another, accepted before the route service has told of it: charged at as well
        self.routes.refuse = (429, {})
        app.press("X")
        app.until(lambda s: any(t.startswith("Instead of ") for t in s["texts"]))
        app.press("Return")
        app.until(lambda s: self.route(app)["suggested"]["place"]["name"] != d["place"]["name"])
        d = self.route(app)["suggested"]
        self.has(app, "Charging ")
        self.routes.refuse = None
        app.press("n")
        app.until(lambda s: (self.route(app)["charge"] or {}).get("charging"))
        self.assertEqual((self.route(app)["stops"], self.route(app)["charge"]["there"][1]["to"]), ([d["place"]["name"]], 80))

    def test_the_charge_lasts_after_all_while_it_waits(self):
        app = self.open(car=SMALL, carStart=35, carLeastStop=5)
        app.until(lambda s: self.route(app)["plan"]["stops"])
        app.press("<", "K")         # a plan by another charge is on its way
        app.press(*[">"] * 9)
        d = self.told(app)
        self.assertEqual((self.route(app)["plan"], d["kind"], d["place"]["charge"]), (None, "cafe", None))

    def test_a_charge_that_no_longer_lasts_takes_the_suggestion_away(self):
        app = self.open(car=SMALL, carStart=75, carLeastStop=5)
        app.press("K")
        self.told(app)
        app.press("<")
        self.assertTrue(self.route(app)["suggested"]["place"], "it lasts yet: nothing changes for it")
        app.press(*["<"] * 7)
        app.until(lambda s: (self.route(app)["plan"] or {}).get("stops"))
        self.assertIsNone(self.route(app)["suggested"]["place"], "it was told by a trip with no charging")

    def test_beside_the_charger(self):
        app = self.open(car=SMALL, carStart=35, carLeastStop=5)
        app.press("E")          # the plan's own, worked out first
        app.until(lambda s: self.route(app)["tile"])
        charger = self.route(app)["tile"]["name"]
        app.press("K")
        d = self.told(app)
        self.assertEqual((d["place"]["name"], d["place"]["charge"], d["place"]["more"]), ("Corner", charger, 0))
        self.assertIsNone(self.route(app)["tile"], "one tile at a time")
        self.assertTrue(any(t.startswith("Charging ") and "cafe" in t and t.endswith("away") for t in app.state()["texts"]), app.state()["texts"])
        app.press("n")
        app.until(lambda s: (self.route(app)["charge"] or {}).get("charging"))
        r = self.route(app)
        self.assertEqual((r["stops"], [n[:2] for n in r["nears"]]), ([charger], [[charger, "Corner"]]), "one stop, for both")
        self.has(app, f"{charger} added, with Corner")

        # On the route already, another is taken with the same stop, and Undo gives the first back
        app.press("K")
        d = self.told(app)
        self.assertEqual(d["place"]["charge"], charger)
        app.press("X")
        app.until(lambda s: any(t.startswith("Instead of ") for t in s["texts"]))
        app.press("Return", "n")
        app.until(lambda s: self.route(app)["nears"] and self.route(app)["nears"][0][1] != "Corner")
        self.assertEqual(self.route(app)["stops"], [charger])
        app.press("ctrl+z")
        app.until(lambda s: self.route(app)["nears"] and self.route(app)["nears"][0][1] == "Corner" and self.route(app)["charge"])
        # Kept over a restart
        app.until(lambda s: '"near":{' in (app.home / ".local/state/maps/place.json").read_text().replace(" ", ""))
        app.proc.kill()
        app.proc.wait()
        app.start()
        app.until(lambda s: (self.route(app) or {}).get("nears"))
        self.assertEqual(self.route(app)["nears"][0][1], "Corner")


if __name__ == "__main__":
    unittest.main()
