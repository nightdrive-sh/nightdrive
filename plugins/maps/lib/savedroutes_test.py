#!/usr/bin/env python3
"""Maps' saved routes (savedroutes.py, routestore.py, #6083) through their command, in a throwaway home: saved, renamed, removed and
brought back; what isn't a route refused; two computers' edits merged; and told by the window's watch."""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent
sys.path.insert(0, str(LIB))
import routestore  # noqa: E402

A, B = {"id": "", "name": "Example Street 1", "glyph": "house", "kind": "", "lat": 60.1709, "lng": 24.9414}, {"id": "N2", "name": "Stadium", "kind": "Stadium", "lat": 60.1868, "lng": 24.9271}
CHARGER = {"id": "", "name": "Example Charging", "glyph": "ev-charger", "kind": "Charging point", "lat": 60.175, "lng": 24.938, "charge": {"to": 60, "kw": 150, "lat": 60.175, "lng": 24.938}, "planned": True}
PICK = {"from": {"lat": 60.1709, "lng": 24.9414}, "to": {"lat": 60.1868, "lng": 24.9271}, "mode": "car", "hold": [[60.1709, 24.9414, None], [60.18, 24.93, 300]]}
ROUTE = {"name": "To the game", "places": [A, CHARGER, B], "mode": "car", "pick": PICK, "start": 80, "winter": True, "way": {"seconds": 1200, "metres": 5300}}


class SavedRoutes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.env = {"PATH": os.environ["PATH"], "HOME": tmp.name}
        self.folder = self.home / ".local/share/nightdrive/maps"

    def ask(self, *args, given=None, status=0):
        r = subprocess.run([sys.executable, str(LIB / "savedroutes.py"), *args], env=self.env, capture_output=True, text=True, timeout=30,
                           input=None if given is None else json.dumps(given))
        self.assertEqual(r.returncode, status, r.stderr)
        return r.stderr.strip() if status else r.stdout.strip()

    def save(self, given):
        return json.loads(self.ask("save", given=given))["saved"]

    def test_saved_renamed_removed_and_back(self):
        self.assertIn("No saved routes yet", self.ask())
        one = self.save({**ROUTE, "name": "  To  the game "})
        self.assertEqual({k: one[k] for k in ROUTE}, ROUTE)
        path = self.folder / f"route-{one['key']}.json"
        self.assertEqual((stat.S_IMODE(path.stat().st_mode), stat.S_IMODE(self.folder.stat().st_mode)), (0o600, 0o700))
        two = self.save({**ROUTE, "name": "Again"})
        self.assertNotEqual(one["key"], two["key"], "the same places under two names")
        self.assertEqual(self.ask(), "Again  (by car, 1 stop)\nTo the game  (by car, 1 stop)")
        named = self.save({"key": one["key"], "name": "Match day"})
        self.assertEqual(({**named, "name": "", "updated": ""}, named["name"]), ({**one, "name": "", "updated": ""}, "Match day"))
        gone = json.loads(self.ask("remove", one["key"]))
        self.assertEqual([d["name"] for d in gone["all"]], ["Again"])
        self.assertIn("removed", self.ask("save", given={"key": one["key"], "name": "x"}, status=1))
        self.assertEqual(self.save(gone["removed"])["name"], "Match day")

    def test_what_isnt_a_route(self):
        for bad in ({"name": ""}, {"places": [A]}, {"places": [A] * 11}, {"places": [A, {**B, "lat": 100}]}, {"mode": "boat"}, {"start": 400}, {"pick": {"hold": []}}, {"places": [A, {**B, "glyph": 3}]},
                    {"key": "../../secret"}, {"way": {"seconds": "x", "metres": 1}}, {"places": [A, {**CHARGER, "charge": {"to": 60}}, B]}):
            self.ask("save", given={**ROUTE, **bad}, status=1)
        self.ask("save", given=[], status=1)
        self.ask("remove", "--help", status=1)
        self.assertEqual(self.ask("list", "--json"), "[]")
        (self.folder / ("route-" + "0" * 16 + ".json")).write_text('{"name": "cut o')
        self.assertEqual(self.ask("list", "--json"), "[]")

    def test_two_edits(self):
        def doc(at, **more):
            return {**ROUTE, "key": "ab" * 8, "created": "2026-12-01T00:00:00+00:00", "updated": f"2026-12-0{at}T00:00:00+00:00", **more}
        base, named, moved = doc(1), doc(3, name="Match day"), doc(2, places=[A, B], pick=None)
        for mine, theirs in ((named, moved), (moved, named)):
            both = routestore.merge(base, mine, theirs)
            self.assertEqual((both["name"], len(both["places"]), both["pick"], both["updated"]), ("Match day", 2, None, named["updated"]))
            self.assertTrue(routestore.valid(both))
            self.assertEqual(len(routestore.merge(None, mine, theirs)["places"]), 3, "the later one whole, when they never agreed")

    def test_the_windows_watch_tells_them(self):
        p = subprocess.Popen([sys.executable, str(LIB / "favourites.py"), "watch"], env=self.env, stdout=subprocess.PIPE, text=True)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        self.assertEqual([json.loads(p.stdout.readline()) for _ in range(2)], [[], {"routes": []}])
        key = self.save(ROUTE)["key"]
        self.assertEqual([d["key"] for d in json.loads(p.stdout.readline())["routes"]], [key])


if __name__ == "__main__":
    unittest.main()
