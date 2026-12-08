#!/usr/bin/env python3
"""The sorting rules (#3733): `python3 plugins/mail/lib/rules_test.py`. Which folder a sender's mail goes to, which
rule wins, what can't be a rule, and that a change can be taken back."""

import multiprocessing
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import rules  # noqa: E402


class Rules(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp(prefix="nightmail-rules-")
        self.addCleanup(shutil.rmtree, d)
        patch = mock.patch.object(rules, "PATH", os.path.join(d, "rules.json"))
        patch.start()
        self.addCleanup(patch.stop)

    def test_none_at_first(self):
        self.assertEqual(rules.load(), [])
        self.assertIsNone(rules.match([], "home", "news@shop.fi"))

    def test_sender_before_domain(self):
        rules.add("home", "Offers", "domain", "shop.fi")
        rules.add("home", "Receipts", "sender", "orders@shop.fi")
        now = rules.load()
        self.assertEqual(rules.match(now, "home", "Orders@Shop.fi"), "Receipts")
        self.assertEqual(rules.match(now, "home", "news@shop.fi"), "Offers")
        self.assertEqual(rules.match(now, "home", "news@mail.shop.fi"), "Offers")      # a subdomain
        self.assertIsNone(rules.match(now, "home", "news@notshop.fi"))                 # not a subdomain
        self.assertIsNone(rules.match(now, "work", "news@shop.fi"))                    # another account's

    def test_one_rule_per_sender(self):
        rules.add("home", "Offers", "sender", "news@shop.fi")
        change = rules.add("home", "Newsletters", "sender", "news@shop.fi")
        self.assertEqual([r["folder"] for r in change["removed"]], ["Offers"])
        self.assertEqual([r["folder"] for r in rules.load()], ["Newsletters"])
        self.assertEqual(rules.add("home", "Newsletters", "sender", "news@shop.fi"), {"added": [], "removed": []})

    def test_refused(self):
        for kind, value in [("sender", "shop.fi"), ("sender", "a@b@c"), ("domain", "gmail.com"), ("domain", "x@shop.fi"),
                            ("domain", "localhost")]:
            with self.assertRaises(ValueError, msg=value):
                rules.add("home", "Offers", kind, value)
        self.assertEqual(rules.load(), [])

    def test_undo(self):
        rules.add("home", "Offers", "sender", "news@shop.fi")
        change = rules.add("home", "Newsletters", "sender", "news@shop.fi")
        rules.restore(change["added"], change["removed"])
        self.assertEqual([r["folder"] for r in rules.load()], ["Offers"])
        gone = rules.remove("home", "sender", "news@shop.fi")
        self.assertEqual(rules.load(), [])
        rules.restore(gone["added"], gone["removed"])
        self.assertEqual(len(rules.load()), 1)

    def test_address(self):
        self.assertEqual(rules.address('"Shop, the" <News@Shop.fi>'), "news@shop.fi")
        self.assertEqual(rules.address("news@shop.fi"), "news@shop.fi")
        self.assertEqual(rules.address("undisclosed"), "")

    def test_rename_folder(self):
        rules.add("acc", "Offers", "sender", "a@b.c")
        rules.add("acc", "News", "sender", "d@e.f")
        rules.add("other", "Offers", "sender", "g@h.i")
        self.assertEqual(rules.rename_folder("acc", "Offers", "Deals"), 1)
        self.assertEqual([(r["account"], r["folder"]) for r in rules.load()],
                         [("acc", "Deals"), ("acc", "News"), ("other", "Offers")])
        self.assertEqual(rules.rename_folder("acc", "Nothing", "X"), 0)

    def test_broken_file(self):
        # Unreadable is an error, never no rules: the next add wrote over every rule in it (#4713)
        for broken in ("{not json", '{"rules": 5}', "[]"):
            Path(rules.PATH).write_text(broken)
            with self.assertRaises(ValueError):
                rules.load()
            with self.assertRaises(ValueError):
                rules.add("home", "Offers", "sender", "news@shop.fi")
            self.assertEqual(Path(rules.PATH).read_text(), broken)
        Path(rules.PATH).write_text("")
        self.assertEqual(rules.load(), [])

    def test_two_at_once(self):
        """The window's add and Claude's at the same moment both stay (#4713): the first is slow to write, and the
        second waits for it instead of reading the list before and writing over its rule."""
        ctx = multiprocessing.get_context("fork")
        loaded = ctx.Event()

        def slow():
            real_load, real_save = rules.load, rules.save

            def load():
                out = real_load()
                loaded.set()
                return out

            def save(r):
                time.sleep(0.5)
                real_save(r)
            rules.load, rules.save = load, save
            rules.add("home", "Offers", "sender", "a@shop.fi")

        first = ctx.Process(target=slow)
        first.start()
        self.assertTrue(loaded.wait(5))
        second = ctx.Process(target=rules.add, args=("home", "Receipts", "sender", "b@shop.fi"))
        second.start()
        first.join(10)
        second.join(10)
        self.assertEqual(sorted(r["sender"] for r in rules.load()), ["a@shop.fi", "b@shop.fi"])


if __name__ == "__main__":
    unittest.main()
