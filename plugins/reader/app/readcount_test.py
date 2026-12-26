#!/usr/bin/env python3
"""A story opened goes off the counts at once (#5439): New's count in the sidebar and its feed's go down by one, and
opening it again takes nothing more. ReadMarks.js does it for shell.qml's markRead; before it, the counts stayed until
the next fetch.

ReadMarks.js is QML's JavaScript, so it runs in Quickshell (offscreen) and its answers are read back here."""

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
import "%s" as ReadMarks
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            // As reader.py view gives them: a score only on the unread stories of New's window
            let items = [{ id: "a", feed: "f1", score: 3, read: false }, { id: "b", feed: "f1", score: 2, read: false },
                         { id: "c", feed: "f2", score: 1, read: false }, { id: "old", feed: "f2", score: 0, read: false },
                         { id: "done", feed: "f2", score: 0, read: true }]
            let feeds = [{ id: "f1", unread: 2 }, { id: "f2", unread: 2 }]
            const out = { start: { n: ReadMarks.newCount(items), feeds: feeds.map(f => f.unread) } }
            const step = id => {
                const next = ReadMarks.markRead(items, feeds, id)
                if (next) { items = next.items; feeds = next.feeds }
                return { changed: !!next, n: ReadMarks.newCount(items), feeds: feeds.map(f => f.unread),
                         read: items.filter(x => x.read).map(x => x.id), scored: items.filter(x => x.score > 0).map(x => x.id) }
            }
            out.openA = step("a")
            out.againA = step("a")
            out.openOld = step("old")       // a feed's old story: its feed's count, not New's
            out.openDone = step("done")
            out.unknown = step("nope")
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class ReadCount(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % (HERE / "ReadMarks.js").as_uri())
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("ReadMarks.js didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def test_start(self):
        self.assertEqual(self.out["start"], {"n": 3, "feeds": [2, 2]})

    def test_open_takes_one_off_new_and_its_feed(self):
        o = self.out["openA"]
        self.assertTrue(o["changed"])
        self.assertEqual(o["n"], 2)
        self.assertEqual(o["feeds"], [1, 2])
        self.assertIn("a", o["read"])
        self.assertEqual(o["scored"], ["b", "c"])       # as reader.py's view: New picked anew doesn't list it (#6068)

    def test_open_again_takes_nothing(self):
        o = self.out["againA"]
        self.assertFalse(o["changed"])
        self.assertEqual((o["n"], o["feeds"]), (2, [1, 2]))

    def test_old_story_only_its_feed(self):
        o = self.out["openOld"]
        self.assertEqual((o["n"], o["feeds"]), (2, [1, 1]))

    def test_read_already_and_unknown_change_nothing(self):
        for k in ("openDone", "unknown"):
            self.assertFalse(self.out[k]["changed"], k)
            self.assertEqual((self.out[k]["n"], self.out[k]["feeds"]), (2, [1, 1]), k)


if __name__ == "__main__":
    unittest.main()
