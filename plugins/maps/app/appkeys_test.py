#!/usr/bin/env python3
"""The shared keys in Maps' window (kit/appkeys_case.py, #5667), and its own, which move the map (MapMath.js). Offscreen and
without QtWebEngine (#5930): the view is worked out in the app, so it moves without the page that draws it."""
import json
import math
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402

START = {"lat": 60.17, "lng": 24.94, "zoom": 12}
NONE = ["Add home address", "Add work address"]        # the sidebar's first rows


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Maps(appkeys_case.Case):
    # QtWebEngine's processes by their last word: Chromium writes their arguments anew, as one string
    APP, FOLDER, STAYS = "maps", "plugins/maps/app", ("favourites.py watch", "--lang=en-POSIX")
    # With the second of Recents picked: its card shows, and the sidebar's keys have a row before it and one after
    # (1 and 2 are Home and Work, without an address)
    PLACES = {"map": ["4"], "sidebar": ["4", "Tab"], "narrow map": ["4"], "narrow sidebar": ["4", "Tab"]}
    ENV = {"QS_WEBENGINE": "", "MAPS_TESTS": "1", "MAPS_TRAFFIC": "", "MAPS_PHOTON": "http://127.0.0.1:9", "MAPS_NOMINATIM": "http://127.0.0.1:9"}

    @classmethod
    def fill(cls, home, env):
        state = home / ".local/state/maps"
        state.mkdir(parents=True, exist_ok=True)
        settings = home / ".config/nightdrive/settings"
        settings.mkdir(parents=True, exist_ok=True)
        (settings / "maps.json").write_text('{"homeAsked": true}')      # address_test.py's
        at = {"view": START, "shade": ""}
        # Without ids nothing is asked of the services about them
        (state / "recents.json").write_text(json.dumps([
            {"id": "", "name": n, "kind": "City", "glyph": "map", "lat": lat, "lng": lng, "address": ["Finland"], "brief": "Finland", "zoom": 11}
            for n, lat, lng in (("Oulu", 65.01, 25.47), ("Turku", 60.45, 22.27), ("Vaasa", 63.1, 21.62))]))
        (state / "place.json").write_text(json.dumps({"closed": True, "tries": 0, "rest": at, "place": at, "at": 1}))

    def ready(self, s):
        return len(s["nav"]) == 5

    def count(self, s):             # the only rows are the sidebar's
        return len(s["nav"])

    def fresh(self):
        app = super().fresh()
        # Whose data the map shows folds by itself after five seconds, which would look like a key's doing
        if self.where(app)["credits"]["open"]:
            app.call("maps", "creditsPress")
        app.until(lambda s: not self.where(app)["credits"]["open"])
        return app

    def where(self, app):
        return json.loads(app.call("maps", "where"))

    def moved(self, app, *keys):
        """What the keys did to the view: px right, px down, zoom steps"""
        a = self.where(app)
        app.press(*keys)
        b = self.where(app)
        size = 512 * 2 ** a["zoom"]
        y = lambda v: math.asinh(math.tan(math.radians(v["lat"]))) / (2 * math.pi) * size      # noqa: E731
        return round((b["lng"] - a["lng"]) / 360 * size), round(y(a) - y(b)), round(b["zoom"] - a["zoom"], 3)

    def test_the_map_opens_where_it_was_and_moves(self):
        app = self.fresh()
        at = self.where(app)
        self.assertEqual({k: at[k] for k in START}, START)
        for keys, did in ((["Right"], (90, 0, 0)), (["Left"], (-90, 0, 0)), (["Down"], (0, 90, 0)), (["k"], (0, -90, 0)),
                          (["="], (0, 0, 1)), (["-"], (0, 0, -1)), (["Right", "Right", "Up"], (180, -90, 0))):
            self.assertEqual(self.moved(app, *keys), did, keys)
        away = self.where(app)
        app.press("0")
        self.assertAlmostEqual(self.where(app)["lng"], START["lng"], 6)
        app.press("0")                      # and back
        self.assertAlmostEqual(self.where(app)["lng"], away["lng"], 6)

    def test_a_first_start_is_at_the_time_zones_city(self):
        # Asia/Kolkata: a browser calls it Asia/Calcutta, which zone.tab doesn't have
        with appkeys.App(self.FOLDER, env={**self.ENV, "TZ": "Asia/Kolkata"}) as app:
            app.until(lambda s: self.where(app).get("zoom"))
            at = self.where(app)
            self.assertEqual((round(at["lat"], 1), round(at["lng"], 1), at["zoom"]), (22.5, 88.4, 10))

    def test_the_ends(self):
        app = self.fresh()
        app.press(*["-"] * 14)
        self.assertEqual(self.where(app)["zoom"], 1.5)
        app.press(*["Up"] * 12)
        self.assertLessEqual(self.where(app)["lat"], 85.06)
        app.press(*["="] * 21)
        self.assertEqual(self.where(app)["zoom"], 20)

    def test_light_and_the_sidebars_keys(self):
        app = self.fresh()
        self.assertFalse(self.where(app)["light"])
        app.press("t")
        self.assertTrue(self.where(app)["light"])
        app.press("t")
        self.assertFalse(self.where(app)["light"])
        app.press("Tab")
        self.assertEqual(self.moved(app, "=", "0"), (0, 0, 0), "in the sidebar the map's keys do nothing")

    def test_recents_by_the_keys(self):
        app = self.fresh()
        app.press("3", "Tab")
        self.assertEqual(self.where(app)["place"]["name"], "Oulu")
        self.assertAlmostEqual(self.where(app)["lat"], 65.01, 1)
        app.press("j")
        self.assertEqual(self.where(app)["place"]["name"], "Turku")
        app.press("d")
        self.assertEqual([n["label"] for n in app.state()["nav"]], [*NONE, "Oulu", "Vaasa"])
        app.press("ctrl+z")
        self.assertEqual([n["label"] for n in app.state()["nav"]], [*NONE, "Oulu", "Turku", "Vaasa"])
        app.press("Tab", "Escape")
        self.assertIsNone(self.where(app)["place"], "Esc closes the card")

    def names(self, app):
        return [n["label"] for n in app.state()["nav"]]

    def test_a_place_saved_changed_and_removed(self):
        app = self.fresh()
        app.press("4", "f", "ctrl+a", *"Aura", "Return")        # Turku, under a name of one's own
        app.until(lambda s: [n["label"] for n in s["nav"]] == [*NONE, "Aura", "Oulu", "Vaasa"])
        self.assertEqual(self.where(app)["favourite"], "Aura", "Favourites come first, and Recents leaves it out")
        app.press("r", "ctrl+a", *"Boat", "Return")
        app.until(lambda s: s["nav"][2]["label"] == "Boat")
        app.press("f", *"x", "Escape")
        self.assertEqual(self.names(app)[2], "Boat", "Esc leaves it as it was")
        app.press("Tab", "j")
        self.assertEqual(self.where(app)["place"]["name"], "Oulu", "on from Favourites to Recents")
        app.press("k", "d")
        app.until(lambda s: len(s["nav"]) == 5 and "Boat" not in [n["label"] for n in s["nav"]])
        self.assertEqual(self.names(app), [*NONE, "Oulu", "Turku", "Vaasa"])
        app.press("ctrl+z")
        app.until(lambda s: s["nav"][2]["label"] == "Boat")

    def test_a_favourite_is_found_by_its_name(self):
        app = self.fresh()
        app.press("5", "f", "ctrl+a", *"Granny", "Return")
        app.until(lambda s: s["nav"][2]["label"] == "Granny")
        app.press("Escape", "ctrl+f", *"gran")
        app.until(lambda s: self.where(app)["found"] == ["Granny"])        # offline too
        app.press("Return")
        app.until(lambda s: self.where(app)["favourite"] == "Granny")
        self.assertAlmostEqual(self.where(app)["lat"], 63.1, 1)

    def test_offline_the_picked_favourite_is_gone_to(self):
        app = self.fresh()
        for n, name in (("3", "Gym-a"), ("4", "Gym-b")):
            app.press(n, "f", "ctrl+a", *name, "Return")
            app.until(lambda s, name=name: name in [x["label"] for x in s["nav"]])
        app.press("Escape", "ctrl+f", *"gym")
        app.until(lambda s: self.where(app)["found"] == ["Gym-a", "Gym-b"])
        self.assertTrue(any("Can't connect" in t for t in app.state()["texts"]), "that the rest failed is said")
        app.press("Down", "Return")
        app.until(lambda s: self.where(app)["favourite"])
        self.assertEqual(self.where(app)["favourite"], "Gym-b")

    def test_undo_keeps_what_was_looked_up_since(self):
        app = self.fresh()
        app.press("3", "Tab", "d")
        app.call("maps", "find", "61.5, 23.77")
        app.until(lambda s: len(s["nav"]) == 5)
        app.press("ctrl+z")
        self.assertEqual([n["label"] for n in app.state()["nav"]], [*NONE, "61.50000, 23.77000", "Oulu", "Turku", "Vaasa"])

    def test_the_search(self):
        app = self.fresh()
        app.press("ctrl+f", *"60.45")
        app.call("maps", "find", "60.45, 22.27")        # coordinates: found without the net
        app.until(lambda s: self.where(app)["place"])
        at = self.where(app)
        self.assertEqual((at["place"]["name"], at["found"]), ("60.45000, 22.27000", []))
        self.assertEqual(app.state()["nav"][2]["label"], "60.45000, 22.27000")
        self.assertFalse(app.state()["field"])
        app.press("ctrl+f", "ctrl+a", *"Turku")
        app.until(lambda s: any("Can't connect" in t for t in s["texts"]))
        self.assertTrue(any("Can't connect" in t for t in app.state()["texts"]), "said under the field")
        before = self.where(app)["lat"]
        app.press("Up", "Down")
        self.assertEqual(self.where(app)["lat"], before, "in the field the arrows are the list's")

    def test_a_links_own_name_is_not_the_shops_there(self):
        shop = {"osm_type": "node", "osm_id": 7, "lat": "61.5", "lon": "23.77", "category": "shop", "type": "clothes", "name": "Shop",
                "boundingbox": ["61", "62", "23", "24"], "address": {"road": "Testikatu", "house_number": "1", "city": "Testby", "country_code": "fi"},
                "extratags": {"website": "https://shop.example"}}

        class Service(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(shop).encode())

            def log_message(self, *_):
                pass
        server = ThreadingHTTPServer(("127.0.0.1", 0), Service)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.ENV = {**self.ENV, "MAPS_NOMINATIM": f"http://127.0.0.1:{server.server_port}"}
        app = self.fresh()
        app.call("maps", "link", "geo:0,0?q=61.5,23.77(The office)")
        app.until(lambda s: (self.where(app)["place"] or {}).get("address"))
        p = self.where(app)["place"]
        self.assertEqual((p["name"], p["id"], p["kind"], p["address"], p["details"]),
                         ("The office", "", "Dropped pin", ["Testikatu 1", "Testby"], None))

    def test_geo_links(self):
        app = self.fresh()
        app.call("maps", "link", "geo:61.5,23.77?z=13&q=61.5,23.77(Tampere)")
        app.until(lambda s: self.where(app)["place"])
        at = self.where(app)
        self.assertEqual((at["place"]["name"], at["zoom"]), ("Tampere", 12))
        app.call("maps", "link", "geo:nowhere")
        s = app.until(lambda s: "This link has no location." in s["texts"])
        self.assertIn("This link has no location.", s["texts"])


if __name__ == "__main__":
    appkeys_case.main()
