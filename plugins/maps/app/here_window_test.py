#!/usr/bin/env python3
"""Where this computer is, in Maps' window (Here.qml, #5994): the question before the first lookup, a Place's Wi-Fi without one, a
rough answer in words, and a route from here. GeoClue is made up (lib/geoclue_service.py); offscreen, without QtWebEngine."""
import importlib.util
import json
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "plugins/maps/lib")]
import appkeys  # noqa: E402
import geoclue_service  # noqa: E402
import route_service  # noqa: E402

HOME = {"name": "home", "wifi": ["Net"], "centre": {"lat": 60.1709, "lon": 24.9414, "radius": 150, "address": "Homestreet 5, Testby"}}
SPOT = (*route_service.TO, 40)
AT = {"view": {"lat": 65.0, "lng": 25.5, "zoom": 12}, "shade": ""}


@unittest.skipUnless(appkeys.available() and shutil.which("dbus-daemon") and importlib.util.find_spec("gi"), "needs Quickshell (qs), dbus-daemon and python3-gobject")
class Here(unittest.TestCase):
    def open(self, answers=(SPOT,), wifi="", **settings):
        base, self.routes = route_service.start(self)
        self.geoclue = geoclue_service.Service(answers)
        self.addCleanup(self.geoclue.close)

        def fill(home, env):
            conf, state = home / ".config/nightdrive", home / ".local/state/maps"
            (conf / "settings").mkdir(parents=True, exist_ok=True)
            state.mkdir(parents=True, exist_ok=True)
            (conf / "places.json").write_text(json.dumps({"places": [HOME]}))
            (conf / "settings/maps.json").write_text(json.dumps({"homeAsked": True, **settings}))
            (state / "place.json").write_text(json.dumps({"closed": True, "tries": 0, "rest": AT, "place": AT, "at": 1}))
        app = appkeys.App("plugins/maps/app", fill, env={"QS_WEBENGINE": "", "MAPS_VALHALLA": base, "MAPS_PHOTON": "http://127.0.0.1:9", "MAPS_NOMINATIM": base,
                                                         "NIGHTDRIVE_PLACES_WIFI": wifi, **self.geoclue.env}, stays=("favourites.py watch", "--lang=en-POSIX"))
        self.addCleanup(app.close)
        app.until(lambda s: len(s["nav"]) == 2 and self.where(app).get("zoom"))
        return app

    def where(self, app):
        return json.loads(app.call("maps", "where"))

    def here(self, app, **what):
        app.until(lambda s: not self.where(app)["here"]["busy"] and all(self.where(app)["here"][k] == v for k, v in what.items()))
        got = self.where(app)["here"]
        self.assertEqual({k: got[k] for k in what}, what)

    def kept(self, app):
        return json.loads((app.home / ".config/nightdrive/settings/maps.json").read_text()).get("locate")

    def at(self, app):
        w = self.where(app)
        return round(w["lat"], 3), round(w["lng"], 3)

    def test_asked_once_then_looked_up(self):
        app = self.open()
        app.press("L")
        app.until(lambda s: self.where(app)["here"]["asks"])
        self.assertTrue(any("networks around you go to " + self.where(app)["here"]["asks"] in t for t in app.state()["texts"]))
        app.press("Escape")
        self.here(app, asks="", shown=False)
        self.assertEqual((self.kept(app), self.geoclue.asked()), (None, []), "Esc is no answer")
        app.press("L")
        app.until(lambda s: self.where(app)["here"]["asks"])
        app.press("Return")
        self.here(app, shown=True, words="")
        self.assertEqual(self.at(app), (60.187, 24.927))
        self.assertTrue(self.kept(app))
        self.assertNotIn("60.18", json.dumps(self.where(app)["here"]))
        app.press("Escape")
        self.here(app, shown=False)
        app.press("L")
        self.here(app, shown=True, asks="")

    def test_no_is_kept(self):
        app = self.open()
        app.press("L")
        app.until(lambda s: self.where(app)["here"]["asks"])
        app.press("n")
        app.until(lambda s: "is off" in self.where(app)["here"]["words"])
        self.assertEqual((self.kept(app), self.geoclue.asked()), (False, []))
        app.press("ctrl+,", "l", "Escape", "L")
        self.here(app, shown=True, words="")

    def test_at_a_place_nothing_is_asked(self):
        app = self.open(wifi="Net")
        app.press("L")
        self.here(app, shown=True, place="home", asks="")
        self.assertEqual((self.at(app), self.geoclue.asked()), ((60.171, 24.941), []))

    def test_rough_or_not_known_is_said(self):
        app = self.open(answers=((61.0, 25.0, 25000),), locate=True)
        app.press("H")
        app.until(lambda s: self.where(app)["found"] == ["Current location"])
        app.press("Return")
        app.until(lambda s: "within 25 km" in self.where(app)["here"]["words"])
        self.assertIn("within 25 km", self.where(app)["here"]["words"])
        self.assertEqual(self.where(app)["route"]["picking"], "from", "no route begins somewhere in a circle of 25 km")
        app.press("Escape")
        self.geoclue.own.terminate()
        self.geoclue.own.wait()
        app.press("L")
        app.until(lambda s: "isn't installed" in self.where(app)["here"]["words"])
        self.here(app, shown=False)

    def test_a_route_from_here(self):
        app = self.open(locate=True)
        app.press("H")              # home, from where?
        app.until(lambda s: self.where(app)["found"] == ["Current location"])
        app.press("Return")
        app.until(lambda s: (self.where(app)["route"] or {}).get("ways"))
        r = self.where(app)["route"]
        self.assertEqual((r["from"], r["to"]), ("Current location", "Home"))
        ends = self.routes[-1][1]["locations"]
        self.assertAlmostEqual(ends[0]["lat"], SPOT[0], 4)
        self.assertFalse((app.home / ".local/state/maps/recents.json").exists(), "Recents hasn't where the user was")


if __name__ == "__main__":
    unittest.main()
