#!/usr/bin/env python3
"""The sidebar's feeds (FeedOrder.js, #5457): feeds with new stories first, the one whose newest story came last at the
top; at most eight, the rest behind More with their count; the picked feed stays in sight after the eight.

FeedOrder.js is QML's JavaScript, so it runs in Quickshell (offscreen) and its answers are read back here."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

RUNNER = """
import QtQuick
import Quickshell
import "%s" as Order
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const feeds = [
                { id: "old-read", unread: 0, newest: 100 },
                { id: "new-old", unread: 3, newest: 200 },
                { id: "empty", unread: 0, newest: 0 },
                { id: "read-late", unread: 0, newest: 900 },
                { id: "new-late", unread: 1, newest: 800 },
                { id: "tie-a", unread: 0, newest: 50 },
                { id: "tie-b", unread: 0, newest: 50 }]
            const many = []
            for (let i = 0; i < 60; i++) many.push("f" + i)
            console.warn("RESULT " + JSON.stringify({
                order: Order.order(feeds),
                few: Order.sidebar(["a", "b", "c"], ""),
                nine: Order.sidebar(many.slice(0, 9), ""),
                many: Order.sidebar(many, ""),
                pickedIn: Order.sidebar(many, "f3"),
                pickedOut: Order.sidebar(many, "f40"),
                max: Order.SIDEBAR_MAX }))
            Qt.quit()
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class FeedOrder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % (HERE / "FeedOrder.js").as_uri())
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("FeedOrder.js didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def test_new_first_then_latest(self):
        # New stories first, each part by its newest story; no stories last; a tie keeps the feeds' own order
        self.assertEqual(self.out["order"], ["new-late", "new-old", "read-late", "old-read", "tie-a", "tie-b", "empty"])

    def test_few_all_shown(self):
        self.assertEqual(self.out["few"], {"ids": ["a", "b", "c"], "left": 0})

    def test_nine_one_behind_more(self):
        self.assertEqual(self.out["max"], 8)
        self.assertEqual(self.out["nine"]["ids"], ["f%d" % i for i in range(8)])
        self.assertEqual(self.out["nine"]["left"], 1)

    def test_many(self):
        self.assertEqual(len(self.out["many"]["ids"]), 8)
        self.assertEqual(self.out["many"]["left"], 52)

    def test_picked_stays_in_sight(self):
        self.assertEqual(self.out["pickedIn"]["ids"], ["f%d" % i for i in range(8)])
        self.assertEqual(self.out["pickedOut"]["ids"], ["f%d" % i for i in range(8)] + ["f40"])
        self.assertEqual(self.out["pickedOut"]["left"], 51)


if __name__ == "__main__":
    unittest.main()
