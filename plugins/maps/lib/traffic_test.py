#!/usr/bin/env python3
"""Traffic disturbances (traffic.py, #6064): Fintraffic's messages in Maps' shape, how its feeds are asked, those on a route, and a second,
made-up source (testland.py) beside it in all of it: the map's layer, the terminal and Claude's tool, one failing without the other."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import digitraffic  # noqa: E402
import route_service  # noqa: E402
import traffic  # noqa: E402
import traffic_service  # noqa: E402
import trafficway  # noqa: E402

FROM, TO = (",".join(map(str, p)) for p in (route_service.FROM, route_service.TO))
HELSINKI, STOCKHOLM = "24.8,60.1,25.1,60.3", "17.8,59.2,18.3,59.5"
WAY = traffic_service.WAY
FIELDS = {"id", "source", "kind", "title", "details", "language", "start", "end", "severity", "link", "lines", "at"}


class Traffic(unittest.TestCase):
    def setUp(self):
        env, self.asked = traffic_service.start(self)
        ways, self.routes = route_service.start(self)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name) / "cache/nightdrive/maps/traffic"
        self.env = {"PATH": os.environ["PATH"], "HOME": tmp.name, "XDG_CACHE_HOME": tmp.name + "/cache", "LANG": "C.UTF-8", "no_proxy": "*", "TZ": "Europe/Helsinki",
                    **env, "MAPS_VALHALLA": ways, "MAPS_PHOTON": "http://127.0.0.1:9", "MAPS_NOMINATIM": "http://127.0.0.1:9"}

    def run_it(self, script, *args):
        return subprocess.run([sys.executable, HERE / script, *args], env=self.env, capture_output=True, text=True, timeout=30)

    def ask(self, script, *args):
        r = self.run_it(script, *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def layer(self, box=HELSINKI):
        return self.ask("traffic.py", "layer", box)

    def feeds(self):
        return sorted(name for name, *_ in self.asked)

    def older(self, by):
        """The copies on the disk as if asked for so many seconds ago"""
        for f in self.cache.glob("*.json"):
            d = json.loads(f.read_text())
            f.write_text(json.dumps({**d, "tried": d["tried"] - by, "read": d["read"] and d["read"] - by}))

    def test_the_layer(self):
        d = self.layer()
        for i in d["items"]:
            self.assertEqual(set(i), FIELDS)
        self.assertEqual(sorted((i["source"], i["kind"], i["title"], i["severity"]) for i in d["items"]), [
            ("digitraffic", "accident", "Tie 13, Mikkeli", ""), ("digitraffic", "closed", "Tie 2250, Pöytyä", ""), ("digitraffic", "closed", "Tie 2250, Pöytyä", "high"),
            ("digitraffic", "roadwork", "Tie 9, Loimaa", "medium"), ("testland", "other", "Forest Road", ""), ("testland", "roadwork", "North Road", "high")],
            "not what is over, to come, taken back, an area or broken; an unknown kind is other")
        accident = next(i for i in d["items"] if i["kind"] == "accident")
        self.assertEqual(accident["details"], "Välillä Kattilansilta - Sattilantien risteys.\nAjokaista suljettu liikenteeltä")
        self.assertEqual((accident["language"], accident["end"], accident["link"]), ("fi", 0, "https://liikennetilanne.fintraffic.fi/"))
        self.assertLess(abs(accident["start"] - time.time() + 3600), 60)
        self.assertEqual([k["id"] for k in d["kinds"]], ["accident", "closed", "roadwork", "other"])
        self.assertEqual([(s["id"], s["area"]["name"], s["credit"]["licence"], s["asked"], s["whole"], s["trouble"]) for s in d["sources"]],
                         [("digitraffic", "Finland", "CC BY 4.0", True, True, ""), ("testland", "Testland", "Open Test Licence", True, False, "")])
        self.assertEqual(d["covers"], "Finland and Testland")

    def test_how_it_is_asked(self):
        self.layer()
        self.assertEqual(self.feeds(), ["jams", "roadworks", "traffic-announcements"])
        for name, query, headers in self.asked:
            if name == "jams":
                self.assertEqual(query, {"box": "24,60,26,61"}, "whole degrees round it, not where the user looks")
            else:
                self.assertEqual((query, headers["Digitraffic-User"], headers["Accept-Encoding"]), ({}, "Nightdrive/Maps", "gzip"), "the whole country")
        self.layer("24.85,60.12,25.05,60.2")
        self.assertEqual(len(self.asked), 3, "from the disk")
        self.older(100)
        self.layer()
        self.assertEqual(self.feeds()[:2], ["jams", "jams"], "each feed at its own pace")
        self.assertEqual(len(self.asked), 4)
        self.older(100)
        self.layer()
        self.assertEqual((self.feeds().count("traffic-announcements"), self.feeds().count("roadworks")), (2, 1))

    def test_elsewhere_nothing_is_asked(self):
        d = self.layer(STOCKHOLM)
        self.assertEqual((d["items"], [s["asked"] for s in d["sources"]], self.asked), ([], [False, False], []))
        self.env["MAPS_TRAFFIC"] = ""
        d = self.layer()
        self.assertEqual((d["items"], d["sources"], d["covers"]), ([], [], ""))
        self.assertEqual(self.run_it("traffic.py", "layer", "1,2,3").returncode, 2)
        self.assertEqual(self.layer("-1.5,-2,3,4")["items"], [], "west and south of nought")

    def test_one_fails_alone(self):
        self.asked.refuse["jams"] = 500
        d = self.layer()
        self.assertEqual(({i["source"] for i in d["items"]}, [s["trouble"] for s in d["sources"]]), ({"digitraffic"}, ["", "Testland's traffic can't be read."]))
        self.asked.refuse = {"traffic-announcements": 429}
        self.older(1000)
        d = self.layer()
        self.assertEqual({i["source"] for i in d["items"]}, {"digitraffic", "testland"})
        self.assertEqual(d["sources"][0]["trouble"], "The traffic service is busy. Try again in a moment.")
        self.assertEqual(sum(i["kind"] == "accident" for i in d["items"]), 1, "a quarter of an hour old does")
        count = len(self.asked)
        self.layer()
        self.assertEqual(len(self.asked), count, "not tried again at once")
        self.older(1000)
        self.assertEqual(sum(i["kind"] == "accident" for i in self.layer()["items"]), 0, "an old accident isn't shown")

    def test_a_source_that_slips(self):
        """Not only an error of its own words: whatever goes wrong in one is that one's trouble"""
        self.asked.testland[:] = [5]
        d = self.layer()
        self.assertEqual(({i["source"] for i in d["items"]}, d["sources"][1]["trouble"]), ({"digitraffic"}, "The traffic service sent an unexpected answer."))

    def test_on_a_route(self):
        d = self.ask("cli.py", "traffic", "--json", "--route", FROM, TO)
        self.assertEqual([(i["kind"], i["source"]) for i in d["items"]], [("accident", "digitraffic"), ("roadwork", "digitraffic"), ("roadwork", "testland")],
                         "accidents first, then in driving order; not the road it crosses, nor those elsewhere")
        far = [i["metres"] for i in d["items"]]
        self.assertTrue(0 < far[1] < far[0] < far[2] < d["way"]["metres"], far)
        self.assertEqual((d["here"], d["all"], d["trouble"]), (True, True, ""))
        each = self.ask("cli.py", "traffic", "--json", "--ways", "--route", FROM, TO)["ways"]
        self.assertEqual([[i["id"] for i in w["items"]] for w in each], [[i["id"] for i in d["items"]]] * 2, "the window's: of both ways, which are alike here")
        text = self.run_it("cli.py", "traffic", "--route", FROM, TO).stdout
        for words in ("Accident: Tie 13, Mikkeli", "Road work: North Road", "Source: Fintraffic / digitraffic.fi, CC BY 4.0", "Source: Testland Roads, Open Test Licence"):
            self.assertIn(words, text)
        self.asked.feeds.update({"traffic-announcements": [], "roadworks": []})
        self.asked.testland.clear()
        self.older(1000)
        self.assertIn("No traffic disturbances on the route.", self.run_it("cli.py", "traffic", "--route", FROM, TO).stdout)

    def test_a_route_partly_known(self):
        self.env["MAPS_TRAFFIC"] = "testland"
        d = self.ask("cli.py", "traffic", "--json", "--route", FROM, TO)
        self.assertEqual((d["here"], d["all"], [i["title"] for i in d["items"]]), (True, False, ["North Road"]))
        self.assertIn("covers only Testland", self.run_it("cli.py", "traffic", "--route", FROM, TO).stdout)

    def test_near(self):
        d = self.ask("cli.py", "traffic", "--json", "--near", FROM, "--limit", "2")
        self.assertEqual((len(d["items"]), d["more"]), (2, 3), "Pöytyä is further off than 50 km")
        self.assertLessEqual(d["items"][0]["metres"], d["items"][1]["metres"])
        self.assertIn("covers only Finland and Testland", self.run_it("cli.py", "traffic", "--near", "59.33,18.06").stdout)

    def test_claude(self):
        d = self.ask("claude.py", "traffic", "--route", FROM, TO)
        self.assertEqual([i["kind"] for i in d["disturbances"]], ["Accident", "Road work", "Road work"])
        self.assertEqual((d["covered"], d["left_out"], d["trouble"]), ("yes", 0, ""))
        self.assertEqual(d["credit"], ["Fintraffic / digitraffic.fi, CC BY 4.0", "Testland Roads, Open Test Licence"])
        self.assertIsNone(d["disturbances"][0]["until"])
        self.assertRegex(d["disturbances"][1]["until"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d[+]0[23]:00$")
        self.assertEqual(self.ask("claude.py", "traffic", "--near", "59.33,18.06")["covered"], "no")
        self.assertIn("isn't told to Claude", self.run_it("claude.py", "traffic", "--route", "home", TO).stderr)

    def test_phases(self):
        """Of a work in several phases, what holds now"""
        now = time.time()
        phase = lambda start, end, kind, limit: {"timeAndDuration": {"startTime": traffic_service.stamp(now + start), "endTime": traffic_service.stamp(now + end)}, "severity": "low",       # noqa: E731
                                                  "workTypes": [{"type": "x", "description": kind}], "restrictions": [{"type": limit, "restriction": {"name": limit.title()}}]}
        f = traffic_service.message("roadwork", {"type": "Point", "coordinates": [25, 61]})
        a = f["properties"]["announcements"][0]
        a["features"] = [{"name": "Road Closed"}, {"name": "Detour"}]
        a["roadWorkPhases"] = [phase(-7200, -3600, "Bridge", "road closed"), phase(-3600, 3600, "Paving", "detour")]
        d = digitraffic._one(f["properties"], f["geometry"], now)
        self.assertEqual((d["kind"], d["severity"], d["details"].splitlines()[1:]), ("roadwork", "low", ["Paving", "Detour"]))
        self.assertEqual(digitraffic._one(f["properties"], f["geometry"], now - 5000)["kind"], "closed")


        # Between two phases nothing holds: the road is open, though it was closed and the whole goes on
        a["roadWorkPhases"][1] = phase(7200, 9000, "Paving", "detour")
        d = digitraffic._one(f["properties"], f["geometry"], now)
        self.assertEqual((d["kind"], d["severity"], d["details"].splitlines()[1:]), ("roadwork", "", ["Bridge, Paving"]))
        a["roadWorkPhases"] = [phase(-7200, -3600, "Bridge", "road closed")]
        self.assertEqual(digitraffic._one(f["properties"], f["geometry"], now)["kind"], "roadwork")

    def test_near_a_long_straight_road(self):
        """Thinned it has only its ends: how far it is goes by the road, not by them"""
        self.asked.feeds.update({"traffic-announcements": [], "roadworks": [
            traffic_service.message("roadwork", traffic_service.lines([(25.0, 62.0), (25.1, 62.0), (25.2, 62.0)]), situationId="ON"),
            traffic_service.message("roadwork", {"type": "Point", "coordinates": [25.05, 62.011]}, situationId="BESIDE")]})
        d = self.ask("cli.py", "traffic", "--json", "--near", "62.0,25.05", "--limit", "1")
        self.assertEqual(([i["id"] for i in d["items"]], d["more"]), (["digitraffic:ON"], 1))
        self.assertLess(d["items"][0]["metres"], 10)

    @unittest.skipIf(os.geteuid() == 0, "root writes anywhere")
    def test_a_disk_that_cannot_be_written(self):
        """costs the copy, not the answer"""
        self.cache.mkdir(parents=True, exist_ok=True)
        self.cache.chmod(0o500)
        self.addCleanup(self.cache.chmod, 0o700)
        d = self.layer()
        self.assertEqual({i["source"] for i in d["items"]}, {"digitraffic", "testland"})
        self.assertEqual([s["trouble"] for s in d["sources"]], ["", ""])


class Way(unittest.TestCase):
    """Which road is the route's own"""
    LINE = [[25, 61], [25.1, 61], [25.1, 61.05]]       # 5.4 km east, 5.6 km north

    def on(self, *lines, at=(0, 0)):
        return [m for _, m in trafficway.on([{"lines": [list(map(list, line)) for line in lines], "at": list(at)}], self.LINE, 11000)]

    def test_its_own_a_crossing_and_one_beside(self):
        self.assertEqual(len(self.on([(25.02, 61.0001), (25.06, 61.0001)])), 1, "11 m off: the two maps differ")
        self.assertEqual(self.on([(25.06, 61.0001), (25.02, 61.0001)]), self.on([(25.02, 61.0001), (25.06, 61.0001)]), "drawn the other way round")
        self.assertEqual(self.on([(25.05, 60.99), (25.05, 61.01)]), [], "a crossing")
        self.assertEqual(self.on([(25.05, 60.9999), (25.05, 61.0001)]), [], "a short one across it")
        self.assertEqual(self.on([(25.02, 61.001), (25.06, 61.001)]), [], "a road 110 m beside it")
        self.assertAlmostEqual(self.on([(25.09, 61), (25.13, 61)])[0], 4870, delta=60, msg="it turns off after half a kilometre")
        self.assertEqual(self.on([(25.097, 61), (25.14, 61)]), [], "160 m of two kilometres")

    def test_a_point(self):
        self.assertAlmostEqual(self.on(at=(25.1, 61.025))[0], 8200, delta=100)
        self.assertEqual(self.on(at=(25.05, 61.001)), [])

    def test_there_and_back(self):
        line = [[25, 61], [25.1, 61], [25, 61]]
        found = trafficway.on([{"lines": [[[25.02, 61], [25.03, 61]]], "at": [25.025, 61]}], line, 10800)
        self.assertLess(found[0][1], 1200, "where one first comes by")

    def test_thinned(self):
        line = traffic._thin([[25 + i / 10000, 61 + (0.00001 if i % 2 else 0)] for i in range(100)])
        self.assertEqual(len(line), 2)


if __name__ == "__main__":
    unittest.main()
