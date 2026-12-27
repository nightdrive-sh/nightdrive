#!/usr/bin/env python3
"""The notifications asked for on the phone, from the bus's signal to the push (askedpush.py, #6165): sent with someone at
the computer, held by Do not disturb, a plain one with no reminder's id, and at most MOST in an hour from each rule.

    .github/ci/check.py --test config/companion/lib/askedpush_test.py
"""
import contextlib
import io
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import phones  # noqa: E402
import push  # noqa: E402
import pushwatch  # noqa: E402  it puts config/signals on the path, for askedpush
import askedpush  # noqa: E402


class Store:
    def read(self):
        return {"d1": {"endpoint": "e1"}}


class Asked(unittest.TestCase):
    def setUp(self):
        self.got, self.t = [], 0.0
        self.pusher = push.Pusher(Store(), away=lambda: False, key=lambda: "key",
                                  send=lambda s, data, key, ttl: self.got.append(json.loads(data)) or 201)
        self.watch = pushwatch.Watch(self.pusher, connect=lambda: None)
        self.watch.asked.now = lambda: self.t
        self.out = io.StringIO()

    def send(self, **data):
        with contextlib.redirect_stdout(self.out):
            return self.watch.handle({"t": "phone.notify", "data": {"title": "Matti replied", "body": "Lunch?", **data}})

    def test_goes_with_someone_at_the_computer(self):
        self.assertIn("phone.notify", pushwatch.TOPICS)
        self.assertEqual(self.send(by="rule", rule="r1"), 1)
        self.assertEqual(self.got, [{"title": "Matti replied", "body": "Lunch?", "app": "desktop"}])
        self.send(by="claude")
        self.assertEqual(self.got[1]["app"], "claude")
        # what wasn't asked for still waits for you to be away
        self.assertEqual(self.watch.handle({"t": "askclaude.answered", "data": {"status": "done", "id": "c"}}), 0)

    def test_do_not_disturb_and_no_title(self):
        self.watch.dnd = True
        self.assertEqual(self.send(by="rule", rule="r1"), 0)
        self.watch.dnd = False
        self.assertEqual(self.send(title=" ", by="rule"), 0)
        self.assertEqual(self.got, [])
        self.assertIn("do not disturb", self.out.getvalue())

    def test_a_flood_stays_on_the_computer(self):
        for _ in range(askedpush.MOST + 5):
            self.send(by="rule", rule="busy", body="x" * 1000)
        self.assertEqual(len(self.got), askedpush.MOST)
        self.assertNotIn(askedpush.LAST, self.got[-2]["body"])
        self.assertTrue(self.got[-1]["body"].startswith(askedpush.LAST))
        self.assertLessEqual(len(self.got[-1]["body"]), phones.BODY)
        self.assertEqual(self.send(by="rule", rule="other"), 1)      # each rule has its own
        for _ in range(askedpush.CLAUDES + 5):
            self.send(by="claude")
        self.assertEqual(sum(p["app"] == "claude" for p in self.got), askedpush.CLAUDES)
        self.assertEqual(self.send(by="claude", rule="followup-0a1b2c3d"), 1)
        self.t = askedpush.SPAN + 1
        self.assertEqual(self.send(by="rule", rule="busy"), 1)


if __name__ == "__main__":
    unittest.main()
