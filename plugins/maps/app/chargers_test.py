#!/usr/bin/env python3
"""Charging points in Maps' window (#5980): the layer and its filter by the keys, kept over a restart, a card's free ones and
price; those along a route are in routeside_test.py. Offscreen and without QtWebEngine, against stand-ins (lib/charge_service.py, route_service.py)."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "plugins/maps/lib")]
import appkeys  # noqa: E402
import charge_service  # noqa: E402
import route_service  # noqa: E402


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Chargers(unittest.TestCase):
    def open(self, second=False):
        """second: with the made-up country's source too"""
        base, self.asked = charge_service.start(self)
        ways, _ = route_service.start(self)

        def fill(home, env):
            state = home / ".local/state/maps"
            state.mkdir(parents=True, exist_ok=True)
            settings = home / ".config/nightdrive/settings"
            settings.mkdir(parents=True, exist_ok=True)
            (settings / "maps.json").write_text('{"homeAsked": true}')      # address_test.py's
            at = {"view": {"lat": 60.17, "lng": 24.94, "zoom": 13}, "shade": ""}
            (state / "place.json").write_text(json.dumps({"closed": True, "tries": 0, "rest": at, "place": at, "at": 1}))
        app = appkeys.App("plugins/maps/app", fill, env={"QS_WEBENGINE": "", "MAPS_TRAFFIC": "", "MAPS_AFIR": base, "MAPS_VALHALLA": ways, "MAPS_PHOTON": "http://127.0.0.1:9", "MAPS_NOMINATIM": ways, **(charge_service.both(base) if second else {})},
                          stays=("favourites.py watch", "--lang=en-POSIX"))
        self.addCleanup(app.close)
        app.until(lambda s: self.where(app).get("zoom"))
        return app

    def where(self, app):
        return json.loads(app.call("maps", "where"))

    def points(self, app):
        return self.where(app)["chargers"]

    def sites(self, app, count):
        app.until(lambda s: self.points(app)["count"] == count)
        self.assertEqual(self.points(app)["count"], count)

    def test_the_layer_and_its_filter(self):
        app = self.open()
        self.assertEqual((self.points(app)["on"], self.asked), (False, []), "off at first, and nothing is asked")
        app.press("P")
        self.assertEqual(self.points(app)["power"], 0, "its keys do nothing while it is off")
        app.press("e")
        self.sites(app, 6)
        self.assertTrue(any("digitraffic" in t for t in app.state()["texts"]), "CC BY's credit")
        app.press("P", "P")
        self.sites(app, 2)
        app.press("P", "C")
        self.sites(app, 5)
        self.assertEqual(json.loads((app.home / ".config/nightdrive/settings/maps.json").read_text()), {"chargerPlug": "ccs", "homeAsked": True})
        app.until(lambda s: '"chargers":true' in (app.home / ".local/state/maps/place.json").read_text().replace(" ", ""))
        app.proc.kill()
        app.proc.wait()
        app.start()
        self.sites(app, 5)
        app.press("e")
        self.assertEqual((self.points(app)["on"], self.points(app)["count"]), (False, -1))

    def words(self, app):
        return [t for t in app.state()["texts"] if t.startswith(("Charging points are", "No charging", "Reading the"))]

    def test_words_only_abroad(self):
        app = self.open()
        app.press("e")
        self.sites(app, 6)
        self.assertFalse(self.points(app)["abroad"])
        app.call("maps", "go", "59.33", "18.06", "13")
        app.until(lambda s: self.points(app)["abroad"])
        self.assertEqual(self.words(app), ["Charging points are shown only in Finland."])
        app.call("maps", "go", "62.5", "26.3", "15")
        app.until(lambda s: not self.points(app)["abroad"])
        self.assertEqual(self.words(app), [], "an empty place in Finland")

    def test_a_second_source(self):
        app = self.open(second=True)
        app.press("e")
        self.sites(app, 8)
        self.assertEqual(self.points(app)["credits"], ["Fintraffic / digitraffic.fi", "Testland Power"])
        lat, lng = charge_service.NORTH
        app.call("maps", "card", json.dumps({"id": "", "name": "North", "kind": "Charging point", "glyph": "ev-charger", "lat": lat, "lng": lng, "address": [], "brief": "", "zoom": 16}))
        texts = app.until(lambda s: "4.20 TLD/kWh" in s["texts"])["texts"]
        self.assertIn("Availability unknown", texts)
        self.assertTrue(any(t.startswith("Source: Testland Power, Open Test Licence. Prices ") for t in texts), "no word of states it hasn't")
        self.assertEqual(self.points(app)["mark"], [lng, lat, 240, "unknown", 0, 1])
        app.press("Escape")
        app.call("maps", "go", "62.5", "26.3", "13")
        self.sites(app, 8)
        app.call("maps", "go", "59.33", "18.06", "13")
        app.until(lambda s: self.points(app)["abroad"])
        self.assertEqual(self.words(app), ["Charging points are shown only in Finland and Testland."])

    def test_the_picked_one_is_its_own_mark(self):
        app = self.open()
        lat, lng = charge_service.AALTO
        place = {"id": "", "name": "Aalto", "kind": "Charging point", "glyph": "ev-charger", "lat": lat + 0.0002, "lng": lng, "address": [], "brief": "", "zoom": 16}
        app.call("maps", "card", json.dumps(place))
        app.until(lambda s: self.points(app)["card"])
        self.assertEqual((self.where(app)["pin"], self.points(app)["mark"]), (True, None), "the layer is off")
        app.press("e")
        self.sites(app, 6)
        self.assertEqual((self.where(app)["pin"], self.points(app)["mark"]), (False, [lng, lat, 300, "free", 3, 4]), "a saved one a little off its site too")
        app.call("maps", "card", json.dumps({**place, "name": "Silent", "lat": 60.171575, "lng": 24.952292}))
        app.press("P", "P")
        self.sites(app, 2)
        app.until(lambda s: self.points(app)["mark"])
        self.assertEqual((self.where(app)["pin"], self.points(app)["mark"]), (False, [24.952292, 60.171575, 22, "unknown", 0, 2]), "one the filter leaves out")
        app.press("P")
        self.sites(app, 6)
        app.call("maps", "card", json.dumps({**place, "id": "N1", "name": "From OpenStreetMap", "kind": "Charging station"}))
        app.until(lambda s: self.points(app)["mark"] and self.points(app)["mark"][0] == lng)
        self.assertEqual((self.where(app)["pin"], self.points(app)["mark"]), (False, [lng, lat, 300, "free", 3, 4]), "the search's own")
        app.press("Escape")
        self.assertEqual((self.where(app)["pin"], self.points(app)["mark"]), (False, None))

    def test_a_card(self):
        app = self.open()
        lat, lng = charge_service.AALTO
        place = {"id": "", "name": "Aalto", "kind": "Charging point", "glyph": "ev-charger", "lat": lat, "lng": lng, "address": [], "brief": "", "zoom": 16}
        app.call("maps", "card", json.dumps(place))
        app.until(lambda s: self.points(app)["card"])
        texts = app.until(lambda s: "3 of 4 free" in s["texts"])["texts"]
        for t in ("Plugit Finland Oy", "CCS  ·  300 kW", "1 out of order", "0.38 €/kWh · 12.00 €/h after 1 h", "Status changed 1 h ago", "Open 24 hours"):
            self.assertIn(t, texts)
        app.call("maps", "card", json.dumps({**place, "name": "Silent", "lat": 60.171575, "lng": 24.952292}))
        texts = app.until(lambda s: "Availability unknown" in s["texts"])["texts"]
        self.assertIn("Last update 26 days ago", texts)
        self.assertIn("Opening hours unknown", texts)

    def test_one_not_read_yet_isnt_saved(self):
        app = self.open()
        self.asked.refuse = 503
        app.call("maps", "card", json.dumps({"id": "", "name": "Charging point", "kind": "Charging point", "glyph": "ev-charger", "lat": 60.175243, "lng": 24.938409, "address": []}))
        app.until(lambda s: any("503" in t for t in s["texts"]))
        app.press("f")
        self.assertIn("Can't be saved: its details didn't load", app.state()["texts"])


if __name__ == "__main__":
    unittest.main()
