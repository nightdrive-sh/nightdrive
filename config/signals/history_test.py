#!/usr/bin/env python3
"""The bus's memory (#3751): `python3 config/signals/history_test.py`. The ring keeps the last ones in order, recent
filters and counts from the newest, and a state topic keeps only its latest value."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import wire  # noqa: E402
from history import History, RING  # noqa: E402


def sig(t, i, kind="event"):
    return {"t": t, "kind": kind, "data": {"i": i}}


class HistoryTest(unittest.TestCase):
    def test_ring_keeps_the_last(self):
        h = History()
        for i in range(RING + 10):
            h.add(sig("user.n", i))
        got = h.recent(RING * 2)
        self.assertEqual(len(got), RING)
        self.assertEqual((got[0]["data"]["i"], got[-1]["data"]["i"]), (10, RING + 9))

    def test_recent_filters_oldest_first(self):
        h = History(size=10)
        for i in range(6):
            h.add(sig("mail.new" if i % 2 else "user.n", i))
        self.assertEqual([m["data"]["i"] for m in h.recent(2, wire.matcher(["mail.*"]))], [3, 5])
        self.assertEqual(h.recent(0), [])

    def test_state_is_the_latest(self):
        h = History()
        h.add(sig("power.ac", 1, "state"))
        h.add(sig("dnd", 2, "state"))
        h.add(sig("power.ac", 3, "state"))
        h.add(sig("user.n", 4))
        self.assertEqual([(m["t"], m["data"]["i"]) for m in h.state()], [("dnd", 2), ("power.ac", 3)])
        self.assertEqual([m["t"] for m in h.state(wire.matcher(["power.*"]))], ["power.ac"])


    def test_state_is_kept_per_key(self):
        h = History()
        h.add({**sig("audio.output", 1, "state"), "key": "sink-a"})
        h.add({**sig("audio.output", 2, "state"), "key": "sink-b"})
        h.add({**sig("audio.output", 3, "state"), "key": "sink-a"})
        h.add(sig("audio.output", 4, "state"))
        self.assertEqual([(m.get("key"), m["data"]["i"]) for m in h.state()],
                         [(None, 4), ("sink-a", 3), ("sink-b", 2)])
        self.assertEqual(h.current("audio.output", "sink-b")["data"]["i"], 2)
        self.assertEqual(h.current("audio.output")["data"]["i"], 4)
        self.assertIsNone(h.current("nothing"))

if __name__ == "__main__":
    unittest.main()
