#!/usr/bin/env python3
"""Rules that time decides (#3752): `python3 config/signals/rules_time_test.py`. A clock rule's next time by day and
over midnight, firing at its time and again a week later, a time slept over firing late on waking only when under
LATE_MAX, a time zone change moving them; for: the count starts on a matching signal, stops when a state breaks it,
fires once per stretch, is each key's own, and goes on from the states a restarted bus kept (#4687)."""
import datetime
import os
import sys
import time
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

    def test_time_zone_change(self):
        """Helsinki → New York: after tzset and retime, 18:00 is New York's (#4687)."""
        old = os.environ.get("TZ")
        try:
            os.environ["TZ"] = "Europe/Helsinki"
            time.tzset()
            now = ts(2026, 11, 27, 15, 0)
            c = rt.Clock()
            c.load([SUNDAY], now)
            helsinki = c.due["sun"]
            os.environ["TZ"] = "America/New_York"
            time.tzset()
            c.retime(now)
            self.assertEqual(c.due["sun"] - helsinki, 7 * 3600)
            self.assertEqual(datetime.datetime.fromtimestamp(c.due["sun"]).hour, 18)
        finally:
            if old is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = old
            time.tzset()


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


class KeyedTest(unittest.TestCase):
    """A for count is the signal's key's own (#4687)."""

    def setUp(self):
        self.states = {}
        self.current = lambda t, k="": self.states.get((t, k))
        self.d = rt.Durations()

    def state(self, topic, key, data, now):
        msg = {"t": topic, "kind": "state", "key": key, "id": f"{key}{now}", "ts": now, "data": data}
        self.states[(topic, key)] = msg
        self.d.on_signal(msg, self.current, now)
        return msg

    def test_another_key_doesnt_reset(self):
        self.d.load([{"id": "mic", "on": "mic.in_use", "for": 10, "do": [],
                      "if": [{"field": "on", "op": "eq", "value": True}]}])
        self.state("mic.in_use", "zoom", {"on": True}, 0)
        self.state("mic.in_use", "firefox", {"on": False}, 5)
        (r, msg), = self.d.tick(10)
        self.assertEqual(msg["key"], "zoom")

    def test_while_on_its_own_topic_reads_its_key(self):
        """No key in the while: the session that changed, not a keyless state no one sends."""
        self.d.load([{"id": "w", "on": "session.status", "for": 600, "do": [],
                      "while": [{"topic": "session.status", "field": "status", "op": "eq", "value": "waiting"}]}])
        self.state("session.status", "A", {"status": "waiting"}, 0)
        self.state("session.status", "B", {"status": "waiting"}, 100)
        self.state("session.status", "B", {"status": "busy"}, 200)
        self.assertEqual([m["key"] for _, m in self.d.tick(600)], ["A"])
        self.assertEqual([m["key"] for _, m in self.d.tick(700)], [])

    def test_a_while_on_another_topic_stops_each_count(self):
        self.d.load([{"id": "w", "on": "session.status", "for": 600, "do": [],
                      "if": [{"field": "status", "op": "eq", "value": "waiting"}],
                      "while": [{"topic": "presence", "field": "state", "op": "eq", "value": "active"}]}])
        self.state("presence", "", {"state": "active"}, 0)
        self.state("session.status", "A", {"status": "waiting"}, 0)
        self.state("session.status", "B", {"status": "waiting"}, 0)
        self.state("presence", "", {"state": "idle"}, 100)
        self.assertEqual(self.d.tick(600), [])

    def test_a_key_of_its_own_topic_breaks_another_keys_count(self):
        """while names session X: X stopping breaks Y's count too, though the signal is X's (the review's #1)."""
        self.d.load([{"id": "w", "on": "session.status", "for": 600, "do": [],
                      "while": [{"topic": "session.status", "key": "X", "field": "status", "op": "eq",
                                 "value": "waiting"}]}])
        self.state("session.status", "X", {"status": "waiting"}, 0)
        self.state("session.status", "Y", {"status": "working"}, 10)
        self.state("session.status", "X", {"status": "working"}, 60)
        self.assertEqual(self.d.tick(700), [])

    def test_restored_from_a_later_while(self):
        """A while state that began after the on state's: the count runs from it, not marked fired (the review's #2)."""
        self.d.load([{"id": "w", "on": "session.status", "for": 600, "do": [],
                      "if": [{"field": "status", "op": "eq", "value": "waiting"}],
                      "while": [{"topic": "dnd", "field": "on", "op": "eq", "value": True}]}])
        kept = [{"t": "session.status", "kind": "state", "key": "A", "ts": 0, "data": {"status": "waiting"}},
                {"t": "dnd", "kind": "state", "key": "", "ts": 3300, "data": {"on": True}}]
        for m in kept:
            self.states[(m["t"], m["key"])] = m
        self.d.restored(kept, self.current, 3360)
        self.assertEqual(self.d.tick(3899), [])
        self.assertEqual([m["key"] for _, m in self.d.tick(3900)], ["A"])

    def test_restored(self):
        """After the bus's restart: from the kept state's own time; one past its for already counts as fired."""
        rule = {"id": "w", "on": "session.status", "for": 600, "do": [],
                "while": [{"topic": "session.status", "field": "status", "op": "eq", "value": "waiting"}]}
        self.d.load([rule])
        kept = [{"t": "session.status", "kind": "state", "key": k, "ts": t, "data": {"status": "waiting"}}
                for k, t in (("A", 1000), ("old", 0))]
        for m in kept:
            self.states[(m["t"], m["key"])] = m
        self.d.restored(kept, self.current, 1200)
        self.assertEqual(self.d.tick(1599), [])
        self.assertEqual([m["key"] for _, m in self.d.tick(1600)], ["A"])


if __name__ == "__main__":
    unittest.main()
