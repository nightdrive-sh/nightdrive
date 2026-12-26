#!/usr/bin/env python3
"""Services in Maps' window (#6009): a kind from the empty search's buttons or by its name, the list and its keys, Open now, the
area searched again, and Esc. Offscreen and without QtWebEngine, against a stand-in (lib/tile_service.py)."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "plugins/maps/lib")]
import appkeys  # noqa: E402
import tile_service  # noqa: E402

LAT, LNG = tile_service.MIDDLE


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Services(unittest.TestCase):
    def open(self, zoom=14):
        base, self.asked = tile_service.start(self)

        def fill(home, env):
            state = home / ".local/state/maps"
            state.mkdir(parents=True, exist_ok=True)
            settings = home / ".config/nightdrive/settings"
            settings.mkdir(parents=True, exist_ok=True)
            (settings / "maps.json").write_text('{"homeAsked": true}')      # address_test.py's
            at = {"view": {"lat": LAT, "lng": LNG, "zoom": zoom}, "shade": ""}
            (state / "place.json").write_text(json.dumps({"closed": True, "tries": 0, "rest": at, "place": at, "at": 1}))
        app = appkeys.App("plugins/maps/app", fill, env={"QS_WEBENGINE": "", "MAPS_TRAFFIC": "", "MAPS_TILES": base, "MAPS_NOMINATIM": base, "MAPS_PHOTON": "http://127.0.0.1:9"},
                          stays=("favourites.py watch", "--lang=en-POSIX"))
        self.addCleanup(app.close)
        app.until(lambda s: self.where(app).get("zoom"))
        return app

    def where(self, app):
        return json.loads(app.call("maps", "where"))

    def services(self, app):
        return self.where(app)["services"] or {}

    def found(self, app, *names):
        app.until(lambda s: self.services(app).get("names") == sorted(names) and not self.services(app)["busy"])
        self.assertEqual(self.services(app).get("names"), sorted(names))

    def test_a_kind_from_the_empty_search(self):
        app = self.open()
        app.press("/")
        texts = app.state()["texts"]
        self.assertIn("Restaurants", texts)
        self.assertIn("More…", texts)
        self.assertNotIn("Toilets", texts, "about two rows of them")
        self.assertEqual(self.asked, [], "nothing is asked before a kind is picked")
        app.press("Return")
        self.assertEqual(self.services(app), {}, "no button is picked by itself")
        # To More… at the end, and ⏎ leaves the arrows on the first one it brings
        app.press(*["Right"] * 9, "Return")
        texts = app.until(lambda s: "Toilets" in s["texts"])["texts"]
        self.assertIn("Less", texts)
        self.assertEqual(self.asked, [])
        app.press(*["Left"] * 9, "Right", "Right", "Down", "Down", "Return")       # restaurant, cafe, grocery, parking, fuel
        self.found(app, "Pump")
        texts = app.until(lambda s: "Open 24 hours" in s["texts"])["texts"]
        self.assertIn("1 found, by distance from the map's middle", texts)

    def test_the_most_used_come_first(self):
        app = self.open()
        app.press("/")
        app.press(*["Right"] * 5, "Return")
        self.found(app, "Pump")
        self.assertEqual(json.loads((app.home / ".local/state/maps/kinds.json").read_text()), {"fuel": 1})
        app.press("Escape", "/")
        app.until(lambda s: "More…" in s["texts"])
        self.assertNotIn("Toilets", app.state()["texts"], "short again")
        app.press("Right", "Return")
        self.found(app, "Pump")

    def test_the_list_its_card_and_open_now(self):
        app = self.open()
        app.call("maps", "kind", "restaurant")
        self.found(app, "Always", "Never", "Unknown", "Far")
        app.until(lambda s: "Hours unknown" in s["texts"])
        app.press("Tab", "j")
        app.until(lambda s: self.where(app)["place"])
        self.assertEqual((self.where(app)["place"]["name"], self.services(app)["mark"], self.where(app)["pin"]), ("Always", "Always", False), "its own mark, no pin")
        app.press("j")
        self.assertEqual(self.where(app)["place"]["name"], "Never")
        self.assertFalse((app.home / ".local/state/maps/recents.json").exists(), "those the keys go past aren't in Recents")
        app.press("O")
        self.found(app, "Always", "Unknown", "Far")
        self.assertEqual(self.services(app)["mark"], "Never", "the picked one stays on the map")
        app.press("d")
        self.found(app, "Always", "Unknown", "Far")
        app.press("Tab", "Escape")
        self.assertEqual((self.where(app)["place"], bool(self.services(app))), (None, True), "the card first")
        app.press("Escape")
        self.assertEqual(self.services(app), {})
        self.assertIn("Favourites", app.state()["texts"])

    def test_the_area_again(self):
        app = self.open()
        app.call("maps", "kind", "restaurant")
        self.found(app, "Always", "Never", "Unknown", "Far")
        count = len(self.asked)
        app.press("a")
        self.assertFalse(self.services(app)["moved"])
        app.call("maps", "go", str(LAT + 0.06), str(LNG), "14")
        app.until(lambda s: self.services(app)["moved"])
        self.assertIn("Search this area", app.state()["texts"])
        self.assertEqual(len(self.asked), count, "nothing is asked as the map moves")
        app.press("a")
        self.found(app)
        self.assertGreater(len(self.asked), count)
        self.assertTrue(any(t.startswith("None here") for t in app.state()["texts"]))

    def test_too_large_an_area(self):
        app = self.open(zoom=9)
        app.call("maps", "kind", "restaurant")
        app.until(lambda s: self.services(app).get("tooWide"))
        self.assertIn("The area is too large. Zoom in to search.", app.state()["texts"])
        self.assertEqual(self.asked, [])
        app.press("a")
        self.found(app, "Always", "Never", "Unknown", "Far")
        self.assertFalse(self.services(app)["tooWide"])

    def test_by_its_name(self):
        app = self.open()
        for words, first in (("huoltoasema", "Petrol stations"), ("bensa", "Petrol stations"), ("Restaurant", "Restaurants"), ("ravin", "Restaurants")):
            app.press("/")
            app.press(*words)
            app.until(lambda s: self.where(app)["found"][:1] == [first])
            self.assertEqual(self.where(app)["found"][:1], [first], words)
            app.press("Escape")
        app.press("/", *"bensa")
        app.press("Return")
        self.found(app, "Pump")

    def test_charging_points_are_their_layer(self):
        app = self.open()
        app.call("maps", "kind", "charging")
        self.assertTrue(self.where(app)["chargers"]["on"])
        self.assertEqual(self.services(app), {})

    def test_kept_over_a_restart_and_ended_by_a_route(self):
        app = self.open()
        app.call("maps", "kind", "fuel")
        self.found(app, "Pump")
        app.until(lambda s: '"service":"fuel"' in (app.home / ".local/state/maps/place.json").read_text().replace(" ", ""))
        app.proc.kill()
        app.proc.wait()
        app.start()
        self.found(app, "Pump")
        app.press("R")
        self.assertEqual((self.services(app), self.where(app)["route"]["picking"]), ({}, "to"))

    def test_a_wider_window_shows_more(self):
        app = self.open()
        app.resize(700)
        app.call("maps", "kind", "fuel")
        self.found(app, "Pump")
        self.assertFalse(self.services(app)["moved"])
        app.resize(1900)
        app.until(lambda s: self.services(app)["moved"])
        self.assertTrue(self.services(app)["moved"])

    def test_the_way_home_has_the_sidebar(self):
        app = self.open()
        app.call("maps", "way", str(LAT), str(LNG), str(LAT + 0.01), str(LNG), "car")
        app.call("maps", "kind", "fuel")
        self.found(app, "Pump")
        app.press("Tab", "j")
        app.until(lambda s: self.where(app)["place"])
        app.press("Tab", "R")       # the route has a start already: nothing is asked for
        self.assertEqual((self.services(app), self.where(app)["route"]["picking"]), ({}, ""))

    def test_a_failure_and_again(self):
        app = self.open()
        self.asked.refuse = ("/new",)
        app.call("maps", "kind", "fuel")
        app.until(lambda s: self.services(app).get("trouble"))
        self.assertTrue(any("503" in t for t in app.state()["texts"]))
        self.asked.refuse = ()
        app.press("ctrl+r")
        self.found(app, "Pump")


if __name__ == "__main__":
    unittest.main()
