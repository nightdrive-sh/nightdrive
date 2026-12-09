#!/usr/bin/env python3
"""logind's changes as signals (sensors/logind.py, Dashboard #3753): what each one sends, without D-Bus. The first
look at a state sends no event, the day's first unlock comes once a day, and an inhibitor is wanted only while a
rule waits for sleep.before."""
import json, os, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.dont_write_bytecode = True
import logind  # noqa: E402


class LogicTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.sent, self.day, self.t = [], "2026-11-27", 1000.0
        self.logic = logind.Logic(lambda t, d, k="event": self.sent.append((t, d, k)), lambda: self.day,
                                  lambda: self.t, os.path.join(self.tmp, "first-unlock"))

    def topics(self):
        return [s[0] for s in self.sent]

    def test_sleep_and_wake(self):
        self.logic.lid_closed(True, first=True)
        self.logic.prepare_for_sleep(True)
        self.t += 3600
        self.logic.prepare_for_sleep(False)
        self.assertEqual(self.sent, [("sleep.before", {"why": "lid"}, "event"), ("wake", {"slept": 3600}, "event")])

    def test_why_idle_or_other(self):
        self.logic.lid_closed(False, first=True)
        self.logic.idle_hint(True, 0, first=True)
        self.logic.prepare_for_sleep(True)
        self.logic.idle_hint(False, 2_000_000_000)
        self.logic.prepare_for_sleep(True)
        self.assertEqual([d["why"] for t, d, _ in self.sent if t == "sleep.before"], ["idle", "other"])

    def test_lid(self):
        self.logic.lid_closed(False, first=True)
        self.logic.lid_closed(False)
        self.logic.lid_closed(True)
        self.logic.lid_closed(False)
        self.assertEqual(self.topics(), ["lid.closed", "lid.opened"])

    def test_presence_is_a_state(self):
        self.logic.idle_hint(False, 0, first=True)
        self.logic.idle_hint(False, 0)
        self.logic.idle_hint(True, 1_795_000_000_000_000)
        self.assertEqual(self.sent, [("presence", {"state": "active", "since": 1000}, "state"),
                                     ("presence", {"state": "idle", "since": 1_795_000_000}, "state")])

    def test_lock_unlock_and_the_days_first(self):
        self.logic.locked_hint(True, first=True)        # started under the lock: no event, no first unlock yet
        self.assertEqual(self.sent, [])
        self.logic.locked_hint(False)
        self.logic.locked_hint(True)
        self.logic.locked_hint(False)
        self.assertEqual(self.topics(), ["unlock", "day.first_unlock", "lock", "unlock"])
        self.day = "2026-11-28"
        self.logic.locked_hint(True)
        self.logic.locked_hint(False)
        self.assertEqual(self.sent[-1], ("day.first_unlock", {"date": "2026-11-28"}, "event"))

    def test_start_unlocked_counts_as_the_first(self):
        self.logic.locked_hint(False, first=True)
        self.assertEqual(self.topics(), ["day.first_unlock"])
        again = logind.Logic(lambda t, d, k="event": self.sent.append((t, d, k)), lambda: self.day, lambda: self.t,
                             os.path.join(self.tmp, "first-unlock"))
        again.locked_hint(False, first=True)              # a restart of the sensor the same day
        self.assertEqual(self.topics(), ["day.first_unlock"])

    def test_inhibitor_only_with_sleep_rules(self):
        path = os.path.join(self.tmp, "rules.json")
        self.assertFalse(logind.sleep_rules_wanted(path))
        note = {"type": "notify", "title": "x"}
        for on, wanted in (("wake", False), ("sleep.before", True), ("sleep.*", True), ("*", True)):
            with open(path, "w") as f:
                json.dump({"rules": [{"id": "r", "on": on, "do": [note]}]}, f)
            self.assertEqual(logind.sleep_rules_wanted(path), wanted, on)


class TodayTest(unittest.TestCase):
    def test_today_follows_a_zone_change(self):
        """The day's first unlock goes by the zone the computer is in now, not the one logind.py started in (#4687).
        TZ stands for /etc/localtime, which a running process reads only once without tzset."""
        old = os.environ.get("TZ")
        try:
            os.environ["TZ"] = "Pacific/Kiritimati"           # UTC+14
            time.tzset()
            here = logind.local_today()
            os.environ["TZ"] = "Pacific/Pago_Pago"            # UTC-11: always another day
            self.assertNotEqual(logind.local_today(), here)
        finally:
            if old is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = old
            time.tzset()


if __name__ == "__main__":
    unittest.main()
