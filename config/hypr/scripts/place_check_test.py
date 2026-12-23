#!/usr/bin/env python3
"""`places check` (#3277): `python3 config/hypr/scripts/place_check_test.py`. The state kept over checks, the one leave
timer, and the events sent to the bus. A throwaway HOME (the real places.json is never touched), the Wi-Fi from
NIGHTDRIVE_PLACES_WIFI, and no systemd: the timer and the bus are replaced."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = tempfile.mkdtemp(prefix="place-check-test-")
os.environ["HOME"] = HOME
os.environ["XDG_RUNTIME_DIR"] = HOME   # no signal reaches the real bus
sys.path.insert(0, HERE)
import place_check  # noqa: E402
from place_rules import LEAVE_HOLD  # noqa: E402

PLACES = os.path.join(HOME, ".config/nightdrive/places.json")


class Fake:
    def __init__(self):
        self.armed, self.disarmed, self.signals = [], [], []

    def arm(self, at):
        self.armed.append(at)
        return f"{place_check.UNIT}-{int(at)}"

    def disarm(self, unit):
        self.disarmed.append(unit)

    def check(self, wifi, now, event=None):
        return place_check.check(event, now=now, wifi=wifi, arm=self.arm, disarm=self.disarm,
                                 bus=lambda *a: place_check.tell_bus(*a, send=self.send, started=self.started))

    started = 0

    def send(self, topic, data, kind="event"):
        self.signals.append((topic, data))


def write_places(rows):
    os.makedirs(os.path.dirname(PLACES), exist_ok=True)
    with open(PLACES, "w") as f:
        json.dump({"places": rows}, f)


class Bus(unittest.TestCase):
    """The signals: arrive and leave as they happen, place.current when it changes or the bus is newer (#3758)."""

    def setUp(self):
        for p in (PLACES, place_check.state_path()):
            if os.path.exists(p):
                os.remove(p)
        write_places([{"name": "work", "wifi": ["OfficeWiFi"]}])
        self.f = Fake()

    def test_arrive_current_once_and_after_a_bus_restart(self):
        self.f.check([], 900)                       # the first check: nowhere, told as the state
        self.assertEqual(self.f.signals, [("place.current", {"place": "", "was": ""})])
        self.f.signals.clear()
        self.f.check(["OfficeWiFi"], 1000)
        self.f.check(["OfficeWiFi"], 1100)
        self.assertEqual(self.f.signals, [("place.arrive", {"place": "work", "by": "wifi"}), ("place.current", {"place": "work", "was": ""})])
        self.f.started = 1150
        self.f.check(["OfficeWiFi"], 1200)
        self.assertEqual(self.f.signals[-1], ("place.current", {"place": "work", "was": "work"}))
        self.assertEqual(len(self.f.signals), 3)
        self.f.check([], 1300)
        self.f.check([], 1300 + LEAVE_HOLD)
        self.assertEqual(self.f.signals[3:], [("place.leave", {"place": "work", "by": "wifi"}), ("place.current", {"place": "", "was": "work"})])


class Check(unittest.TestCase):
    def setUp(self):
        for p in (PLACES, place_check.state_path()):
            if os.path.exists(p):
                os.remove(p)
        write_places([{"name": "work", "wifi": ["OfficeWiFi"]}, {"name": "home", "wifi": ["Koti"]}])
        self.f = Fake()

    def test_state_kept_between_checks(self):
        r = self.f.check(["Koti"], 1000)
        self.assertEqual((r["here"], r["events"]), (["home"], []))
        with open(place_check.state_path()) as fh:
            self.assertTrue(json.load(fh)["places"]["home"]["here"])
        self.f.check([], 2000)
        r = self.f.check(["OfficeWiFi"], 9000)
        self.assertEqual(r["events"], [{"event": "arrive", "place": "work"}, {"event": "leave", "place": "home"}])
        self.assertEqual([t for t, _ in self.f.signals if t != "place.current"], ["place.arrive", "place.leave"])

    def test_one_leave_timer_rearmed_only_on_change(self):
        self.f.check(["OfficeWiFi"], 1000)
        r = self.f.check([], 2000)
        self.assertEqual((r["next_check"], self.f.armed), (2000 + LEAVE_HOLD, [2000 + LEAVE_HOLD]))
        self.f.check([], 2050)                       # another check meanwhile: the same timer stays
        self.assertEqual((self.f.armed, self.f.disarmed), ([2000 + LEAVE_HOLD], []))
        r = self.f.check([], 2000 + LEAVE_HOLD)      # the timer's own check: left, nothing more to wait for
        self.assertEqual(r["events"], [{"event": "leave", "place": "work"}])
        self.assertEqual(self.f.disarmed, [f"{place_check.UNIT}-{2000 + LEAVE_HOLD}"])
        self.assertEqual(r["next_check"], None)

    def test_back_in_time_disarms(self):
        self.f.check(["OfficeWiFi"], 1000)
        self.f.check([], 2000)
        r = self.f.check(["OfficeWiFi"], 2060)
        self.assertEqual((r["events"], r["next_check"]), ([], None))
        self.assertEqual(self.f.disarmed, [f"{place_check.UNIT}-{2000 + LEAVE_HOLD}"])

    def test_sleep_and_wake(self):
        self.f.check(["OfficeWiFi"], 1000)
        self.assertEqual(self.f.check(["OfficeWiFi"], 2000, "sleep")["events"], [])
        r = self.f.check(["OfficeWiFi"], 2000 + 3 * 86400, "wake")
        self.assertEqual(r["events"], [{"event": "arrive", "place": "work"}])

    def test_no_places_no_state_trouble(self):
        os.remove(PLACES)
        r = self.f.check(["OfficeWiFi"], 1000)
        self.assertEqual((r["here"], r["events"], r["next_check"]), ([], [], None))

    def test_text(self):
        self.f.check(["OfficeWiFi"], 1000)
        r = self.f.check([], 2000)
        self.assertIn("Here: work", place_check.text(r))
        self.assertIn("Checks again at", place_check.text(r))


class Command(unittest.TestCase):
    def test_places_check_json(self):
        write_places([{"name": "work", "wifi": ["OfficeWiFi"]}])
        if os.path.exists(place_check.state_path()):
            os.remove(place_check.state_path())
        env = dict(os.environ, HOME=HOME, NIGHTDRIVE_PLACES_WIFI="OfficeWiFi\n")
        p = subprocess.run([os.path.join(HERE, "places"), "check", "--wake", "--json"],
                           capture_output=True, text=True, env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        r = json.loads(p.stdout)
        self.assertEqual((r["event"], r["wifi"], r["here"], r["events"], r["next_check"]),
                         ("wake", ["OfficeWiFi"], ["work"], [], None))


if __name__ == "__main__":
    unittest.main()
