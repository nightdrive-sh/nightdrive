#!/usr/bin/env python3
"""Home and Work asked for in Maps' window (HomeWorkCard.qml, #5988): once, skipped for good, given, changed, taken away and
undone, and a route home. Offscreen and without QtWebEngine; the places it finds are coordinates and favourites, off the net."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "plugins/maps/lib")]
import appkeys  # noqa: E402
import route_service  # noqa: E402

CAFE = {"id": "", "name": "Test Café", "kind": "Café", "glyph": "coffee", "lat": 60.1868, "lng": 24.9271, "address": ["Testikatu 1", "Testby"],
        "full": ["Testikatu 1", "Testby"], "brief": "Testikatu 1, Testby", "cc": "fi", "zoom": 16.5, "box": None}
HOME = {"name": "home", "wifi": ["Net"], "centre": {"lat": 60.1709, "lon": 24.9414, "radius": 150, "address": "Homestreet 5, Testby"}}


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Address(unittest.TestCase):
    def open(self, places=(), used=False, settings=None, tests=False):
        base, self.asked = route_service.start(self)

        def fill(home, env):
            conf = home / ".config/nightdrive"
            (conf / "settings").mkdir(parents=True, exist_ok=True)
            if places:
                (conf / "places.json").write_text(json.dumps({"places": list(places)}))
            if settings:
                (conf / "settings/maps.json").write_text(json.dumps(settings))
            subprocess.run([sys.executable, ROOT / "plugins/maps/lib/favourites.py", "save"], input=json.dumps(CAFE), text=True, check=True,
                           stdout=subprocess.DEVNULL, env={"PATH": "/usr/bin:/bin", "HOME": str(home)})
            if used:
                at = {"view": {"lat": 65.0, "lng": 25.5, "zoom": 12}, "shade": ""}
                (home / ".local/state/maps").mkdir(parents=True, exist_ok=True)
                (home / ".local/state/maps/place.json").write_text(json.dumps({"closed": True, "tries": 0, "rest": at, "place": at, "at": 1}))
        app = appkeys.App("plugins/maps/app", fill, env={"QS_WEBENGINE": "", "MAPS_TRAFFIC": "", "TZ": "Asia/Kolkata", "MAPS_VALHALLA": base, "MAPS_PHOTON": "http://127.0.0.1:9",
                                                         "MAPS_NOMINATIM": base, "MAPS_TESTS": "1" if tests else ""}, stays=("favourites.py watch", "--lang=en-POSIX"))
        self.addCleanup(app.close)
        app.until(lambda s: len(s["nav"]) == 3 and self.where(app).get("zoom"))
        return app

    def where(self, app):
        return json.loads(app.call("maps", "where"))

    def asks(self, app, which):
        app.until(lambda s: self.where(app)["asking"] == which)
        self.assertEqual(self.where(app)["asking"], which)

    def names(self, app):
        return [n["label"] for n in app.state()["nav"]]

    def kept(self, app):
        f = app.home / ".config/nightdrive/places.json"
        return {p["name"]: p.get("centre") for p in json.loads(f.read_text())["places"]} if f.exists() else {}

    def test_a_first_start_asks_for_both(self):
        app = self.open()
        self.asks(app, "home")
        self.assertIn("Where do you live?", app.state()["texts"])
        self.assertFalse(any("Current address" in x for x in app.state()["texts"]), "there is none")
        self.assertTrue(app.state()["field"], "ready to type in")
        self.assertAlmostEqual(self.where(app)["lat"], 22.5, 0, "the time zone's city, as there is no home yet")
        app.press(*"60.1709, 24.9414", "Return")
        self.asks(app, "work")
        self.assertIn("Where do you work?", app.state()["texts"])
        app.until(lambda s: "Home" in self.names(app))
        self.assertAlmostEqual(self.where(app)["lat"], 60.1709, 3, "the map goes there")
        app.press(*"test caf")
        app.until(lambda s: self.where(app)["found"] == ["Test Café"])
        app.press("Return")
        app.until(lambda s: self.names(app)[:2] == ["Home", "Work"])
        self.assertEqual(self.names(app), ["Home", "Work", "Test Café"])
        self.assertEqual(self.where(app)["asking"], "")
        self.assertFalse(app.state()["field"], "the keys are the map's again")
        kept = self.kept(app)
        self.assertEqual((kept["Home"].get("address"), kept["Work"]["address"]), ("60.17090, 24.94140", "Testikatu 1, Testby"))
        app.press("ctrl+z")
        app.until(lambda s: self.names(app)[1] == "Add work address")
        self.assertEqual(list(self.kept(app)), ["Home"])

    def test_skipped_it_stays_away(self):
        app = self.open(used=True)
        self.asks(app, "home")
        app.press(*"x", "Escape")
        self.asks(app, "home")          # Esc took the letter
        app.press("Escape")
        self.asks(app, "work")
        app.press("Escape")
        self.assertEqual((self.where(app)["asking"], self.kept(app)), ("", {}))
        app.until(lambda s: (app.home / ".config/nightdrive/settings/maps.json").is_file())
        app.proc.kill()
        app.proc.wait()
        app.start()
        app.until(lambda s: len(s["nav"]) == 3 and self.where(app).get("zoom"))
        app.state(800)
        self.assertEqual(self.where(app)["asking"], "")
        self.assertEqual(self.names(app)[:2], ["Add home address", "Add work address"])
        # The row: the keys stop on it, ⏎ asks
        app.press("3", "Tab", "k")
        self.assertEqual(self.where(app)["asking"], "")
        app.press("Return")
        self.asks(app, "work")
        app.press("Escape", "ctrl+,", "Return")
        self.asks(app, "home")          # and from the settings

    def test_a_home_there_is_opened_at_and_not_asked_for(self):
        app = self.open([HOME])
        self.asks(app, "work")
        at = self.where(app)
        self.assertEqual((round(at["lat"], 4), round(at["lng"], 4)), (60.1709, 24.9414), "not the time zone's city")
        app.call("maps", "card", json.dumps(CAFE))
        app.until(lambda s: self.where(app)["place"])
        self.assertEqual(self.where(app)["asking"], "", "a place's card comes instead")
        app.press("Escape")
        self.asks(app, "work")
        app.press("Escape")             # with the keys on the map
        self.assertEqual(self.where(app)["asking"], "")

    def test_one_picked_meanwhile_leaves_the_other_to_come(self):
        app = self.open()
        self.asks(app, "home")
        app.call("maps", "address", "work")
        self.asks(app, "work")
        app.press("Escape")
        self.asks(app, "home")

    def test_changed_taken_away_and_undone(self):
        app = self.open([HOME], used=True, settings={"homeAsked": True})
        app.press("1")
        app.until(lambda s: self.where(app)["favourite"] == "Home")
        self.assertEqual(self.where(app)["place"]["address"], ["Homestreet 5, Testby"])
        app.press("f")
        self.asks(app, "home")
        self.assertTrue(any("Current address: Homestreet 5, Testby" in t for t in app.state()["texts"]))
        app.press(*"test caf")
        app.until(lambda s: self.where(app)["found"] == ["Test Café"])
        app.press("Return")
        app.until(lambda s: self.kept(app)["home"]["lat"] == 60.1868)
        self.assertEqual(self.kept(app)["home"]["address"], "Testikatu 1, Testby")
        app.press("ctrl+z")
        app.until(lambda s: self.kept(app)["home"] == HOME["centre"])
        app.until(lambda s: self.names(app)[0] == "Home")
        app.press("1", "Tab", "d")
        app.until(lambda s: self.names(app)[0] == "Add home address")
        self.assertEqual(self.kept(app), {"home": None}, "its networks stay")
        app.press("ctrl+z")
        app.until(lambda s: self.names(app)[0] == "Home")
        self.assertEqual(self.kept(app)["home"], HOME["centre"])

    def test_a_picked_favourite_is_its_own_mark(self):
        app = self.open([HOME], used=True, settings={"homeAsked": True})
        look = lambda: [self.where(app)[k] for k in ("picked", "pin", "marks")]     # noqa: E731
        self.assertEqual(look(), ["", False, ["Home", "Test Café"]])
        for key in "13":                # Home, then past Work, which has no address, the café
            app.press(key)
            app.until(lambda s: self.where(app)["place"])
            picked, pin, marks = look()
            self.assertTrue(picked)
            self.assertEqual((pin, marks), (False, ["Home", "Test Café"]))
        app.call("maps", "card", json.dumps({**CAFE, "name": "Elsewhere", "lat": 60.19}))
        app.until(lambda s: self.where(app)["pin"])
        self.assertEqual(look()[:2], ["", True], "one without a mark has the pin")

    def test_a_marks_menu_and_the_panel_remove_and_undo(self):
        app = self.open([HOME], used=True, settings={"homeAsked": True}, tests=True)
        both = ["Home", "Test Café"]
        marks = lambda: self.where(app)["marks"]        # noqa: E731

        def shows(*words):
            app.until(lambda s: set(words) <= set(s["texts"]))
            self.assertLessEqual(set(words), set(app.state()["texts"]))

        def undone():
            app.press("ctrl+z")
            app.until(lambda s: marks() == both)
            self.assertEqual(marks(), both)
        app.call("maps", "markMenu", "Test Café")
        shows("Edit name, icon and note", "Use for reminders", "Remove from Favourites")
        self.assertIsNone(self.where(app)["place"], "the menu alone, without the card")
        app.press("Down", "Down", "Return")
        app.until(lambda s: marks() == ["Home"])
        self.assertEqual(marks(), ["Home"])
        undone()
        app.call("maps", "markMenu", "Home")
        shows("Change address", "Remove address")
        app.press("Down", "Return")
        app.until(lambda s: marks() == ["Test Café"])
        self.assertEqual(marks(), ["Test Café"])
        undone()
        app.call("maps", "markMenu", "Test Café")
        app.press("Return")
        shows("Edit favourite", "Remove")
        app.call("maps", "panelRemove")
        app.until(lambda s: marks() == ["Home"])
        self.assertEqual(marks(), ["Home"])
        undone()
        self.assertNotIn("Edit favourite", app.state()["texts"])
        app.press("3", "f", "End", *"xyz")
        app.call("maps", "panelRemove")
        app.until(lambda s: marks() == ["Home"])
        undone()
        shows("Edit favourite", "Test Caféxyz")         # what was written and not saved is back too
        app.press("Escape", "3")
        shows("Favourite · Café", "Edit")
        # An end of a route being picked: the mark is that end, with no menu
        app.press("Escape", "shift+r")
        app.until(lambda s: (self.where(app)["route"] or {}).get("picking"))
        app.call("maps", "markMenu", "Test Café")
        ends = lambda: [(self.where(app)["route"] or {}).get(k) for k in ("from", "to")]        # noqa: E731
        app.until(lambda s: "Test Café" in ends())
        self.assertIn("Test Café", ends())
        self.assertNotIn("Remove from Favourites", app.state()["texts"])

    def test_found_in_finnish_and_a_route_home(self):
        app = self.open([HOME], used=True, settings={"homeAsked": True})
        app.press("ctrl+f", *"kot")
        app.until(lambda s: self.where(app)["found"] == ["Home"])
        app.press("ctrl+a", "BackSpace", "Escape")
        app.press("R")
        app.until(lambda s: self.where(app)["found"] == ["Home"])       # where to: the empty field offers it
        app.press("Return")
        app.until(lambda s: self.where(app)["route"]["picking"] == "from")
        self.assertEqual((self.where(app)["route"]["to"], self.where(app)["found"]), ("Home", ["My location"]), "not both ends")
        app.press("Escape", "Escape")
        self.assertIsNone(self.where(app)["route"])
        app.press("3", "H")             # from the café's card
        app.until(lambda s: (self.where(app)["route"] or {}).get("ways"))
        r = self.where(app)["route"]
        self.assertEqual((r["from"], r["to"]), ("Test Café", "Home"))


if __name__ == "__main__":
    unittest.main()
