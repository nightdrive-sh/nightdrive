#!/usr/bin/env python3
"""The broker's limits (#3751, #3767): `python3 config/signals/limits_test.py`. An event topic's flood is cut and
refills; a state is never dropped but coalesced per (topic, key): its first value at once, then the latest once a
period, and a state that floods without coalesce_ms is coalesced at the flood rate. Each offer costs ≤ 1 ms."""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
from limits import Coalesce, Flood  # noqa: E402


def st(i, key=None, t="window.focused"):
    return {"t": t, "kind": "state", "data": {"i": i}, **({"key": key} if key else {})}


class FloodTest(unittest.TestCase):
    def test_refills_over_time(self):
        f = Flood(rate=2)
        self.assertEqual([f.allow("a", 0.0) for _ in range(3)], [True, True, False])
        self.assertTrue(f.allow("b", 0.0))
        self.assertTrue(f.allow("a", 0.6))


class CoalesceTest(unittest.TestCase):
    def test_first_at_once_then_the_latest_per_period(self):
        c = Coalesce(Flood())
        self.assertTrue(c.offer(st(0), 0.3, 10.0))
        self.assertEqual([c.offer(st(i), 0.3, 10.0 + i / 100) for i in range(1, 20)], [False] * 19)
        self.assertEqual(c.next(), 10.3)
        self.assertEqual(c.due(10.29), [])
        self.assertEqual([m["data"]["i"] for m in c.due(10.3)], [19])
        self.assertIsNone(c.next())
        self.assertFalse(c.offer(st(20), 0.3, 10.4))      # within the period after the one that just passed
        self.assertTrue(c.offer(st(21), 0.3, 10.7) is False and c.due(10.6) == [])
        self.assertEqual([m["data"]["i"] for m in c.due(10.6)] + [m["data"]["i"] for m in c.due(10.61)], [21])

    def test_keys_apart(self):
        c = Coalesce(Flood())
        self.assertTrue(c.offer(st(0, "DP-1"), 1, 0.0))
        self.assertTrue(c.offer(st(0, "DP-2"), 1, 0.0))
        self.assertFalse(c.offer(st(1, "DP-1"), 1, 0.1))
        self.assertEqual([(m["key"], m["data"]["i"]) for m in c.due(1.0)], [("DP-1", 1)])

    def test_a_state_flood_is_coalesced_not_dropped(self):
        c = Coalesce(Flood(rate=20))
        passed = [c.offer(st(i, t="user.level"), 0, 0.0) for i in range(100)]
        self.assertEqual(sum(passed), 20)
        self.assertEqual([m["data"]["i"] for m in c.due(1.0)], [99])

    def test_cost(self):
        c = Coalesce(Flood())
        msgs = [st(i, key=f"k{i % 50}") for i in range(20000)]
        t = time.perf_counter()
        for i, m in enumerate(msgs):
            c.offer(m, 0.3, i / 1000)
            if i % 100 == 0:
                c.due(i / 1000)
        per = (time.perf_counter() - t) * 1000 / len(msgs)
        print(f"\ncoalesce: {per * 1000:.1f} µs a signal", file=sys.stderr)
        self.assertLessEqual(per, 1)


if __name__ == "__main__":
    unittest.main()
