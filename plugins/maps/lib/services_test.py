#!/usr/bin/env python3
"""Services near a place by their kind (services.py, #6009), against a stand-in for the map's tiles and Nominatim: which are
found and in what order, what is asked and how often, open now, and the terminal's and Claude's words for them."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fetch  # noqa: E402
import mvt  # noqa: E402
import nominatim  # noqa: E402
import services  # noqa: E402
import tile_service  # noqa: E402

AT = tile_service.MIDDLE
BOX = [24.93, 60.165, 24.97, 60.175]


class Services(unittest.TestCase):
    def setUp(self):
        base, self.asked = tile_service.start(self)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.env = {"PATH": os.environ["PATH"], "HOME": tmp.name, "XDG_CACHE_HOME": tmp.name + "/cache", "XDG_STATE_HOME": tmp.name + "/state", "LANG": "C.UTF-8",
                    "no_proxy": "*", "MAPS_TILES": base, "MAPS_NOMINATIM": base, "NIGHTDRIVE_PLACES_WIFI": ""}
        for patch in (mock.patch.dict(os.environ, self.env, clear=True), mock.patch.object(services, "TILES", base),
                      mock.patch.object(nominatim, "BASE", base), mock.patch.object(nominatim, "GAP", 0)):
            patch.start()
            self.addCleanup(patch.stop)

    def paths(self, start):
        return [q for p, q, _ in self.asked if p.startswith(start)]

    def names(self, *args, **more):
        return [p["name"] for p in services.near(*args, **more)["places"]]

    def test_an_area_nearest_first(self):
        found = services.area("restaurant", BOX, AT)
        self.assertEqual([(p["id"], p["name"], p["kind"]) for p in found],
                         [("N1", "Always", "Restaurant"), ("N2", "Never", "Restaurant"), ("W3", "Unknown", "Fast food"), ("R4", "Far", "Restaurant")])
        self.assertEqual([round(p["metres"], -1) for p in found], [50, 100, 200, 900])
        self.assertEqual({a for _, _, a in self.asked}, {fetch.UA})
        self.assertEqual(self.paths("/lookup"), [], "the places need nothing but the map's tiles")
        count = len(self.asked)
        self.assertEqual([p["name"] for p in services.area("fuel", BOX, AT)], ["Pump"])
        self.assertEqual(len(self.asked), count, "another kind there from the disk")
        self.assertEqual([p["name"] for p in services.area("restaurant", [24.93, 60.165, 24.945, 60.175], AT)], ["Always", "Never", "Unknown"], "only what is in the box")

    def test_too_large_an_area_asks_nothing(self):
        with self.assertRaisesRegex(fetch.Error, "Zoom in"):
            services.area("restaurant", [24, 60, 26, 61], AT)
        self.assertEqual(self.asked, [])

    def test_a_box_over_the_date_line(self):
        self.assertEqual({x for x, _ in services.tiles([179.99, 0, -179.99, 0.01])}, {0, 2 ** 14 - 1})

    def test_new_weeks_tiles(self):
        self.asked.week = "old"
        services._template()
        self.asked.week = "new"
        self.assertEqual(len(services.area("fuel", BOX, AT)), 1, "the old address is gone: asked again")

    def test_offline(self):
        services.near("restaurant", *AT)
        for f in (self.home / "cache").rglob("*.json"):
            if "known" in f.parts:
                f.write_text(json.dumps({i: {**k, "at": 1} for i, k in json.loads(f.read_text()).items()}))
            os.utime(f, (1, 1))
        self.asked.refuse = ("/new", "/lookup")
        d = services.near("restaurant", *AT)
        self.assertEqual(len(d["places"]), 4, "what was found before does")
        self.assertIn("503", d["trouble"])
        self.assertTrue(d["places"][0]["open"], "its hours too")
        for f in (self.home / "cache").rglob("*.json"):
            f.unlink()
        self.asked.refuse = ("/new",)
        with self.assertRaisesRegex(fetch.Error, "503"):
            services.near("restaurant", *AT)

    def test_hours_and_open_now(self):
        d = services.near("restaurant", *AT)
        self.assertEqual([(p["name"], p["open"], p["brief"]) for p in d["places"]],
                         [("Always", True, "Testikatu 1"), ("Never", False, "Testikatu 2"), ("Unknown", None, "Testikatu 3"), ("Far", None, "")])
        self.assertEqual(len(self.paths("/lookup")), 1, "one request for them all")
        services.near("restaurant", *AT)
        self.assertEqual(len(self.paths("/lookup")), 1, "also for the one it doesn't have")
        self.assertEqual(self.names("restaurant", *AT, open_now=True), ["Always", "Unknown", "Far"], "one whose hours aren't known isn't closed")

    def test_only_the_nearest_are_looked_up(self):
        many = [("N%d" % (100 + i), "restaurant", "R%d" % i, 5 * i, 0, {}) for i in range(80)]
        with mock.patch.object(tile_service, "PLACES", many), mock.patch.object(tile_service.tile, "__defaults__", (many,)):
            found = services.area("restaurant", BOX, AT)
            services.more(found)
        self.assertEqual(len(found), 80)
        self.assertEqual([len(q["osm_ids"].split(",")) for q in self.paths("/lookup")], [50])

    def test_hours_that_fail_leave_the_places(self):
        self.asked.refuse = ("/lookup",)
        d = services.near("restaurant", *AT)
        self.assertEqual((len(d["places"]), {p["open"] for p in d["places"]}), (4, {None}))
        self.assertIn("503", d["trouble"])

    def test_the_open_one_further_off(self):
        many = [("N%d" % (100 + i), "fuel", "Closed", 5 * i, 0, {"opening_hours": "Mo-Su off"}) for i in range(12)] + [("N200", "fuel", "Night", 2000, 0, {"opening_hours": "24/7"})]
        with mock.patch.object(tile_service, "PLACES", many), mock.patch.object(tile_service.tile, "__defaults__", (many,)):
            self.assertEqual(self.names("fuel", *AT, limit=10, open_now=True), ["Night"])

    def test_far_north(self):
        self.assertEqual(services.near("restaurant", 78.22, 15.65)["places"], [], "more tiles, not too large an area")

    def test_only_from_the_disk(self):
        places = services.area("restaurant", BOX, AT)
        self.assertEqual(services.more(places, kept_only=True), {"more": {}, "trouble": ""})
        services.more(places)
        self.assertEqual(len(services.more(places, kept_only=True)["more"]), 4)
        self.assertEqual(len(self.paths("/lookup")), 1)

    def test_the_files_dont_tell_where(self):
        services.near("restaurant", *AT)
        x, y = services._spot(*AT)
        names = [f.name for f in (self.home / "cache").rglob("*") if f.is_file()]
        self.assertFalse([n for n in names if str(x) in n and str(y) in n], names)

    def test_private_parking_is_left_out(self):
        self.assertEqual([p["id"] for p in services.near("parking", *AT, limit=1)["places"]], ["N7"])

    def test_what_is_no_tile(self):
        for junk in (b"\x1a", b"<html>", b"\x1a\x05\x0a\x03poi\x12\x7f", b"\xff" * 9):
            with self.assertRaises(ValueError, msg=junk):
                mvt.points(junk, "poi", 14, 0, 0)
        self.assertEqual(mvt.points(b"", "poi", 14, 0, 0), [])

    def run_it(self, script, *args, **env):
        return subprocess.run([sys.executable, HERE / script, *args], env={**self.env, **env}, capture_output=True, text=True, timeout=30)

    def test_the_terminal(self):
        r = self.run_it("cli.py", "search", "--kind", "restaurant", "--open", "--at", "60.17,24.94")
        rows = [row.split("  ") for row in r.stdout.replace("    ", "").splitlines()]
        self.assertEqual([row[-3:-1] for row in rows], [["Always, Testikatu 1", "open"], ["Unknown, Testikatu 3", "hours unknown"], ["Far", "hours unknown"]], r.stderr)
        for wrong in (["search"], ["search", "--open", "pizza"], ["search", "--kind", "fuel", "pizza"], ["search", "--kind", "fuel"]):
            r = self.run_it("cli.py", *wrong)
            self.assertEqual((r.returncode, r.stdout), (1, ""), wrong)
        self.assertIn("Nothing found within 3.0 km", self.run_it("cli.py", "search", "--kind", "hotel", "--at", "60.17,24.94").stderr)

    def test_claude(self):
        r = self.run_it("claude.py", "search", "--kind=restaurant", "--near=60.17,24.94", "--limit=2")
        d = json.loads(r.stdout)
        self.assertEqual([(p["place"], p["name"], p["open_now"], p["km"], p["hours"]) for p in d["places"]],
                         [("N1", "Always", True, 0.05, "24/7"), ("N2", "Never", False, 0.1, "Mo-Su off")])
        # Where the map was left is often home: never searched from by itself
        state = self.home / "state/maps"
        state.mkdir(parents=True)
        (state / "place.json").write_text(json.dumps({"rest": {"view": {"lat": 60.17, "lng": 24.94, "zoom": 13}}}))
        for wrong in (["--kind=restaurant"], ["--open", "--near=60.17,24.94"], ["--kind=charging", "--near=60.17,24.94"], ["--kind=fuel", "--near=60.17,24.94", "--", "pizza"], []):
            r = self.run_it("claude.py", "search", *wrong)
            self.assertEqual((r.returncode, r.stdout), (1, ""), wrong)

    def test_the_tool_has_the_kinds(self):
        tool = next(t for t in json.loads((HERE.parent / "mcp.json").read_text())["tools"] if t["name"] == "maps_search")
        self.assertEqual(tool["inputSchema"]["properties"]["kind"]["enum"], services.CHOICES)


if __name__ == "__main__":
    unittest.main()
