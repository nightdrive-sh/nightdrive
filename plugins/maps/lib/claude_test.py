#!/usr/bin/env python3
"""Maps' tools for Claude (claude.py, ../mcp.json, #5934), against stand-ins for the services in a throwaway home: places and
routes in short, a favourite saved and undone, and what is kept from Claude: the favourites until Access lets them, and where
the user's Places are always."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import lookup_test  # noqa: E402
import route_service  # noqa: E402

FROM, TO = (",".join(map(str, p)) for p in (route_service.FROM, route_service.TO))
COTTAGE = {"id": "N9", "name": "Cottage", "kind": "Address", "glyph": "house", "lat": 61.123, "lng": 25.456, "address": ["Lakeroad 1"],
           "full": ["Lakeroad 1"], "brief": "Lakeroad 1", "cc": "fi", "zoom": 16.5, "box": None, "note": "Key under the mat"}
HOME = {**COTTAGE, "id": "N10", "name": "Home", "lat": 62.321, "lng": 26.654, "brief": "Secretstreet 5", "note": ""}


class Claude(unittest.TestCase):
    def setUp(self):
        lookup_test.Service.asked, lookup_test.Service.status = [], 200
        server = ThreadingHTTPServer(("127.0.0.1", 0), lookup_test.Service)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        places = f"http://127.0.0.1:{server.server_port}"
        ways, self.routes = route_service.start(self)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.env = {"PATH": os.environ["PATH"], "HOME": tmp.name, "LANG": "C.UTF-8", "no_proxy": "*", "NIGHTDRIVE_PLACES_WIFI": "",
                    "MAPS_PHOTON": places, "MAPS_NOMINATIM": places, "MAPS_VALHALLA": ways, "NIGHTDRIVE_MCP": "1"}
        self.allow(False)

    def allow(self, on):
        self.env["NIGHTDRIVE_MCP_OPTIONS"] = json.dumps({"favourites": on, "secrets": False})

    def run_it(self, script, *args, given=None):
        return subprocess.run([sys.executable, HERE / script, *args], env=self.env, capture_output=True, text=True, timeout=30,
                              input=None if given is None else json.dumps(given))

    def ask(self, *args):
        r = self.run_it("claude.py", *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def refused(self, *args):
        r = self.run_it("claude.py", *args)
        self.assertEqual((r.returncode, r.stdout), (1, ""))
        return r.stderr

    def keep(self, place):
        r = self.run_it("favourites.py", "save", given=place)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["saved"]["key"]

    def test_a_place_found_and_looked_at(self):
        first = self.ask("search", "--near=-60.17,24.94", "--limit=2", "--", "kamppi")["places"]
        self.assertEqual([(p["place"], p["name"], p["kind"]) for p in first], [("N2", "Kamppi", "Suburb"), ("N3", "Testikatu", "Street")])
        p = self.ask("place", "--", "N7")
        self.assertEqual((p["name"], p["address"], p["hours"], p["open_now"], p["phones"]),
                         ("Café Test", ["Testikatu 10", "00100 Testby", "Finland"], "24/7", True, ["+358 1", "+358 2"]))
        self.assertEqual(self.ask("place", "--", "60.1,24.9")["name"], "Café Test", "what is at a point")
        self.assertIn("any more", self.refused("place", "--", "N8"))

    def test_a_route_in_short(self):
        d = self.ask("route", "--mode=bike", "--", FROM, TO)
        self.assertEqual((d["mode"], d["minutes"], d["km"], d["via"], len(d["other_ways"])), ("bike", 10, 2.7, "Mannerheimintie", 1))
        self.assertEqual(d["steps"][0], {"text": "Drive southeast.", "metres": 14})
        self.assertNotIn("line", json.dumps(d))
        self.assertEqual(self.ask("route", "--", FROM, "kamppi")["to"]["name"], "Kamppi", "an address or a place by its words")

    def test_a_route_by_stops(self):
        d = self.ask("route", "--", FROM, TO, "-33.85,24.9", "kamppi")
        self.assertEqual([p["at"] for p in d["stops"]], ["-33.85000,24.90000", d["stops"][1]["at"]])
        self.assertEqual(d["stops"][1]["name"], "Kamppi")
        self.assertEqual([(p["from"], p["to"], p["minutes"], p["km"], p["first_step"]) for p in d["parts"]][1:],
                         [("-33.85000, 24.90000", "Kamppi", 10, 2.7, 13), ("Kamppi", d["to"]["name"], 10, 2.7, 25)])
        self.assertEqual(d["other_ways"], [])
        self.assertNotIn("parts", self.ask("route", "--", FROM, TO))
        d = self.ask("route", "--", FROM, FROM, TO)
        self.assertEqual((d["from"], [p["at"] for p in d["stops"]], len(d["parts"])), (d["to"], ["60.18680,24.92710"], 2), "there and back")

    def test_the_same_words_are_the_same_place(self):
        lookup_test.Service.asked.clear()
        d = self.ask("route", "--", "kamppi", "Kamppi", TO)
        self.assertEqual(d["from"], d["to"])
        searched = [a for a in map(str, lookup_test.Service.asked) if "kamppi" in a.lower()]
        self.assertEqual(len(searched), 1, "searched for once: near the far end it could be another of that name")

    def test_favourites_only_when_allowed(self):
        self.keep({**COTTAGE, "name": "Kamppi"})
        self.assertIn("Your favourites", self.refused("favourites"))
        d = self.ask("route", "--", "kamppi", TO)
        self.assertEqual(d["from"]["place"], "N2", "the public place of that name, as if nothing were saved")
        self.allow(True)
        one, = self.ask("favourites")["favourites"]
        self.assertEqual((one["name"], one["place"], one["at"], one["note"]), ("Kamppi", "N9", "61.12300,25.45600", "Key under the mat"))
        self.assertEqual(self.ask("route", "--", "kamppi", TO)["from"]["place"], "N9")

    def test_an_old_kind_is_told_in_todays_words(self):
        self.keep({"id": "", "name": "Fishing spot", "kind": "Place on the map", "brief": "", "lat": 61.1, "lng": 25.4})
        self.allow(True)
        self.assertEqual(self.ask("favourites")["favourites"][0]["kind"], "Dropped pin")

    def places(self, *rows):
        """The user's Places: (name, centre or None)"""
        for name, centre in rows:
            args = ["centre", name, *map(str, centre)] if centre else ["add", name, "MadeUpWifi"]
            p = subprocess.run([sys.executable, HERE.parents[2] / "config/hypr/scripts/places", *args], env=self.env, capture_output=True, text=True, timeout=30)
            self.assertEqual(p.returncode, 0, p.stderr)

    def test_where_a_place_of_the_users_is_never_told(self):
        self.allow(True)
        self.places(("Home", (62.321, 26.654)), ("Work", None))
        self.keep(HOME)
        self.keep({**HOME, "id": "N11", "name": "Our house"})                               # at it, under another name
        self.keep({**HOME, "id": "N12", "name": "home", "lat": 62.4})                       # its name, but its centre is off
        self.keep({**HOME, "id": "N13", "name": "Work", "lat": 63.5})                       # a Place that is only a network
        self.assertEqual(self.ask("favourites"), {"favourites": [{"name": "Home", "is_place": True}, {"name": "Work", "is_place": True}]})
        for name in ("home", "Work"):
            said = self.refused("route", "--", name, TO)
            self.assertIn("isn't told", said)
            self.assertNotRegex(said, r"6[23]\.\d")
        self.assertEqual(self.routes, [])
        self.keep({**HOME, "id": "N7"})                 # saved under Home, and asked for by its id
        self.assertNotIn("Home", self.refused("save", "--", "N7"))

    def test_home_by_its_address_isnt_told_in_any_word(self):
        self.allow(True)
        given = json.dumps({"lat": 62.321, "lng": 26.654, "address": "Secretstreet 5, Testby"})
        r = subprocess.run([sys.executable, HERE / "favourites.py", "address", "home"], env=self.env, capture_output=True, text=True, timeout=30, input=given)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.keep({**HOME, "id": "N14", "name": "Koti", "lat": 62.5})                       # another word for it, off its centre
        self.assertEqual(self.ask("favourites"), {"favourites": [{"name": "Home", "is_place": True}]})
        for name in ("Home", "koti", "KOTI ", "work", "työ"):
            for args in (("route", "--", name, TO), ("route", "--", FROM, name), ("chargers", "--route", name, TO), ("route", "--", FROM, TO, "61.1,25.1", name),
                         ("chargers", "--route", FROM, TO, "--via", name)):
                said = self.refused(*args)
                self.assertIn("isn't told", said)
                self.assertNotRegex(said, r"6[23]\.\d|Secret")
        self.assertEqual((self.routes, lookup_test.Service.asked), ([], []), "nor is the word searched for")
        listed = subprocess.run([sys.executable, HERE.parents[2] / "config/hypr/scripts/places", "list", "--json", "--for-claude"], env=self.env,
                                capture_output=True, text=True, timeout=30).stdout
        self.assertIn("Home", listed)
        self.assertNotRegex(listed, r"62\.3|Secret")

    def test_the_view_left_on_the_map_isnt_told(self):
        state = self.home / ".local/state/maps"
        state.mkdir(parents=True)
        (state / "place.json").write_text('{"rest": {"view": {"lat": 62.321, "lng": 26.654, "zoom": 16}}}')
        self.ask("search", "--", "kamppi")
        self.ask("route", "--", FROM, "kamppi")
        first, second = (asked for path, asked, _ in lookup_test.Service.asked if path == "/api")
        self.assertNotIn("lat", first)
        self.assertEqual(second["lat"], "60.17", "near the other end")

    def test_saved_and_undone(self):
        d = self.ask("save", "--name=Our café", "--note=-10 % on Mondays", "--", "N7")
        self.assertEqual((d["name"], d["note"], d["place"]), ("Our café", "-10 % on Mondays", "N7"))
        self.assertIn("already", self.refused("save", "--", "N7"))
        self.assertEqual(self.ask("unsave", "--", d["key"], d["updated"]), {"removed": "Our café"})
        self.allow(True)
        self.assertEqual(self.ask("favourites")["favourites"], [])

    def test_the_undo_leaves_what_the_user_changed(self):
        d = self.ask("save", "--", "N7")
        self.keep({"key": d["key"], "note": "Mine"})
        self.assertIn("changed since", self.refused("unsave", "--", d["key"], d["updated"]))
        self.allow(True)
        self.assertEqual(self.ask("favourites")["favourites"][0]["note"], "Mine")


if __name__ == "__main__":
    unittest.main()
