#!/usr/bin/env python3
"""The bus's wire format (#3751): `python3 config/signals/wire_test.py`. Topics and patterns, the * word (one word,
or one or more as the last), the emit path's hand-made JSON against json's own, and what normalise keeps and fills."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import wire  # noqa: E402


class WireTest(unittest.TestCase):
    def test_topics(self):
        for t in ("mail.new", "sleep.request", "user.backup-done", "dnd", "a_b.c9"):
            self.assertTrue(wire.valid_topic(t), t)
        for t in ("", "Mail.new", "mail..new", ".mail", "mail.", "mail.*", "mail new", "ä.b", "x" * 65, None):
            self.assertFalse(wire.valid_topic(t), t)

    def test_patterns(self):
        for p in ("*", "mail.*", "*.request", "mail.new", "a.*.c"):
            self.assertTrue(wire.valid_pattern(p), p)
        for p in ("", "mail*", "mail.**", "Mail.*", "mail..*"):
            self.assertFalse(wire.valid_pattern(p), p)

    def test_matcher(self):
        m = wire.matcher(["mail.*", "*.request", "dnd", "a.*.c"])
        for t in ("mail.new", "mail.sync.done", "sleep.request", "dnd", "a.b.c"):
            self.assertTrue(m(t), t)
        for t in ("mail", "mailx.new", "dnd.x", "x.request.y", "a.b.c.d", "a.c", "request"):
            self.assertFalse(m(t), t)
        self.assertTrue(wire.matcher(["*"])("anything.at.all"))
        self.assertTrue(wire.matcher([])("x"))

    def test_json_str_matches_json(self):
        for s in ('plain', 'quote " and \\ back', "tab\tnew\nline\x01", "ääkköset € 😀"):
            self.assertEqual(json.loads(wire.json_str(s)), s)

    def test_encode(self):
        msg = json.loads(wire.encode("user.x", "event", '{"a":1}', 'the "src"', 1764246662.123456, "ab12cd34"))
        self.assertEqual(msg, {"v": 1, "t": "user.x", "kind": "event", "id": "ab12cd34", "ts": 1764246662.123,
                               "src": 'the "src"', "data": {"a": 1}})

    def test_normalise(self):
        now = 1764246662.0
        msg, why = wire.normalise({"t": "user.x"}, now)
        self.assertIsNone(why)
        self.assertEqual((msg["kind"], msg["src"], msg["data"], msg["ts"]), ("event", "unknown", {}, now))
        msg, _ = wire.normalise({"t": "user.x", "ts": now - 5, "id": "keep", "src": "s" * 50}, now)
        self.assertEqual((msg["ts"], msg["id"], len(msg["src"])), (now - 5, "keep", wire.MAX_SRC))
        self.assertEqual(wire.normalise({"t": "user.x", "ts": 0}, now)[0]["ts"], now)       # far off: now
        self.assertEqual(wire.normalise({"t": "sleep.request"}, now)[0]["kind"], "request")
        for bad in ([], {"t": "X"}, {"t": "a", "kind": "nope"}, {"t": "a", "kind": "request"},
                    {"t": "a.request", "kind": "event"}, {"t": "a", "data": [1]}):
            self.assertIsNone(wire.normalise(bad, now)[0], bad)


    def test_key(self):
        now = 1764246662.0
        msg = json.loads(wire.encode("display.added", "event", '{}', "s", now, "ab12cd34", key="DP-1"))
        self.assertEqual(msg["key"], "DP-1")
        self.assertNotIn("key", json.loads(wire.encode("user.x", "event", '{}', "s", now, "ab12cd34")))
        self.assertEqual(wire.normalise({"t": "a", "key": "DP-1"}, now)[0]["key"], "DP-1")
        self.assertEqual(wire.normalise({"t": "a", "key": 3}, now)[0]["key"], "3")
        self.assertNotIn("key", wire.normalise({"t": "a", "key": ""}, now)[0])
        for bad in ([1], "k" * (wire.MAX_KEY + 1), True):
            self.assertIsNone(wire.normalise({"t": "a", "key": bad}, now)[0], bad)

if __name__ == "__main__":
    unittest.main()
