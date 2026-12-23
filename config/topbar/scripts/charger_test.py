#!/usr/bin/env python3
"""charger.py (#5854): a charger that is plugged in but too weak, from made-up /sys/class files of a MacBook on Asahi and
a PC, and what the top bar and `sysinfo battery` make of it. No real battery is read.
Run with `.github/ci/check.py --test config/topbar/scripts/charger_test.py`."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import charger as c  # noqa: E402


class Fake(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.sys, self.run = self.root / "class", self.root / "run"
        self.run.mkdir()
        self.clock = 1000.0
        for p in (mock.patch.object(c, "CLASS", str(self.sys)), mock.patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.run)),
                  mock.patch.object(c.time, "clock_gettime", lambda _: self.clock)):
            p.start()
            self.addCleanup(p.stop)

    def put(self, where, **files):
        d = self.sys / where
        d.mkdir(parents=True, exist_ok=True)
        for name, value in files.items():
            (d / name).write_text(f"{value}\n")

    def mac(self, power, status="Discharging", online=1, pct=60, end=100, start=100, ac_in=28e6):
        self.put("power_supply/macsmc-ac", type="Mains", online=online, input_power_limit=30000000)
        self.put("power_supply/macsmc-battery", type="Battery", scope="System", status=status, capacity=pct,
                 power_now=int(power * 1e6), charge_control_end_threshold=end, charge_control_start_threshold=start)
        self.put("hwmon/hwmon1", name="macsmc_hwmon", power1_label="Total System Power", power1_input=1,
                 power2_label="AC Input Power", power2_input=int(ac_in))

    def pc(self, power, status="Discharging", online=1, pct=60, **more):
        self.put("power_supply/AC", type="Mains", online=online)
        self.put("power_supply/BAT0", type="Battery", status=status, capacity=pct, power_now=int(power * 1e6), **more)

    def usb(self, volts, amps, online=1):
        self.put("power_supply/ucsi-source-psy-USBC000:001", type="USB", scope="System", online=online,
                 voltage_now=int(volts * 1e6), current_now=int(amps * 1e6), current_max=int(amps * 1e6))

    def draining(self):
        return c.reading()["draining"]


class Reading(Fake):
    def test_mac_goes_by_the_sign(self):
        for power, status, want in ((12, "Charging", False), (-17, "Discharging", True), (-17, "Charging", True),
                                    (-17, "Full", True), (-0.4, "Full", False), (0, "Not charging", False)):
            self.mac(power, status)
            self.assertEqual(self.draining(), want, (power, status))

    def test_pc_goes_by_the_status(self):
        for power, status, want in ((12, "Charging", False), (17, "Discharging", True), (0, "Discharging", False),
                                    (0, "Full", False), (17, "Not charging", True), (0, "Not charging", False)):
            self.pc(power, status)
            self.assertEqual(self.draining(), want, (power, status))

    def test_unplugged_is_no_charger(self):
        self.pc(17, online=0)
        self.assertEqual((c.reading()["online"], self.draining()), (False, False))

    def test_charge_limit(self):
        limit = {"charge_control_start_threshold": 75, "charge_control_end_threshold": 80}
        for pct, status, want in ((80, "Not charging", False), (77, "Not charging", False), (74, "Not charging", True),
                                  (90, "Discharging", False), (80, "Discharging", False), (78, "Discharging", True)):
            self.pc(5, status, pct=pct, **limit)
            self.assertEqual(self.draining(), want, (pct, status))
        shutil.rmtree(self.sys)
        self.mac(0, "Not charging", pct=80, end=80, start=75)
        self.assertFalse(self.draining())

    def test_near_full_without_a_limit(self):
        self.pc(5, "Not charging", pct=97)
        self.assertFalse(self.draining())

    def test_drained_on_purpose(self):
        self.pc(17, charge_behaviour="auto inhibit-charge [force-discharge]")
        self.assertFalse(self.draining())

    def test_current_and_voltage_for_power(self):
        self.pc(0)
        (self.sys / "power_supply/BAT0/power_now").unlink()
        self.put("power_supply/BAT0", current_now=1500000, voltage_now=12000000)
        self.assertEqual(c.reading()["drain_w"], 18)

    def test_a_battery_that_tells_no_power(self):
        self.pc(0)
        (self.sys / "power_supply/BAT0/power_now").unlink()
        r = c.reading()
        self.assertEqual((r["draining"], r["drain_w"]), (True, None))

    def test_two_batteries_count_together(self):
        self.pc(10)
        self.put("power_supply/BAT1", type="Battery", status="Charging", capacity=20, power_now=30000000)
        self.assertFalse(self.draining())

    def test_a_mouse_and_a_ups_are_neither(self):
        self.pc(17, online=0)
        self.put("power_supply/hidpp_battery_0", type="Battery", scope="Device", status="Discharging")
        self.put("power_supply/ups", type="UPS", online=1)
        self.assertFalse(c.reading()["online"])

    def test_usb_c_alone(self):
        self.pc(17, online=0)
        self.usb(5, 0.5)        # a phone: the mains supply says offline, and so it is
        self.assertFalse(c.reading()["online"])
        self.usb(5, 3)
        self.assertEqual((c.reading()["online"], c.reading()["offered_w"]), (True, 15))
        shutil.rmtree(self.sys / "power_supply/AC")
        self.usb(5, 0.1)        # the machine's only supply: plugged in, but UCSI doesn't know what it offers
        self.assertEqual((c.reading()["online"], c.reading()["offered_w"]), (True, None))

    def test_a_desktop(self):
        self.put("power_supply/AC", type="Mains", online=1)
        self.assertFalse(self.draining())
        shutil.rmtree(self.sys)
        self.assertFalse(c.reading()["online"])


class Held(Fake):
    def step(self, seconds):
        self.clock += seconds
        return c.read()["weak"]

    def test_only_once_it_has_held(self):
        self.mac(-17)
        self.assertEqual([self.step(10) for _ in range(5)], [False, False, False, True, True])

    def test_a_peak_shows_nothing(self):
        self.mac(-17)
        self.step(10), self.step(10)
        self.mac(5, "Charging")
        self.step(10)
        self.mac(-17)
        self.assertEqual([self.step(10) for _ in range(4)], [False, False, False, True])

    def test_goes_away_once_it_charges_for_a_while(self):
        self.mac(-17)
        for _ in range(4): self.step(10)
        self.mac(5, "Charging")
        self.assertEqual([self.step(10) for _ in range(4)], [True, True, True, False])

    def test_unplugging_clears_at_once(self):
        self.mac(-17)
        for _ in range(4): self.step(10)
        self.mac(-17, online=0)
        self.assertFalse(self.step(1))
        self.mac(-17)
        self.assertFalse(self.step(1))

    def test_sleep_is_no_hold(self):
        self.mac(-17)
        self.step(10), self.step(10)
        self.assertFalse(self.step(8 * 3600))

    def test_many_quick_readings_are_no_hold(self):
        self.mac(-17)
        self.assertFalse(any(self.step(1) for _ in range(20)))

    def test_a_broken_state_file(self):
        self.mac(-17)
        for text in ("", "[]", "{}", "null", "3"):
            (self.run / "nightdrive-charger.json").write_text(text)
            self.assertFalse(self.step(1))

    def words(self):
        for _ in range(4): self.step(10)
        return c.read()["text"]

    def test_words_measured(self):
        self.mac(-17)
        self.assertEqual(self.words(), "Charger too weak: 28 W in, 45 W used")

    def test_words_of_a_pc(self):
        self.pc(17)
        self.assertEqual(self.words(), "Charger too weak: 17 W from the battery")
        self.usb(20, 1.5)
        self.assertEqual(c.read()["text"], "Charger too weak: 30 W charger, 17 W from the battery")

    def test_no_words_while_it_is_enough(self):
        self.mac(12, "Charging")
        self.assertEqual(self.words(), "")


@unittest.skipUnless(shutil.which("jq"), "needs jq")
class Shown(Fake):
    """The scripts as the bar and the menu run them, with a state that has held already."""

    def out(self, script, *args, weak):
        now = float(Path("/proc/uptime").read_text().split()[0])
        (self.run / "nightdrive-charger.json").write_text(json.dumps({"weak": weak, "since": None, "reads": 0, "seen": now - 1}))
        stubs = self.root / "bin"
        stubs.mkdir(exist_ok=True)
        (stubs / "upower").write_text("#!/bin/sh\n")      # no answer: the made-up files' own figures
        (stubs / "upower").chmod(0o755)
        env = dict(os.environ, HOME=str(self.root), NIGHTDRIVE_SYS_CLASS=str(self.sys), PATH=f"{stubs}:{os.environ['PATH']}")
        return json.loads(subprocess.run([str(HERE / script), *args], env=env, capture_output=True, text=True, check=True).stdout)

    def test_the_bar(self):
        self.mac(-17)
        self.assertEqual(self.out("status", "battery", weak=True), {"icon": "battery-warning", "text": "60%", "class": "warning"})
        self.assertEqual(self.out("status", "battery", weak=False)["icon"], "battery-full")
        for status in ("Discharging", "Charging"):      # a Mac can say charging as it drains
            self.mac(-17, status, pct=8)
            self.assertEqual(self.out("status", "battery", weak=True)["class"], "critical", status)
        self.mac(12, "Charging")
        self.assertEqual(self.out("status", "battery", weak=False), {"icon": "battery-charging", "text": "60%", "class": ""})
        self.mac(-17, online=0)
        self.assertEqual(self.out("status", "battery", weak=True), {"icon": "battery-full", "text": "60%", "class": ""})

    def test_the_menus_details(self):
        self.mac(-17)
        self.assertEqual(self.out("sysinfo", "battery", weak=True)["charger"]["text"], "Charger too weak: 28 W in, 45 W used")


if __name__ == "__main__":
    unittest.main()
