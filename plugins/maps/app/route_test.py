#!/usr/bin/env python3
"""A route in Maps' window (#5933): its ends picked, its ways and steps gone through with the keys, and kept over a restart.
Offscreen and without QtWebEngine, against a stand-in for the services (lib/route_service.py)."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "plugins/maps/lib")]
import appkeys  # noqa: E402
import route_service  # noqa: E402

HERE, THERE = route_service.FROM, route_service.TO
STEPS = 12


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Route(unittest.TestCase):
    def open(self):
        base, self.asked = route_service.start(self)
        none = "http://127.0.0.1:9"

        def fill(home, env):
            state = home / ".local/state/maps"
            state.mkdir(parents=True, exist_ok=True)
            (state / "recents.json").write_text(json.dumps([
                {"id": "", "name": n, "kind": "Place", "glyph": "map", "lat": lat, "lng": lng, "address": ["Finland"], "brief": "", "zoom": 14}
                for n, (lat, lng) in (("Station", HERE), ("Stadium", THERE))]))
            settings = home / ".config/nightdrive/settings"
            settings.mkdir(parents=True, exist_ok=True)
            (settings / "maps.json").write_text('{"homeAsked": true}')      # address_test.py's
            at = {"view": {"lat": 60.17, "lng": 24.94, "zoom": 12}, "shade": ""}
            (state / "place.json").write_text(json.dumps({"closed": True, "tries": 0, "rest": at, "place": at, "at": 1}))
        app = appkeys.App("plugins/maps/app", fill, env={"QS_WEBENGINE": "", "MAPS_TRAFFIC": "", "MAPS_VALHALLA": base, "MAPS_PHOTON": none, "MAPS_NOMINATIM": base},
                          stays=("favourites.py watch", "--lang=en-POSIX"))     # QtWebEngine's, whose arguments are one string
        self.addCleanup(app.close)
        app.until(lambda s: len(s["nav"]) == 4)
        return app

    def where(self, app):
        return json.loads(app.call("maps", "where"))

    def route(self, app):
        return self.where(app)["route"]

    def found(self, app):
        app.until(lambda s: (self.route(app) or {}).get("ways"))
        return self.route(app)

    def test_from_a_card_to_a_place_of_the_sidebar(self):
        app = self.open()
        app.press("4", "R")                             # Stadium's card, Directions
        r = self.route(app)
        self.assertEqual((r["to"], r["picking"]), ("Stadium", "from"))
        self.assertIsNone(self.where(app)["place"], "the card gives way")
        self.assertTrue(app.state()["field"], "ready to search where from")
        app.press("Escape", "Tab", "j")
        self.assertEqual(self.route(app)["picking"], "from", "the keys go over the rows, ⏎ takes one")
        app.press("k", "Return")
        r = self.found(app)
        self.assertEqual((r["from"], r["to"], r["picking"], r["mode"]), ("Station", "Stadium", "", "car"))
        app.press("S")                  # the steps, closed at first
        self.assertEqual(r["ways"], [[2653, STEPS], [3100, STEPS]])
        texts = app.state()["texts"]
        for t in ("10 min", "2.7 km · Mannerheimintie", " · toll", "10 min  ·  2.7 km", "Turn right onto Kaivokatu", "67 m"):
            self.assertIn(t, texts)
        self.assertTrue(any("Valhalla" in t for t in texts), "FOSSGIS's terms")

        # Its rows: the ways, then Steps and the steps, each shown on the map
        app.press("2")
        self.assertEqual((self.route(app)["index"], self.route(app)["step"]), (1, -1))
        app.press("1", "Tab", *"jjjj")
        self.assertEqual((self.route(app)["index"], self.route(app)["step"]), (0, 1), "past the second way, which isn't picked by it")
        at = self.where(app)
        self.assertGreaterEqual(at["zoom"], 16)
        self.assertAlmostEqual(at["lat"], 60.1705, 3)

        # How, and the way back
        app.press("m")              # from the sidebar, and the map
        self.assertEqual(self.found(app)["mode"], "bike")
        app.press("Tab", "m")
        self.assertEqual(self.found(app)["mode"], "foot")
        app.press("b")
        r = self.found(app)
        self.assertEqual((r["from"], r["to"]), ("Stadium", "Station"))
        self.assertEqual([a[1]["costing"] for a in self.asked], ["auto", "bicycle", "pedestrian", "pedestrian"])
        app.press("Escape")
        self.assertIsNone(self.route(app))
        self.assertEqual([n["label"] for n in app.state()["nav"]][2:], ["Station", "Stadium"])

    def test_one_request_for_keys_in_a_row(self):
        app = self.open()
        app.call("maps", "way", *HERE, *THERE, "car")
        self.found(app)
        app.press("m", "m", "m", "b", "b", quiet=20)
        self.assertEqual(self.found(app)["mode"], "car")
        self.assertLessEqual(len(self.asked), 2)

    def test_from_an_empty_map_and_left_again(self):
        app = self.open()
        app.press("R")
        self.assertEqual(self.route(app)["picking"], "to")
        app.press(*"60.1868, 24.9271", "Return")        # where to, by its coordinates
        app.until(lambda s: self.route(app)["picking"] == "from")
        app.press("ctrl+a", *"60.1868, 24.9271", "Return")
        app.until(lambda s: "Start and destination can't be the same" in s["texts"])
        self.assertEqual(self.route(app)["picking"], "from")
        app.press("Escape", "Escape")
        self.assertIsNone(self.route(app), "one end is no route")
        self.assertEqual(self.asked, [])

    def test_refused_is_said(self):
        app = self.open()
        self.asked.refuse = (400, {"error_code": 442, "error": "No path"})
        app.call("maps", "way", *HERE, *THERE, "bike")
        s = app.until(lambda s: "No route found by bike." in s["texts"])
        self.assertIn("No route found by bike.", s["texts"])
        self.asked.refuse = None
        app.press("ctrl+r")
        self.assertTrue(self.found(app)["ways"], "⌘R asks again")

    def test_a_point_without_its_address_yet_is_named_later(self):
        app = self.open()
        self.asked.hold.clear()
        app.call("maps", "link", "geo:61.5,23.77")
        app.until(lambda s: self.where(app)["place"])
        self.assertEqual(self.where(app)["place"]["kind"], "", "its address is still on its way")
        app.press("R")
        self.assertEqual(self.route(app)["to"], "61.50000, 23.77000")
        self.asked.hold.set()
        app.until(lambda s: self.route(app)["to"] == "Testikatu 1")
        self.assertEqual(self.route(app)["to"], "Testikatu 1")

    def test_the_settings(self):
        app = self.open()
        app.call("maps", "openSettings")
        app.press("j", "j", "l", "l", "l", "j", "l", "l", "Escape")         # past the addresses: on foot, in miles
        kept = app.home / ".config/nightdrive/settings/maps.json"
        app.until(lambda s: kept.is_file() and json.loads(kept.read_text()) == {"homeAsked": True, "mode": "foot", "units": "miles"})
        app.press("4", "R", "Escape", "Tab", "k", "Return")
        self.assertEqual(self.found(app)["mode"], "foot")
        self.assertTrue(any("1.6 mi" in t for t in app.state()["texts"]))
        app.press("m")
        self.assertEqual(self.route(app)["mode"], "car", "m changes this route's alone")
        self.assertEqual(json.loads(kept.read_text())["mode"], "foot")

    def test_a_place_the_launcher_gives(self):
        app = self.open()
        place = {"id": "", "name": "Test Café", "kind": "Café", "glyph": "coffee", "lat": 61.5, "lng": 23.77, "address": ["Testikatu 1"],
                 "full": ["Testikatu 1"], "brief": "", "cc": "fi", "zoom": 16.5, "box": None}
        app.call("maps", "card", json.dumps(place))
        app.until(lambda s: self.where(app)["place"])
        at = self.where(app)
        self.assertEqual((at["place"]["name"], at["place"]["kind"], round(at["lat"], 1)), ("Test Café", "Café", 61.5))
        self.assertEqual(app.state()["nav"][2]["label"], "Test Café", "it goes to Recents")
        app.call("maps", "card", "no place")
        self.assertEqual(self.where(app)["place"]["name"], "Test Café")

    def test_the_kind_a_place_was_kept_with(self):
        app = self.open()
        app.press("4")                  # Stadium, kept as a "Place"
        self.assertEqual(self.where(app)["place"]["kind"], "", "an old word that said nothing isn't shown")
        for kind in ("Dropped pin", ""):        # a favourite, or home or a gym, with neither an id nor an address
            app.call("maps", "card", json.dumps({"key": "k", "name": "Sea" + kind, "kind": kind, "lat": 61.5, "lng": 23.77, "address": []}))
            app.until(lambda s, kind=kind: (self.where(app)["place"] or {}).get("name") == "Sea" + kind and self.where(app)["place"]["address"])
            self.assertEqual(self.where(app)["place"]["kind"], kind)

    def test_a_narrow_window_has_it_on_the_map(self):
        app = self.open()
        app.press(width=560)
        app.call("maps", "way", *HERE, *THERE, "car")
        self.found(app)
        s = app.state()
        self.assertIn("10 min  ·  2.7 km", s["texts"])
        self.assertEqual(s["nav"], [], "the ways are a Tab away")
        app.press("Tab")
        self.assertEqual(len(app.state()["nav"]), 2 + 1)
        app.press("S")
        self.assertEqual(len(app.state()["nav"]), 2 + 1 + STEPS)

    def test_kept_over_a_restart(self):
        app = self.open()
        app.call("maps", "way", *HERE, *THERE, "foot")
        self.found(app)
        app.press("Tab", "j", "j")
        app.until(lambda s: "route" in (app.home / ".local/state/maps/place.json").read_text())
        app.until(lambda s: self.where(app)["zoom"] == json.loads((app.home / ".local/state/maps/place.json").read_text())["place"]["view"]["zoom"])
        at = self.where(app)
        app.proc.kill()
        app.proc.wait()
        app.start()
        r = self.found(app)
        self.assertEqual((r["mode"], len(r["ways"])), ("foot", 2))
        self.assertAlmostEqual(self.where(app)["zoom"], at["zoom"], 3, "the map stays where it was")


if __name__ == "__main__":
    unittest.main()
