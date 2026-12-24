#!/usr/bin/env python3
"""What the bar's menus and the launcher's pages both read from commands (#5780): Nmcli.js (nmcli's terse lines, the
networks, what a failure said), DisplayInfo.js (`display list` and `rates`, the change shown before Hyprland has
reloaded) and BatteryInfo.js (upower's words, the details' rows). QML's JavaScript with no QML in it, so node runs it.

    .github/ci/check.py --test config/quickshell/menuinfo_test.py
"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
NODE = shutil.which("node")
LOAD = """
const fs = require("fs")
const lib = (f, names) => new Function(fs.readFileSync(process.argv[1] + "/" + f, "utf8").replace(/^\\.pragma library$/m, "")
                                       + "; return { " + names + " }")()
const N = lib("Nmcli.js", "split, error, networks")
const D = lib("DisplayInfo.js", "list, rates, withScale, withRate, scaleArgs, rateArgs")
const B = lib("BatteryInfo.js", "parse, stateText, timeLeft, details, weakCharger, shownState")
const input = JSON.parse(fs.readFileSync(0, "utf8"))
console.log(JSON.stringify((() => { %s })()))
"""


def node(body, data=None):
    p = subprocess.run([NODE, "-e", LOAD % body, str(HERE)], input=json.dumps(data), capture_output=True, text=True, timeout=30)
    if p.returncode != 0:
        raise AssertionError(p.stderr)
    return json.loads(p.stdout)


@unittest.skipUnless(NODE, "needs node to run the libraries")
class MenuInfo(unittest.TestCase):
    def test_nmcli_split(self):
        self.assertEqual(node("return input.map(N.split)", [r"*:Cafe\: Guest:60:", r"a\\b:c", ""]),
                         [["*", "Cafe: Guest", "60", ""], ["a\\b", "c"], [""]])

    def test_nmcli_error(self):
        self.assertEqual(node("return input.map(N.error)", ["Working\nError: Secrets were required.\n", "", "plain"]),
                         ["Secrets were required.", "Failed", "plain"])

    def test_networks(self):
        text = "*:Home:40:WPA2\n:Home:90:WPA2\n:Far:20:\n:Near:30:WPA2\n:Near:70:WPA2\n::99:WPA2\n:Open:50:--\n"
        got = node("return N.networks(input, { Near: true })", text)
        self.assertEqual([(n["ssid"], n["signal"], n["secure"], n["active"], n["known"]) for n in got],
                         [("Home", 40, True, True, False),      # the access point in use, not the stronger one
                          ("Near", 70, True, False, True), ("Open", 50, False, False, False), ("Far", 20, False, False, False)])

    def test_displays(self):
        got = node("return D.list(input)", "eDP-1\tBuilt-in\t2\t1.6:1890×1181\t2:1512×945\nHEADLESS-2\tV\t1\t1:9×9\n\n")
        self.assertEqual(got, [{"name": "eDP-1", "desc": "Built-in", "scale": 2,
                                "opts": [{"value": 1.6, "size": "1890 × 1181"}, {"value": 2, "size": "1512 × 945"}]}])

    def test_rates_and_what_is_chosen(self):
        got = node("const r = D.rates(input); return [r, D.withRate(r, 'A', '60'), D.withRate(r, 'B', 'auto'), r,"
                   " D.rateArgs('A', '60'), D.rateArgs('A', 'auto'), D.scaleArgs('A', 1.5)]", "A\t120\tauto\t60\t120\nB\t60\t59.94\t59.94\n")
        first = {"A": {"chosen": "auto", "hz": [60, 120]}, "B": {"chosen": 59.94, "hz": [59.94]}}
        self.assertEqual(got[0], first)
        self.assertEqual(got[1]["A"], {"chosen": 60, "hz": [60, 120]})
        self.assertEqual(got[2]["B"]["chosen"], "auto")
        self.assertEqual(got[3], first, "the old list isn't changed in place")
        self.assertEqual(got[4:], [["rate", "A", "60", "--keep"], ["rate", "A", "auto"], ["scale", "A", "1.5"]])

    def test_battery(self):
        parse = "return input.map(t => { const b = B.parse(t); return [b.percent, B.stateText(b.state), B.timeLeft(b)] })"
        self.assertEqual(node(parse, ["state: discharging\n time to empty: 4,5 hours\n percentage: 64%",
                                      "state: charging\n time to full: 20.4 minutes\n percentage: 80%",
                                      "state: fully-charged\n percentage: 100%", ""]),
                         [[64, "Discharging", "4 h 30 min remaining"], [80, "Charging", "20 min until full"],
                          [100, "Fully charged", ""], [0, "", ""]])

    def test_battery_details_leave_out_what_isnt_known(self):
        b = {"watts": 0, "temp": 46, "health": None, "cycles": 0, "volts": None, "made": ""}
        self.assertEqual([(r["label"], r["detail"], r.get("danger", False)) for r in node("return B.details(input)", b)],
                         [("Temperature", "46 °C", True), ("Cycles", "0", False)])
        self.assertEqual(node("return B.details(null)"), [])

    def test_weak_charger(self):
        ask = "return input.map(b => [B.weakCharger(b), B.shownState({ percent: 60, state: 'charging', timeText: '5 min' }, b).state])"
        self.assertEqual(node(ask, [None, {}, {"charger": {"weak": False, "text": ""}}, {"charger": {"weak": True, "text": "Too weak"}}]),
                         [["", "charging"]] * 3 + [["Too weak", "discharging"]])


if __name__ == "__main__":
    unittest.main()
