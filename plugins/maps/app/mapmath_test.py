#!/usr/bin/env python3
"""MapMath.js (#5930): a time zone's city out of zone.tab, the scale bar's lengths, a view read from a file. It is QML's
JavaScript, so it runs in Quickshell (offscreen) and its answers are read back here."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
TAB = "# a comment\\nFI\\t+6010+02458\\tEurope/Helsinki\\nUS\\t+404251-0740023\\tAmerica/New_York\\tEastern (most areas)\\n"
RUNNER = """
import QtQuick
import Quickshell
import "%s" as M
ShellRoot { Timer { running: true; interval: 1; onTriggered: {
    const tab = "%s", at = (lat, zoom) => ({ lng: 0, lat: lat, zoom: zoom })
    console.warn("RESULT " + JSON.stringify({
        helsinki: M.zoneView(tab, "Europe/Helsinki"), york: M.zoneView(tab, "America/New_York"), none: M.zoneView(tab, "Mars/Base"),
        km: M.scale(at(0, 10), 110, false), m: M.scale(at(60, 17), 110, false), mi: M.scale(at(0, 10), 110, true), ft: M.scale(at(60, 17), 110, true),
        bad: [M.valid(null), M.valid({}), M.valid({ lng: 1, lat: "2", zoom: 3 }), M.valid({ lng: 1, lat: NaN, zoom: 3 })],
        far: M.valid({ lng: 190, lat: 99, zoom: 40 }), over: M.pan({ lng: 179.9, lat: 0, zoom: 5 }, 90, 0),
        offset: [M.offset(at(0, 5), 1, 0), M.offset({ lng: 179.9, lat: 0, zoom: 5 }, -179.9, 1)],
        city: M.placeView({ lng: 25, lat: 60, zoom: 11, box: [24.8, 59.9, 25.2, 60.3] }, 800, 600, at(0, 3)),
        country: M.placeView({ lng: 2, lat: 47, zoom: 5, box: [-178, -50, 172, 51] }, 800, 600, at(0, 3)),
        cafe: [M.placeView({ lng: 2, lat: 47, zoom: 16.5, box: null }, 800, 600, at(0, 3)).zoom, M.placeView({ lng: 2, lat: 47, zoom: 16.5 }, 800, 600, at(0, 18)).zoom],
        route: M.boxView([24.8, 59.9, 25.2, 60.3], 800, 600), spot: M.boxView([25, 60, 25, 60], 800, 600),
        outside: [[25, 60, 9], [28.5, 60, 9], [26.2, 60, 9], [10, 60, 2], [25, 62.5, 9], [25, 61.5, 12], [-155, 60.5, 9]].map(v => M.outside({ lng: v[0], lat: v[1], zoom: v[2] }, 800, 600,
            [[24, 59], [26, 59], [26, 62], [25, 61], [24, 62]])),
        metres: M.metres(25, 60, 25.001, 60.001),
        long: [40, 999, 2653, 179078].map(m => M.distance(m, false)), miles: [40, 2653, 179078].map(m => M.distance(m, true)),
        took: [5, 579, 3599, 7488].map(M.duration) }))
    Qt.quit()
} } }
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class MapMath(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(HERE / "MapMath.js", d)
            (Path(d) / "shell.qml").write_text(RUNNER % ("MapMath.js", TAB))
            env = {**os.environ, "HOME": d, "XDG_RUNTIME_DIR": d, "QT_QPA_PLATFORM": "offscreen", "NO_COLOR": "1"}
            r = subprocess.run(["qs", "-p", d], env=env, capture_output=True, text=True, timeout=60)
        found = re.search(r"RESULT (\{.*\})", r.stdout + r.stderr)
        assert found, r.stdout + r.stderr
        cls.r = json.loads(found[1])

    def test_zones(self):
        self.assertAlmostEqual(self.r["helsinki"]["lat"], 60.1667, 3)
        self.assertAlmostEqual(self.r["helsinki"]["lng"], 24.9667, 3)
        self.assertAlmostEqual(self.r["york"]["lat"], 40.7142, 3)
        self.assertAlmostEqual(self.r["york"]["lng"], -74.0064, 3)
        self.assertIsNone(self.r["none"])

    def test_scale(self):
        self.assertEqual([self.r[k]["label"] for k in ("km", "m", "mi", "ft")], ["5 km", "20 m", "5 mi", "100 ft"])
        for k in ("km", "m", "mi", "ft"):
            self.assertTrue(40 <= self.r[k]["width"] <= 110, self.r[k])

    def test_views(self):
        self.assertEqual(self.r["bad"], [None] * 4)
        self.assertEqual((self.r["far"]["lng"], self.r["far"]["zoom"]), (-170, 20))
        self.assertLess(self.r["far"]["lat"], 85.06)
        self.assertTrue(-180 <= self.r["over"]["lng"] < -170, "on over the date line")

    def test_a_route_whole_and_in_words(self):
        r = self.r["route"]
        self.assertAlmostEqual(r["lng"], 25, 6)
        px = 512 * 2 ** r["zoom"]
        self.assertLessEqual(0.4 / 360 * px, 800.01)
        self.assertAlmostEqual(r["lat"], 60.1, 1)
        self.assertEqual(self.r["spot"]["zoom"], 17, "two ends side by side aren't looked at from any closer")
        self.assertEqual(self.r["long"], ["40 m", "999 m", "2.7 km", "179 km"])
        self.assertEqual(self.r["miles"], ["130 ft", "1.6 mi", "111 mi"])
        self.assertEqual(self.r["took"], ["1 min", "10 min", "1 h 0 min", "2 h 5 min"])

    def test_a_view_outside_an_area(self):
        self.assertEqual(self.r["outside"], [False, True, False, False, True, True, True], "inside it, beside it, over its edge, round all of it, over it, in its notch, on the other side of the earth")
        self.assertAlmostEqual(self.r["metres"], 124.5, 0)

    def test_a_found_place_fits_the_window(self):
        near, over = self.r["offset"]
        self.assertAlmostEqual(near["x"], 512 * 32 / 360, 3)
        self.assertAlmostEqual(over["x"], 0.2 * 512 * 32 / 360, 3, "the near way over the date line")
        self.assertLess(over["y"], 0, "north is up")
        self.assertTrue(9 <= self.r["city"]["zoom"] < 10.5, self.r["city"])
        self.assertEqual(self.r["country"]["zoom"], 3, "not the whole world for France's islands")
        self.assertEqual(self.r["cafe"], [16.5, 18], "no further off than one is")


if __name__ == "__main__":
    unittest.main()
