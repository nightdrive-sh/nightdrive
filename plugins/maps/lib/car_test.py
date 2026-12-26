#!/usr/bin/env python3
"""The charge on arrival in the user's electric car (#6016): car.py's sum, the window's (app/Charge.js) the same, `maps route` and
Claude's tool telling it, and the list of cars (cars.json) sound."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import car  # noqa: E402
import chargers  # noqa: E402
import route_service  # noqa: E402

FROM, TO = (",".join(map(str, p)) for p in (route_service.FROM, route_service.TO))
CARS = json.loads((HERE / "cars.json").read_text())["cars"]
MINE = {"name": "Test car", "usable": 50, "use": 20, "plug": "ccs", "dc": 100, "ac": 11}


def route(*parts):
    """Of steps' metres, each part a list of them"""
    steps = [{"metres": m, "drive": m} for part in parts for m in part]
    starts = [sum(len(p) for p in parts[:i]) for i in range(len(parts))]
    return {"steps": steps, "parts": [{"step": s} for s in starts]}


# (route, start, winter): 50 kWh at 20 kWh/100 km is 0.4 % a kilometre
CASES = [(route([50000, 50000]), 80, 0), (route([50000], [50000, 25000]), 80, 25), (route([100000], [150000, 0], [10000]), 80, 0),
         (route([200000]), 80, 0), (route([199999]), 80, 0), (route([0]), 10, 0), (route([0], [300000]), 100, 50)]
# The same with a stop to charge at: (route, start, winter, charging by place)
CHARGED = [(route([150000], [150000]), 80, 0, [None, {"to": 80, "kw": 150}, None]), (route([50000], [50000]), 80, 25, [None, {"to": 40, "kw": 50}]),
           (route([250000], [50000]), 80, 0, [None, {"to": 80, "kw": 50}]), (route([50000], [50000]), 80, 0, [{"to": 90, "kw": 50}, None, {"to": 80, "kw": 50}])]


