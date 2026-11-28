#!/usr/bin/env python3
"""Which rules a signal fires (#3752): `python3 config/signals/rules_match_test.py`. Each op, text without case and
numbers in text; the signal's own fields (@key); while against the bus's states, a state not seen yet failing; the
index by topic and pattern leaving out the rules time decides; and a bad condition told before it is kept."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import rules_match as m  # noqa: E402

MSG = {"t": "mail.new", "key": "work", "src": "mail",
       "data": {"from": "Matti <matti@example.com>", "subject": "Tarjous", "n": 5, "s": "15", "on": True,
                "tags": ["inbox", "urgent"], "device": {"name": "Pixel"}}}


def rule(on="mail.new", cond=(), during=(), **kw):
    return {"id": kw.pop("id", "r1"), "on": on, "if": list(cond), "while": list(during), "do": [], **kw}


class Ops(unittest.TestCase):
    def test_each_op(self):
        cases = [("from", "contains", "MATTI", True), ("from", "contains", "pekka", False),
                 ("subject", "eq", "tarjous", True), ("subject", "ne", "tarjous", False),
                 ("from", "glob", "*@example.com>", True), ("subject", "in", ["Lasku", "TARJOUS"], True),
                 ("n", "lt", 10, True), ("n", "ge", 6, False), ("s", "gt", 9, True), ("s", "eq", 15, True),
                 ("on", "eq", True, True), ("on", "eq", 1, False), ("n", "eq", True, False),
                 ("tags", "contains", "urgent", True), ("device.name", "eq", "pixel", True),
                 ("missing", "exists", False, True), ("from", "exists", True, True), ("missing", "eq", "", False),
                 ("@key", "eq", "work", True), ("@src", "eq", "mail", True), ("@topic", "glob", "mail.*", True),
                 ("subject", "lt", 3, False)]
        for field, op, value, want in cases:
            self.assertEqual(m.holds(op, m.field_of(MSG, field), value), want, (field, op, value))

    def test_problems(self):
        self.assertEqual(m.problems(rule(cond=[{"field": "from", "op": "contains", "value": "x"}])), [])
        bad = m.problems(rule(on="Mail", cond=[{"field": "@nope", "op": "like", "value": 1},
                                               {"field": "n", "op": "lt", "value": "many"},
                                               {"field": "x", "op": "in", "value": "a"}, {"field": "x", "op": "eq"}],
                              during=[{"field": "place", "op": "eq", "value": "home"}]))
        for text in ("on 'Mail'", "field is", "op 'like'", "lt takes a number", "in takes a list", "eq needs",
                     "while: topic"):
            self.assertTrue(any(text in p for p in bad), (text, bad))


class Matching(unittest.TestCase):
    def test_while_reads_the_states(self):
        states = {("place.current", ""): {"t": "place.current", "data": {"place": "Home"}}}
        current = lambda t, k="": states.get((t, k))  # noqa: E731
        home = rule(on="unlock", during=[{"topic": "place.current", "field": "place", "op": "eq", "value": "home"}])
        self.assertTrue(m.matches(home, {"t": "unlock", "data": {}}, current))
        states[("place.current", "")]["data"]["place"] = "work"
        self.assertFalse(m.matches(home, {"t": "unlock", "data": {}}, current))
        keyed = rule(on="unlock", during=[{"topic": "audio.output", "key": "sink-a", "field": "kind", "op": "eq",
                                           "value": "headphones"}])
        self.assertFalse(m.matches(keyed, {"t": "unlock", "data": {}}, current))       # not seen yet
        states[("audio.output", "sink-a")] = {"t": "audio.output", "data": {"kind": "headphones"}}
        self.assertTrue(m.matches(keyed, {"t": "unlock", "data": {}}, current))

    def test_index(self):
        rules = [rule(id="a", created=2), rule(id="b", on="mail.*", created=1), rule(id="c", on="unlock"),
                 rule(id="d", on="clock", at="18:00"), rule(id="e", **{"for": 60}),
                 rule(id="f", cond=[{"field": "from", "op": "contains", "value": "pekka"}])]
        idx = m.Index(rules)
        self.assertEqual([r["id"] for r in idx.fired(MSG, lambda *a: None)], ["b", "a"])
        self.assertEqual([r["id"] for r in idx.fired({"t": "mail.sync.done", "data": {}}, lambda *a: None)], ["b"])
        self.assertEqual(idx.fired({"t": "clock", "data": {}}, lambda *a: None), [])


if __name__ == "__main__":
    unittest.main()
