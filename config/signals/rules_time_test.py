#!/usr/bin/env python3
"""Rules that time decides (#3752): `python3 config/signals/rules_time_test.py`. A clock rule's next time by day and
over midnight, firing at its time and again a week later, a time slept over firing late on waking only when under
LATE_MAX; for: the count starts on a matching signal, stops when a state breaks it, fires once per stretch."""
import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import rules_time as rt  # noqa: E402


def ts(*a):
    return datetime.datetime(*a).timestamp()


SUNDAY = {"id": "sun", "on": "clock", "at": "18:00", "days": ["sun"], "do": []}


class ClockTest(unittest.TestCase):
    def test_next_time(self):
        friday = ts(2026, 11, 27, 15, 0)
        self.assertEqual(rt.next_time(SUNDAY, friday), ts(2026, 11, 29, 18, 0))
        daily = {**SUNDAY, "days": list(rt.DAYS), "at": "09:05"}
        self.assertEqual(rt.next_time(daily, friday), ts(2026, 11, 28, 9, 5))
        self.assertEqual(rt.next_time(SUNDAY, ts(2026, 11, 29, 18, 0)), ts(2026, 12, 6, 18, 0))

    def test_fires_and_comes_again(self):
        c = rt.Clock()
        c.load([SUNDAY, {"id": "x", "on": "mail.new"}], ts(2026, 11, 27, 15, 0))
        self.assertEqual(list(c.due), ["sun"])
        self.assertEqual(c.tick(ts(2026, 11, 29, 17, 59, 59)), [])
        (r, msg), = c.tick(ts(2026, 11, 29, 18, 0, 1))
        self.assertEqual((r["id"], msg["t"], msg["data"]), ("sun", "clock", {"at": "18:00", "day": "sun", "late": 1}))
        self.assertEqual(c.due["sun"], ts(2026, 12, 6, 18, 0))
        c.load([SUNDAY], ts(2026, 12, 1))          # a reload keeps a kept rule's time
        self.assertEqual(c.due["sun"], ts(2026, 12, 6, 18, 0))

    def test_slept_over(self):
        c = rt.Clock()
        c.load([SUNDAY], ts(2026, 11, 27, 15, 0))
        self.assertEqual(len(c.tick(ts(2026, 11, 29, 18, 50))), 1)      # woke 50 min late: still
        c.load([SUNDAY], ts(2026, 12, 1))
        self.assertEqual(c.tick(ts(2026, 12, 6, 21, 0)), [])             # three hours late: let go
        self.assertEqual(c.due["sun"], ts(2026, 12, 13, 18, 0))

    def test_problems(self):
        self.assertEqual(rt.problems(SUNDAY), [])
        for change, text in (({"at": "25:00"}, "at"), ({"at": "9:5"}, "at"), ({"days": ["sunday"]}, "days"),
                             ({"on": "unlock"}, "go with"), ({"for": 0}, "for:"),
                             ({"if": [{"field": "a", "op": "eq", "value": 1}]}, "no if")):
            self.assertTrue(any(text in p for p in rt.problems({**SUNDAY, **change})), change)
        self.assertTrue(rt.problems({"on": "mail.*", "for": 60}))


class DurationsTest(unittest.TestCase):
    def setUp(self):
        self.states = {}
        self.current = lambda t, k="": self.states.get((t, k))
        self.rule = {"id": "w", "on": "session.status", "for": 600, "do": [],
                     "while": [{"topic": "session.status", "key": "s1", "field": "status", "op": "eq",
                                "value": "waiting"}]}
        self.d = rt.Durations()
        self.d.load([self.rule, {"id": "plain", "on": "x"}])

    def status(self, value, now):
        msg = {"t": "session.status", "key": "s1", "id": f"m{now}", "data": {"status": value}}
        self.states[("session.status", "s1")] = msg
        self.d.on_signal(msg, self.current, now)

    def test_held_long_enough_fires_once(self):
        self.status("waiting", 0)
        self.status("waiting", 300)            # the same again doesn't restart the count
        self.assertEqual(self.d.tick(599), [])
        (r, msg), = self.d.tick(600)
        self.assertEqual((r["id"], msg["id"]), ("w", "m0"))
        self.assertEqual(self.d.tick(5000), [])
        self.status("busy", 6000)
        self.status("waiting", 7000)
        self.assertEqual(len(self.d.tick(7600)), 1)

    def test_broken_before_it_holds(self):
        self.status("waiting", 0)
        self.status("busy", 100)
        self.assertEqual(self.d.tick(700), [])


if __name__ == "__main__":
    unittest.main()