class Sum(unittest.TestCase):
    def test_speed(self):
        self.assertEqual(car.drive(1000, 1000 / 50 * 3.6), 1000, "slower isn't counted as less")
        self.assertEqual(car.drive(1000, 1000 / 90 * 3.6), 1000)
        self.assertEqual([car.drive(1000, 1000 / v * 3.6) for v in (100, 120)], [1100, 1364])
        self.assertEqual((car.drive(5000, 0), car.drive(5000, 600, ferry=True)), (5000, 0))

    def test_what_is_left(self):
        got = [car.arrive(r, {**MINE, "start": start, "winter": winter}) for r, start, winter in CASES]
        self.assertEqual(got, [{"at": [80, 40], "out": None}, {"at": [80, 55, 18], "out": None}, {"at": [80, 40, None, None], "out": 200000},
                               {"at": [80, 0], "out": None}, {"at": [80, 0], "out": None}, {"at": [10, 10], "out": None}, {"at": [100, 100, None], "out": 166667}])

    def test_with_a_stop_to_charge_at(self):
        a, b, c, d = [car.arrive(r, {**MINE, "start": start, "winter": winter}, charging) for r, start, winter, charging in CHARGED]
        self.assertEqual((a["at"], a["out"], a["there"][1]["to"], a["there"][0], a["there"][2]), ([80, 20, 20], None, 80, None, None))
        self.assertEqual(a["charging"], a["there"][1]["seconds"])
        # 15 kWh at 100 kW to a half, and 15 more slowing down to 50 kW
        self.assertAlmostEqual(a["charging"], car.SETTLE + 540 + 540 * 1.386, delta=5)
        self.assertEqual((b["at"], b["there"][1]), ([80, 55, 30], {"to": 55, "seconds": 0}), "there is more than that already")
        self.assertEqual((c["at"], c["out"], c["charging"]), ([80, None, None], 200000, 0), "it never got there")
        self.assertEqual(d, {"at": [80, 60, 40], "out": None}, "one made the start or the end is no stop on the way")
        wants = {"least_stop": 10, "least_end": 20}
        self.assertEqual([car.lasts(x, w) for x, w in ((a, wants), (a, {**wants, "least_stop": 21}), (a, {**wants, "least_end": 21}), (c, wants))], [True, False, False, False])

    def test_the_curve(self):
        self.assertEqual([round(car.power(MINE, 300, p), 6) for p in (10, 50, 65, 80, 100)], [100, 100, 75, 50, 5])
        self.assertEqual(car.power(MINE, 50, 60), 50, "the charger's own is the limit")
        self.assertEqual(car.power({**MINE, "dc": 0}, 300, 20), 75, "by its battery")
        self.assertEqual([car.power({**MINE, "plug": "type2", "ac": ac}, 22, 90) for ac in (7.4, 0)], [7.4, 11])
        self.assertAlmostEqual(car.between(car.filling({**MINE, "usable": 96, "dc": 210}, 350), 10, 80) / 60, 23, delta=2)      # Kia EV9's own 24 min

    def test_the_least_charges(self):
        least = lambda **v: [car.read({"car": MINE, **v})[k] for k in ("least_stop", "least_end")]      # noqa: E731
        self.assertEqual([least(), least(carLeastStop=0, carLeastEnd=30), least(carLeastStop=51, carLeastEnd="x")], [[10, 10], [0, 30], [10, 10]])

    def test_the_chargers_it_can_use(self):
        fit = lambda plug, connector, power: car.fitting({"plug": plug}, connector, power, 50)      # noqa: E731
        self.assertEqual([fit("ccs", "", None), fit("ccs", "", 150), fit("ccs", "", 11), fit("ccs", "type2", 11), fit("type2", "", None)],
                         [("ccs", None), ("ccs", 150), ("ccs+type2", 11), ("type2", 11), ("type2", 11)])
        self.assertEqual(car.fitting(None, "", None, 50), ("", None))
        self.assertEqual([chargers.fits((p, 22), "ccs+type2", 11) for p in ("ccs", "type2", "chademo")], [True, True, False])
        self.assertEqual(chargers.words("ccs+type2"), "CCS or Type 2")

    @unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
    def test_the_windows_sum_is_the_same(self):
        asked = json.dumps([*CASES, *CHARGED])
        wants = {"least_stop": 10, "least_end": 20}
        shell = """
import QtQuick
import Quickshell
import "Charge.js" as C
ShellRoot { Timer { running: true; interval: 1; onTriggered: {
    const cars = JSON.parse(%s)
    console.warn("RESULT " + JSON.stringify({ left: JSON.parse(%s).map(c => C.arrive(c[0], %s, c[1], c[2], c[3])),
        lasts: JSON.parse(%s).map(c => C.lasts(C.arrive(c[0], %s, c[1], c[2], c[3]), 10, 20)),
        found: ["kia ev9", "EV9 gt", "skoda enyaq 85x", "zz", ""].map(t => C.find(cars, t).length),
        numbers: ["96", "18,8", "18.8 ", "", "x", "-1", "501"].map(t => C.number(t, 1, 500)).map(n => isNaN(n) ? null : n) }))
    Qt.quit()
} } }""" % (json.dumps(json.dumps(CARS)), json.dumps(asked), json.dumps(MINE), json.dumps(asked), json.dumps(MINE))
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(HERE.parent / "app/Charge.js", d)
            (Path(d) / "shell.qml").write_text(shell)
            env = {**os.environ, "HOME": d, "XDG_RUNTIME_DIR": d, "QT_QPA_PLATFORM": "offscreen", "NO_COLOR": "1"}
            r = subprocess.run(["qs", "-p", d], env=env, capture_output=True, text=True, timeout=60)
        told = re.search(r"RESULT (\{.*\})", r.stdout + r.stderr)
        self.assertTrue(told, r.stdout + r.stderr)
        told = json.loads(told[1])
        own = [car.arrive(r, {**MINE, "start": start, "winter": winter}, *charging) for r, start, winter, *charging in (*CASES, *CHARGED)]
        self.assertEqual(told["left"], own)
        self.assertEqual(told["lasts"], [car.lasts(c, wants) for c in own])
        ev9, gt, enyaq, none, every = told["found"]
        self.assertTrue(ev9 >= 4 and ev9 > gt >= 1 and enyaq and not none and every == len(CARS), told["found"])
        self.assertEqual(told["numbers"], [96, 18.8, 18.8, None, None, None, None])


