#!/usr/bin/env python3
"""`maps route` (#5933): Valhalla's answer made into ways and steps, how it is asked, and what it refuses."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fetch  # noqa: E402
import route_service  # noqa: E402
import valhalla  # noqa: E402

FROM, TO = (",".join(map(str, p)) for p in (route_service.FROM, route_service.TO))


class Route(unittest.TestCase):
    def setUp(self):
        base, self.asked = route_service.start(self)
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        none = "http://127.0.0.1:9"
        self.env = {**os.environ, "HOME": home.name, "XDG_CACHE_HOME": home.name + "/cache", "XDG_STATE_HOME": home.name + "/state",
                    "XDG_DATA_HOME": home.name + "/data", "XDG_CONFIG_HOME": home.name + "/config", "MAPS_VALHALLA": base,
                    "MAPS_PHOTON": none, "MAPS_NOMINATIM": none, "LANG": "C.UTF-8", "LC_ALL": "", "no_proxy": "*"}

    def run_cli(self, *args):
        return subprocess.run([sys.executable, HERE / "cli.py", "route", *args], env=self.env, capture_output=True, text=True, timeout=30)

    def ask(self, *args):
        r = self.run_cli("--json", *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_the_ways_and_their_steps(self):
        d = self.ask(FROM, TO)
        best, other = d["routes"]
        self.assertEqual((best["metres"], best["seconds"], best["via"], best["toll"]), (2653, 579, "Mannerheimintie", False))
        self.assertEqual((other["metres"], other["via"], other["toll"]), (3100, "Helsinginkatu", True), "each by a street of its own")
        for got, want in ((best["line"][0], (24.9414, 60.1709)), (best["line"][-1], (24.9271, 60.1868))):
            self.assertAlmostEqual(got[0], want[0], 2)
            self.assertAlmostEqual(got[1], want[1], 2)
        west, south, east, north = best["box"]
        self.assertTrue(west < east and south < north)
        self.assertEqual([(s["text"], s["glyph"], s["metres"]) for s in best["steps"][:2]],
                         [("Drive southeast.", "navigation", 14), ("Turn right onto Kaivokatu.", "corner-up-right", 67)])
        last = best["steps"][-1]
        self.assertEqual((last["glyph"], [last["lng"], last["lat"]]), ("flag", best["line"][-1]))

    def test_the_settings_way_of_travel_and_units(self):
        self.assertEqual(self.ask(FROM, TO)["mode"], "car")
        settings = self.home / ".config/nightdrive/settings"
        settings.mkdir(parents=True)
        (settings / "maps.json").write_text('{"mode": "foot", "units": "miles"}')
        self.assertEqual(self.ask(FROM, TO)["mode"], "foot")
        self.assertEqual(self.ask(FROM, TO, "--mode", "bike")["mode"], "bike")
        self.assertIn("1.6 mi", self.run_cli(FROM, TO).stdout)
        (settings / "maps.json").write_text("{}")
        self.env["LC_TIME"] = "en_GB.UTF-8"
        self.assertIn("1.6 mi", self.run_cli(FROM, TO).stdout, "by the region")
        self.env["LC_TIME"] = "fi_FI.UTF-8"
        self.assertIn("2.7 km", self.run_cli(FROM, TO).stdout)

    def test_how_it_is_asked(self):
        for mode, costing in (("car", "auto"), ("bike", "bicycle"), ("foot", "pedestrian")):
            self.ask(FROM, TO, "--mode", mode)
            path, asked, agent = self.asked[-1]
            self.assertEqual((path, asked["costing"], agent), ("/route", costing, fetch.UA))
        self.assertEqual(asked["locations"], [{"lat": 60.1709, "lon": 24.9414}, {"lat": 60.1868, "lon": 24.9271}])
        self.ask(FROM, TO)
        self.assertEqual(len(self.asked), 3, "the same again from the disk")
        self.ask(FROM, TO, "--via", "60.18,24.93")
        self.assertEqual(self.asked.clients, ["nightdrive.sh"] * 4, "the app's name, by stops too")
        self.assertEqual(valhalla.GAP, 1.1, "a request a second at most, on the public server")

    def test_refused(self):
        for code, said, want in ((154, "Path distance exceeds the max distance limit: 100000 meters", "Too far on foot: the limit is 100 km in a straight line."),
                                 (171, "No suitable edges near location", "There is no road or path near one of the places."),
                                 (442, "No path could be found for input", "No route found on foot."),
                                 (999, "?", "The route service returned an error (400).")):
            self.asked.refuse = (400, {"error_code": code, "error": said})
            r = self.run_cli(FROM, TO, "--mode=foot")
            self.assertEqual((r.returncode, r.stderr.strip()), (1, want))
        self.asked.refuse = (429, {})
        self.assertEqual(self.run_cli(FROM, TO).stderr.strip(), "The route service is busy. Try again in a moment.")
        self.asked.refuse = (200, {"trip": {}})
        self.assertEqual(self.run_cli(FROM, TO).stderr.strip(), "The route service sent an unexpected answer.")

    def test_between_favourites_and_south_of_the_equator(self):
        for name, lat in (("Made-up home", 60.1709), ("Made-up gym", -33.85)):
            p = {"name": name, "id": "", "glyph": "star", "kind": "", "lat": lat, "lng": 24.9, "address": [], "full": [], "brief": "", "cc": "", "zoom": 16, "box": None}
            r = subprocess.run([sys.executable, HERE / "favourites.py", "save"], input=json.dumps(p), env=self.env, capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 0, r.stderr)
        d = self.ask("made-up HOME", "Made-up gym")
        self.assertEqual((d["from"]["name"], d["to"]["lat"]), ("Made-up home", -33.85))
        self.assertEqual(self.ask("-33.85,24.9", FROM)["from"]["lat"], -33.85)
        self.assertEqual(self.ask("60,25", "61, 25")["to"]["lat"], 61, "whole degrees")
        self.assertEqual(self.run_cli("Nowhere at all", FROM).stderr.strip(), "Can't connect to the search service.")

    def test_home_and_work(self):
        r = self.run_cli("home", "work")
        self.assertEqual((r.returncode, r.stderr.strip()), (1, "Your home address isn't set. Add it with: maps address home"))
        for which, (lat, lng) in (("home", route_service.FROM), ("work", route_service.TO)):
            r = subprocess.run([sys.executable, HERE / "favourites.py", "address", which], env=self.env, capture_output=True, text=True, timeout=30,
                               input=json.dumps({"lat": lat, "lng": lng, "address": "Testikatu 1"}))
            self.assertEqual(r.returncode, 0, r.stderr)
        for ends in (("home", "work"), ("Koti", "TYÖ")):
            d = self.ask(*ends)
            self.assertEqual((d["from"]["name"], d["to"]["name"], d["routes"][0]["metres"]), ("Home", "Work", 2653))
        self.assertIn("Home → Work, by car", self.run_cli("home", "work").stdout)

    def test_by_stops(self):
        d = self.ask(FROM, TO, "--via", "60.175,24.93", "--via=-33.85,24.9")
        self.assertEqual([p["name"] for p in d["stops"]], ["60.17500, 24.93000", "-33.85000, 24.90000"])
        asked = self.asked[-1][1]
        self.assertEqual([p["lat"] for p in asked["locations"]], [60.1709, 60.175, -33.85, 60.1868], "the stops in the order given")
        self.assertNotIn("alternates", asked, "it has other ways between two places alone")
        (way,), n = d["routes"], len(self.ask(FROM, TO)["routes"][0]["steps"])
        self.assertEqual([(p["metres"], p["seconds"], p["step"]) for p in way["parts"]], [(2653, 579, 0), (2653, 579, n), (2653, 579, 2 * n)])
        self.assertEqual(way["line"][way["parts"][1]["point"]], way["line"][0], "each part's own beginning on the line")
        self.assertEqual(way["metres"], 3 * 2653)
        arrivals = [way["steps"][i * n - 1]["text"] for i in (1, 2, 3)]
        self.assertTrue(all("stop" in t and "destination" not in t for t in arrivals[:2]) and "destination" in arrivals[2], arrivals)
        said = self.run_cli(FROM, TO, "--via", "60.175,24.93").stdout
        self.assertIn("→ 60.17500, 24.93000 →", said)
        self.assertIn("\nA → B  10 min, 2.7 km\n", said)
        self.assertIn("\nB → C  10 min, 2.7 km\n", said)
        self.assertEqual(len(self.ask(FROM, TO)["routes"][0]["parts"]), 1)
        asked = len(self.asked)
        r = self.run_cli(FROM, TO, *[f"--via=60.17,24.{n}" for n in range(10, 19)])
        self.assertEqual((r.returncode, r.stderr.strip(), len(self.asked)), (1, "Too many stops: at most 8.", asked))

    def test_there_and_back(self):
        d = self.ask(FROM, FROM, "--via", TO)
        self.assertEqual([p["lat"] for p in self.asked[-1][1]["locations"]], [60.1709, 60.1868, 60.1709])
        self.assertEqual((d["from"], len(d["routes"][0]["parts"])), (d["to"], 2))
        asked = len(self.asked)
        for words in ((FROM, FROM), (FROM, TO, "--via", TO)):
            r = self.run_cli(*words)
            self.assertEqual((r.returncode, r.stderr.strip(), len(self.asked)), (1, "The same place is twice in a row.", asked))

    def test_in_words(self):
        r = self.run_cli(FROM, TO)
        self.assertIn("10 min, 2.7 km  (via Mannerheimintie)\n", r.stdout)
        self.assertIn("  1.2 km  Turn right onto Mannerheimintie/E 12.\n", r.stdout)
        self.assertIn("or 12 min, 3.1 km  (via Helsinginkatu, toll)\n", r.stdout)


if __name__ == "__main__":
    unittest.main()
