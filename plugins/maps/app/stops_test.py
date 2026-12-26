#!/usr/bin/env python3
"""A route's stops in Maps' window (#6006): added from a card and from the sidebar, moved, removed and brought back with the
keys, and where a new one goes (Stops.js). Offscreen and without QtWebEngine, against route_service.py."""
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


def place(name, lat, lng, kind="Place"):
    return {"id": "", "name": name, "kind": kind, "glyph": "map", "lat": lat, "lng": lng, "address": ["Finland"], "full": ["Finland"], "brief": "", "cc": "",
            "zoom": 14, "box": None}


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Stops(unittest.TestCase):
    def open(self):
        base, self.asked = route_service.start(self)
        none = "http://127.0.0.1:9"

        def fill(home, env):
            state = home / ".local/state/maps"
            state.mkdir(parents=True, exist_ok=True)
            settings = home / ".config/nightdrive/settings"
            settings.mkdir(parents=True, exist_ok=True)
            (settings / "maps.json").write_text('{"homeAsked": true}')      # address_test.py's
            at = {"view": {"lat": 60.17, "lng": 24.94, "zoom": 12}, "shade": ""}
            (state / "place.json").write_text(json.dumps({"closed": True, "tries": 0, "rest": at, "place": at, "at": 1}))
        app = appkeys.App("plugins/maps/app", fill, env={"QS_WEBENGINE": "", "MAPS_TRAFFIC": "", "MAPS_VALHALLA": base, "MAPS_PHOTON": none, "MAPS_NOMINATIM": base},
                          stays=("favourites.py watch", "--lang=en-POSIX"))
        self.addCleanup(app.close)
        app.until(lambda s: len(s["nav"]) == 2)
        app.call("maps", "way", *HERE, *THERE, "car")
        self.found(app)
        return app

    def route(self, app):
        return json.loads(app.call("maps", "where"))["route"]

    def found(self, app, parts=1):
        app.until(lambda s: (r := self.route(app)) and r["ways"] and r["ways"][0][1] == parts * STEPS)
        return self.route(app)

    def card(self, app, *of):
        app.call("maps", "card", json.dumps(place(*of)))
        app.until(lambda s: (json.loads(app.call("maps", "where"))["place"] or {}).get("name") == of[0])

    def by(self, app, *of):
        """Stops put on the route from their cards"""
        for n, p in enumerate(of, 1):
            self.card(app, *p)
            app.press("n")
            self.found(app, n + 1)

    def test_from_a_card_where_it_lengthens_the_way_least(self):
        app = self.open()
        self.card(app, "Near the end", 60.186, 24.929)
        self.assertEqual(app.state()["texts"].count("Add stop"), 2, "the sidebar's and the card's")
        app.press("n")
        r = self.found(app, 2)
        self.assertEqual((r["stops"], len(r["ways"])), (["Near the end"], 1), "no other ways with a stop")
        s = app.state()
        self.assertIsNone(json.loads(app.call("maps", "where"))["place"], "the card gives way")
        for t in ("19 min", "5.3 km · Mannerheimintie", "Added as stop B"):
            self.assertIn(t, s["texts"])
        app.press("S")
        s = app.state()
        for t in ("A → B", "B → C", "10 min  ·  2.7 km"):
            self.assertIn(t, s["texts"])
        app.press("S")
        self.by_more(app)

    def by_more(self, app):
        self.card(app, "Near the start", 60.171, 24.94)
        app.press("n")
        r = self.found(app, 3)
        self.assertEqual(r["stops"], ["Near the start", "Near the end"])
        self.assertEqual([p["lat"] for p in self.asked[-1][1]["locations"]], [60.1709, 60.171, 60.186, 60.1868])
        app.press("ctrl+z")
        self.assertEqual(self.found(app, 2)["stops"], ["Near the end"], "Undo takes the added one away")
        self.card(app, "Near the end", 60.186, 24.929)
        self.assertEqual(app.state()["texts"].count("Add stop"), 1, "the sidebar's alone")
        app.press("n")
        self.assertEqual(self.route(app)["stops"], ["Near the end"], "no place twice")
        self.assertIn("That place is already on the route", app.state()["texts"])

    def test_moved_and_removed_with_the_keys(self):
        app = self.open()
        self.by(app, ("Shop", 60.175, 24.93), ("Café", 60.18, 24.925))
        self.assertEqual(self.route(app)["stops"], ["Shop", "Café"])
        app.press("Tab", "k", "k")                      # from the way up: the end, the Café
        self.assertEqual(self.route(app)["spot"], 2)
        app.press("alt+Up")
        r = self.found(app, 3)
        self.assertEqual((r["stops"], r["spot"]), (["Café", "Shop"], 1), "the pick goes along")
        app.press("d")
        r = self.found(app, 2)
        self.assertEqual((r["stops"], r["spot"]), (["Shop"], 1))
        app.press("ctrl+z")
        self.assertEqual(self.found(app, 3)["stops"], ["Café", "Shop"])
        app.press("b")
        r = self.found(app, 3)
        self.assertEqual((r["stops"], r["from"]), (["Shop", "Café"], "Testikatu 1"))
        # An end goes the same way: the stop next to it is the end then, and the last two places stay
        app.press("g", "g", "d")
        r = self.found(app, 2)
        self.assertEqual((r["from"], r["stops"]), ("Shop", ["Café"]))
        app.press("d")
        r = self.found(app, 1)
        self.assertEqual((r["from"], r["stops"]), ("Café", []))
        app.press("d")
        self.assertEqual(self.route(app)["from"], "Café")
        self.assertIn("A route needs a start and a destination", app.state()["texts"])

    def test_an_undo_after_the_route_is_another(self):
        app = self.open()
        self.by(app, ("Shop", 60.175, 24.93))
        app.press("Tab", "k", "k", "d")
        self.found(app, 1)
        app.press("Tab", "Escape")
        self.assertIsNone(self.route(app))
        app.press("ctrl+z")
        self.assertIsNone(self.route(app))

    def test_asked_for_from_the_sidebar(self):
        app = self.open()
        self.by(app, ("Shop", 60.175, 24.93))
        app.press("Tab", "n")
        self.assertEqual(self.route(app)["picking"], "stop")
        self.assertIn("Search or click the map", app.state()["texts"])
        app.press("Escape", "Escape")                    # the field, then the picking
        self.assertEqual((self.route(app)["picking"], self.route(app)["stops"]), ("", ["Shop"]), "left as it was")
        app.press("n", *"60.171, 24.94", "Return")
        r = self.found(app, 3)
        self.assertEqual(r["stops"], ["Shop", "60.17100, 24.94000"], "last, before the end")
        app.press("Tab", "g", "g", "j", "Return")       # the Shop, another in its place
        self.assertEqual(self.route(app)["picking"], "stop")
        app.press(*"60.172, 24.95", "Return")
        app.until(lambda s: not self.route(app)["picking"])
        self.assertEqual(self.found(app, 3)["stops"], ["60.17200, 24.95000", "60.17100, 24.94000"])

    def test_the_order_changed_while_a_place_is_picked(self):
        app = self.open()
        self.by(app, ("Shop", 60.175, 24.93), ("Café", 60.18, 24.925))
        app.press("Tab", "g", "g", "j", "Return", "Escape", "b")        # the Shop to be picked anew, and the route reversed
        self.assertEqual((self.route(app)["stops"], self.route(app)["picking"]), (["Café", "Shop"], "stop"))
        app.press("/", *"60.172, 24.95", "Return")
        app.until(lambda s: not self.route(app)["picking"])
        self.assertEqual(self.found(app, 3)["stops"], ["Café", "60.17200, 24.95000"], "the Shop's place, not the Café's")
        # Undo while another is picked: it is done, and the picking let go
        self.card(app, "Kiosk", 60.186, 24.929)
        app.press("n")
        self.found(app, 4)
        app.press("n", "Escape", "ctrl+z")
        r = self.found(app, 3)
        self.assertEqual((r["stops"], r["picking"]), (["Café", "60.17200, 24.95000"], ""))

    def test_the_numbers_and_a_new_route(self):
        app = self.open()
        app.press("Tab", "k")
        self.assertEqual(self.route(app)["spot"], 1)
        app.press("2")
        self.assertEqual((self.route(app)["spot"], self.route(app)["index"]), (-1, 1), "the numbers are the ways' in the sidebar too")
        app.press("k", "k")
        self.assertEqual(self.route(app)["spot"], 1)
        self.card(app, "Shop", 60.175, 24.93)
        self.assertEqual(self.route(app)["spot"], -1, "the card's place is the one looked at")

    def test_at_most_eight(self):
        app = self.open()
        self.by(app, *((f"Stop {n}", 60.172 + n / 1000, 24.93) for n in range(8)))
        self.card(app, "One more", 60.19, 24.93)
        app.press("n")
        self.assertIn("A route can have up to 8 stops", app.state()["texts"])
        self.assertEqual(len(self.route(app)["stops"]), 8)

    def test_kept_over_a_restart(self):
        app = self.open()
        self.by(app, ("Shop", 60.175, 24.93))
        app.until(lambda s: "Shop" in json.dumps(json.loads((app.home / ".local/state/maps/place.json").read_text())["place"].get("route"), ensure_ascii=False))
        app.proc.kill()
        app.proc.wait()
        app.start()
        self.assertEqual(self.found(app, 2)["stops"], ["Shop"])


if __name__ == "__main__":
    unittest.main()