class List(unittest.TestCase):
    def test_every_car_has_its_numbers_and_their_source(self):
        names = set()
        for c in CARS:
            who = " ".join((c["make"], c["model"], c["variant"], str(c["from"])))
            self.assertNotIn(who, names)
            names.add(who)
            self.assertTrue(c["source"].startswith("https://"), who)
            for site in ("ev-database", "evkx.net"):        # car databases whose licence doesn't let their rows be shipped
                self.assertNotIn(site, json.dumps(c), who)
            self.assertNotIn("goingelectric", c["source"], f"{who}: only a usable battery with its source, not its rows")
            self.assertIn(c["plug"], car.PLUGS, who)
            self.assertTrue(10 < c["usable"] <= (c.get("gross") or 999), who)
            use = c["usable"] / c["range"] * 100
            self.assertTrue(10 < use < 27, f"{who}: {use:.1f} kWh/100 km")
            if c.get("wltp"):           # at the wall: the same and the losses of charging
                self.assertTrue(1 <= c["wltp"] / use < 1.35, f"{who}: WLTP {c['wltp']}, from the battery {use:.1f}")


class Told(unittest.TestCase):
    def setUp(self):
        base, self.asked = route_service.start(self)
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.settings = Path(home.name) / ".config/nightdrive/settings/maps.json"
        self.settings.parent.mkdir(parents=True)
        none = "http://127.0.0.1:9"
        self.env = {**os.environ, "HOME": home.name, "XDG_CACHE_HOME": home.name + "/cache", "XDG_STATE_HOME": home.name + "/state",
                    "XDG_DATA_HOME": home.name + "/data", "XDG_CONFIG_HOME": home.name + "/config", "MAPS_VALHALLA": base,
                    "MAPS_PHOTON": none, "MAPS_AFIR": none, "MAPS_NOMINATIM": base, "LANG": "C.UTF-8", "LC_ALL": "", "no_proxy": "*"}

    def run_it(self, script, *args):
        return subprocess.run([sys.executable, HERE / script, "route", *args], env=self.env, capture_output=True, text=True, timeout=30)

    def give(self, **more):
        # 2.65 km takes some 26 % of it
        self.settings.write_text(json.dumps({"car": {**MINE, "usable": 2, "use": 20}, **more}))

    def test_in_the_terminal(self):
        self.give()
        d = json.loads(self.run_it("cli.py", "--json", FROM, TO).stdout)
        self.assertEqual((d["car"]["start"], d["car"]["winter"], d["routes"][0]["charge"]), (80, 0, {"at": [80, 53], "out": None}))
        self.assertIn("Test car, 80 % at the start: about 53 % on arrival", self.run_it("cli.py", FROM, TO).stdout)
        self.give(carStart=30, carWinterOn=True, carWinter=100)
        said = self.run_it("cli.py", FROM, TO, "--via", "60.18,24.93").stdout
        self.assertIn("winter +100 %: not enough charge: it runs out after 1.", said)
        self.assertIn("2.7 km, not enough charge", said)
        self.assertIn("100 % at the start", self.run_it("cli.py", FROM, TO, "--charge", "100").stdout)
        self.assertNotIn("charge", self.run_it("cli.py", FROM, TO, "--mode", "bike").stdout)

    def test_without_a_car(self):
        self.settings.write_text(json.dumps({"car": {"name": "Broken", "usable": "x"}}))
        d = json.loads(self.run_it("cli.py", "--json", FROM, TO).stdout)
        self.assertNotIn("car", d)
        r = self.run_it("cli.py", FROM, TO, "--charge", "50")
        self.assertEqual((r.returncode, r.stderr.strip()), (1, "Give your electric car in Maps' settings first (⌘, then y)."))

    def test_to_claude(self):
        self.give()
        d = json.loads(self.run_it("claude.py", "--charge", "90", "--", FROM, TO, "60.18,24.93").stdout)
        self.assertEqual((d["car"]["name"], d["car"]["charge_at_start"], [p["charge_at_end"] for p in d["parts"]], d["charge_at_end"], d["runs_out_after_km"]),
                         ("Test car", 90, [63, 37], 37, None))
        self.settings.write_text("{}")
        self.assertFalse({"car", "charge_at_end"} & set(json.loads(self.run_it("claude.py", "--", FROM, TO).stdout)))


if __name__ == "__main__":
    unittest.main()
