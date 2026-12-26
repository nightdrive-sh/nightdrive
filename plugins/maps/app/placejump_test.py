#!/usr/bin/env python3
"""⌘K in Maps (#6066): Home and Work, the favourites, the recent places and the kinds of service by a few letters, and what
nothing matches in the search. Offscreen and without QtWebEngine; the places are made up."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "plugins/maps/lib")]
import appkeys  # noqa: E402
import tile_service  # noqa: E402

LAT, LNG = tile_service.MIDDLE
HOME = {"name": "home", "wifi": [], "centre": {"lat": 60.1709, "lon": 24.9414, "radius": 150, "address": "Homestreet 5, Testby"}}
RECENTS = ("Oulu", "Turku", "Vaasa", "Lahti", "Pori", "Kotka", "Kuopio", "Joensuu", "Rauma", "Hanko")


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class PlaceJump(unittest.TestCase):
    def open(self, places=()):
        base, _ = tile_service.start(self)

        def fill(home, env):
            state = home / ".local/state/maps"
            state.mkdir(parents=True, exist_ok=True)
            settings = home / ".config/nightdrive/settings"
            settings.mkdir(parents=True, exist_ok=True)
            (settings / "maps.json").write_text('{"homeAsked": true}')      # address_test.py's
            (settings.parent / "places.json").write_text(json.dumps({"places": list(places)}))
            at = {"view": {"lat": LAT, "lng": LNG, "zoom": 14}, "shade": ""}
            (state / "place.json").write_text(json.dumps({"closed": True, "tries": 0, "rest": at, "place": at, "at": 1}))
            # Without ids nothing is asked of the services about them
            (state / "recents.json").write_text(json.dumps([
                {"id": "", "name": n, "kind": "City", "glyph": "map", "lat": 61 + i / 10, "lng": 24, "address": ["Finland"], "brief": "Finland", "zoom": 11}
                for i, n in enumerate(RECENTS)]))
        app = appkeys.App("plugins/maps/app", fill, env={"QS_WEBENGINE": "", "MAPS_TRAFFIC": "", "MAPS_TILES": base, "MAPS_NOMINATIM": base, "MAPS_PHOTON": "http://127.0.0.1:9",
                                                         "MAPS_VALHALLA": "http://127.0.0.1:9", "MAPS_AFIR": "http://127.0.0.1:9"},
                          stays=("favourites.py watch", "--lang=en-POSIX"))
        self.addCleanup(app.close)
        app.until(lambda s: self.where(app).get("zoom") and len(s["nav"]) == 8)       # Home, Work, five of Recents and its More…
        return app

    def where(self, app):
        return json.loads(app.call("maps", "where"))

    def place(self, app):
        return (self.where(app)["place"] or {}).get("name")

    def menu(self, app, words=""):
        """⌘K and the words typed: what the window says then"""
        app.press("ctrl+k", *words)
        return app.state()["texts"]

    def test_what_it_lists(self):
        app = self.open()
        self.assertNotIn("Go to a place or a kind of service", app.state()["texts"])
        texts = self.menu(app)
        for t in ("Go to a place or a kind of service", "Add home address"):
            self.assertIn(t, texts)
        app.press("ctrl+k")
        self.assertNotIn("Go to a place or a kind of service", app.state()["texts"], "⌘K again closes it")

    def test_a_recent_place(self):
        app = self.open()
        self.menu(app, "vaa")
        app.press("Return")
        self.assertEqual(self.place(app), "Vaasa")
        self.assertFalse(app.state()["field"], "the keys are the map's")
        self.menu(app, "hank")
        app.press("Return")
        self.assertEqual(self.place(app), "Hanko", "one past those listed")

    def test_a_favourite(self):
        app = self.open()
        app.press("4", "f", "ctrl+a", *"Granny", "Return")
        app.until(lambda s: "Granny" in [n["label"] for n in s["nav"]])
        app.press("Escape")
        self.assertIsNone(self.place(app))
        self.menu(app, "gra")
        app.press("Return")
        self.assertEqual((self.place(app), self.where(app)["favourite"]), ("Granny", "Granny"))

    def test_home(self):
        app = self.open([HOME])
        app.until(lambda s: s["nav"][0]["label"] == "Home")
        for words in ("hom", "koti"):
            self.menu(app, words)
            app.press("Return")
            self.assertEqual((self.where(app)["favourite"], self.where(app)["asking"]), ("Home", ""), words)
            app.press("Escape")

    def test_a_kind_by_its_name_and_in_finnish(self):
        app = self.open()
        for words, kind in (("petr", "fuel"), ("ravintola", "restaurant")):
            self.menu(app, words)
            app.press("Return")
            app.until(lambda s, kind=kind: (self.where(app)["services"] or {}).get("kind") == kind)
            self.assertEqual((self.where(app)["services"] or {}).get("kind"), kind, words)
            app.press("Escape")
        self.menu(app, "charg")
        app.press("Return")
        self.assertTrue(self.where(app)["chargers"]["on"])

    def test_what_nothing_matches_is_searched_for(self):
        app = self.open()
        self.assertIn("Search for “61.5, 23.77”", self.menu(app, "61.5, 23.77"))
        app.press("Return")
        app.until(lambda s: self.where(app)["found"] == ["61.50000, 23.77000"])
        self.assertEqual(self.where(app)["found"], ["61.50000, 23.77000"])
        self.assertTrue(app.state()["field"], "in the search, to go on typing")
        app.press("BackSpace", "Return")            # the cursor is at the words' end, none of them selected
        app.until(lambda s: self.place(app))
        self.assertEqual(self.place(app), "61.50000, 23.70000")

    def test_from_the_search_field(self):
        app = self.open()
        app.press("/", *"abc", "ctrl+k", *"tur", "Return")
        self.assertEqual(self.place(app), "Turku")

    def test_an_address_asked_for(self):
        app = self.open()
        self.menu(app, "work")
        app.press("Return")
        self.assertEqual(self.where(app)["asking"], "work")

    def test_a_routes_end(self):
        app = self.open()
        app.press("R")
        texts = self.menu(app, "restaurants")
        self.assertIn("Search for “restaurants”", texts, "no kinds as an end")
        app.press("ctrl+k", "ctrl+k", *"oulu", "Return")
        self.assertIn("Oulu", json.dumps(self.where(app)["route"]))
        self.assertIsNone(self.place(app), "the route has it, not the card")


if __name__ == "__main__":
    unittest.main()
