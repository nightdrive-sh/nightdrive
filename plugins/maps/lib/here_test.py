#!/usr/bin/env python3
"""Where this computer is (here.py, geoclue.py, #5994): by a Place's Wi-Fi without a word to GeoClue, by GeoClue only once the user
has said yes, never to Claude. GeoClue is made up (geoclue_service.py), so are the Places and the network."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent
sys.path.insert(0, str(LIB))
import geoclue  # noqa: E402
import geoclue_service  # noqa: E402

HOME = {"name": "Home", "wifi": ["Net"], "centre": {"lat": 60.1709, "lon": 24.9414, "radius": 150}}
CAMPUS = {"name": "Campus", "wifi": ["eduroam"], "centre": {"lat": 60.45, "lon": 22.28, "radius": 200}}
OFFICE = {"name": "Office", "wifi": ["eduroam"], "centre": {"lat": 60.18, "lon": 24.83, "radius": 200}}


@unittest.skipUnless(shutil.which("dbus-daemon") and importlib.util.find_spec("gi"), "needs dbus-daemon and python3-gobject")
class Where(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        (self.home / ".config/nightdrive/settings").mkdir(parents=True)

    def service(self, *answers):
        s = geoclue_service.Service("deny" if answers == ("deny",) else answers)
        self.addCleanup(s.close)
        return s

    def run_(self, service, *args, places=(), wifi="", locate=None, **env):
        conf = self.home / ".config/nightdrive"
        (conf / "places.json").write_text(json.dumps({"places": list(places)}))
        (conf / "settings/maps.json").write_text(json.dumps({} if locate is None else {"locate": locate}))
        return subprocess.run([sys.executable, LIB / "cli.py", *args], capture_output=True, text=True, timeout=60, env={
            "PATH": "/usr/bin:/bin", "HOME": str(self.home), "NIGHTDRIVE_PLACES_WIFI": wifi, **service.env, **env})

    def ask(self, service, *args, **more):
        r = self.run_(service, "where", "--json", "--window", *args, **more)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_on_a_places_wifi_geoclue_isnt_asked(self):
        s = self.service((61.0, 25.0, 30))
        d = self.ask(s, places=[HOME], wifi="Net", locate=True)
        self.assertEqual((d["lat"], d["lng"], d["place"], d["rough"]), (60.1709, 24.9414, "Home", False))
        self.assertEqual(s.asked(), [])
        r = self.run_(s, "where", places=[HOME], wifi="Net")
        self.assertEqual(r.stdout, "At Home  60.17090,24.94140\n", "in the terminal without a permission, as nothing is sent")

    def test_not_asked_before_the_user_has_said_yes(self):
        s = self.service((61.0, 25.0, 30))
        no_centre = {"name": "Cabin", "wifi": ["Net"]}
        self.assertEqual(self.ask(s, places=[no_centre], wifi="Net"), {"need": "ask", "service": geoclue.service(), "modem": geoclue.modem()})
        self.assertEqual(self.ask(s, locate=False)["need"], "off")
        self.assertEqual(self.ask(s, "--lookup=no", locate=True)["need"], "off", "what was just answered goes first")
        r = self.run_(s, "where")
        self.assertEqual((r.returncode, r.stdout), (1, ""))
        self.assertIn("maps settings", r.stderr)
        self.assertEqual(s.asked(), [])

    def test_the_best_answer_of_geoclue(self):
        s = self.service((61.0, 25.0, 25000), (61.5, 23.77, 38.4))
        d = self.ask(s, "--lookup=yes")
        self.assertEqual(d, {"lat": 61.5, "lng": 23.77, "accuracy": 38, "place": "", "rough": False})
        self.assertEqual(s.asked()[:4], ["GetClient", "DesktopId=nightdrive-maps", "RequestedAccuracyLevel=8", "Start"])
        self.assertEqual(s.asked()[-1], "Stop", "nothing is followed after")
        self.assertEqual(self.run_(s, "where", locate=True).stdout, "Within 38 m of  61.50000,23.77000\n")

    def test_a_rough_one_says_so(self):
        s = self.service((61.0, 25.0, 25000))
        self.assertEqual(self.run_(s, "where", locate=True).stdout, "Only roughly: within 25.0 km of  61.00000,25.00000\n")

    def test_one_network_at_two_places_apart_doesnt_tell(self):
        s = self.service((61.5, 23.77, 30))
        self.assertEqual(self.ask(s, places=[CAMPUS, OFFICE], wifi="eduroam")["need"], "ask")
        nowhere = {"name": "Office", "wifi": ["eduroam"]}
        self.assertEqual(self.ask(s, places=[CAMPUS, nowhere], wifi="eduroam")["need"], "ask", "it may be the one without a centre")
        near = {**OFFICE, "name": "Lab", "centre": {"lat": 60.1805, "lon": 24.8301, "radius": 150}}
        self.assertEqual(self.ask(s, places=[OFFICE, near], wifi="eduroam")["place"], "Office")

    def test_refused_or_not_there(self):
        r = self.run_(self.service("deny"), "where", locate=True)
        self.assertEqual((r.returncode, r.stdout), (1, ""))
        self.assertIn("doesn't let Maps ask", r.stderr)
        gone = self.service()
        gone.own.terminate()
        gone.own.wait()
        self.assertIn("isn't installed", self.run_(gone, "where", locate=True).stderr)

    def test_never_to_claude(self):
        s = self.service((61.5, 23.77, 30))
        for env in ({"CLAUDECODE": "1"}, {"NIGHTDRIVE_MCP": "1"}):
            for hidden in ((), ("--window",), ("--window", "--lookup=yes")):
                r = self.run_(s, "where", "--json", *hidden, places=[HOME], wifi="Net", locate=True, **env)
                self.assertEqual((r.returncode, r.stdout), (1, ""))
                self.assertNotIn("60.17", r.stderr)
        self.assertEqual(s.asked(), [])
        tools = json.loads((LIB / "../mcp.json").read_text())["tools"]
        self.assertTrue(all(t["command"][:2] == ["maps", "claude"] and "where" not in t["command"] for t in tools))

    def test_whose_service_it_is(self):
        conf = self.home / "geoclue"
        (conf / "conf.d").mkdir(parents=True)
        self.assertEqual(geoclue.service(conf), "BeaconDB")
        (conf / "geoclue.conf").write_text("# a comment\n[agent]\nwhitelist=a;b\n\n[wifi]\nenable=true\n")
        self.assertEqual(geoclue.service(conf), "BeaconDB")
        (conf / "conf.d/9.conf").write_text("[wifi]\nurl=https://www.googleapis.com/geolocation/v1/geolocate?key=x%y\n")
        self.assertEqual(geoclue.service(conf), "Google")


if __name__ == "__main__":
    unittest.main()
