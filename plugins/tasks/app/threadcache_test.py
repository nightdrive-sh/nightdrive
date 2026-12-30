#!/usr/bin/env python3
"""Needs you's conversations are read ahead (#5060): `.github/ci/check.py --test plugins/tasks/app/threadcache_test.py`.

A page opened from Needs you showed its conversation only once it was read, the pane empty meanwhile: ThreadCache read
ahead only the sessions bar's tasks. Now Needs you's first rows too, each once, no more of them than the cache keeps
(one more would put out another read ahead, read again, and so on), and only those with a session. ThreadCache runs in
Quickshell offscreen over a made-up window and a Cli that only notes what it is asked."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Answers at once with a thread of one line, and notes the task read
CLI = r'''
import QtQuick
QtObject {
    property var asked: []
    function run(args, then) { asked = asked.concat([args[2]]); then({ thread: [{ role: "assistant", kind: "text", text: args[2] }] }) }
}
'''

SHELL = r'''
import QtQuick
import Quickshell
ShellRoot {
    id: root
    // 20 tasks waiting for the user (Needs you), the even ones with a session; #3 in the sessions bar too, and #21
    // only there; #22 neither
    QtObject {
        id: win
        property var tasks: {
            const out = []
            for (let n = 1; n <= 22; n++)
                out.push({ id: "t" + n, number: n, title: "Task " + n, session: n % 2 && n !== 21 ? "" : "s" + n,
                           waiting: n <= 20 ? "Try it" : "", created: "2026-12-01T10:" + String(n).padStart(2, "0") })
            out[2].session = "s3"
            return out
        }
        property var states: ({})
        property var sessions: []
        property var runs: ({})
        property string today: "2026-12-13"
        property string now: "2026-12-13T20:00"
        property var lists: []
    }
    ThreadCache { id: cache; app: win }
    // The bar's sessions come after the tasks, as the window reads them
    Timer { running: true; interval: 30; onTriggered: win.sessions = [{ task: "3" }, { task: "21" }] }
    Timer {
        running: true; interval: 200
        onTriggered: {
            const reader = cache.children.find(k => k.asked !== undefined) || cache.data.find(k => k.asked !== undefined)
            console.warn("RESULT " + JSON.stringify({ asked: reader.asked, kept: Object.keys(cache.threads),
                                                     size: cache.kept, ahead: cache.needsAhead }))
            Qt.quit()
        }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class ThreadCacheAhead(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            for name in ("ThreadCache.qml", "Status.js", "Background.js", "Order.js", "Search.js", "Nest.js", "PlainLine.js"):
                (app / name).symlink_to(HERE / name)
            (app / "Cli.qml").write_text(CLI)
            (app / "shell.qml").write_text(SHELL)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("ThreadCache didn't run:\n" + log[-4000:])
        cls.r = json.loads(found.group(1))

    def test_the_bar_and_needs_you_are_read_ahead(self):
        asked = self.r["asked"]
        self.assertIn("t3", asked)
        self.assertIn("t21", asked, "the bar's task outside Needs you")
        self.assertIn("t2", asked, "Needs you's first row with a session")

    def test_each_once_and_only_with_a_session(self):
        asked = self.r["asked"]
        self.assertEqual(len(asked), len(set(asked)), asked)
        self.assertNotIn("t1", asked)
        self.assertNotIn("t22", asked)

    def test_fewer_than_are_kept(self):
        self.assertLess(len(self.r["asked"]), self.r["size"], "room for the pages opened")
        self.assertEqual(sorted(self.r["kept"]), sorted(self.r["asked"]))
        needs = [a for a in self.r["asked"] if a not in ("t3", "t21")]
        self.assertLessEqual(len(needs), self.r["ahead"])


if __name__ == "__main__":
    unittest.main()
