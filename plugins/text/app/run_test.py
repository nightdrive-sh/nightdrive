#!/usr/bin/env python3
"""Run.qml answers every command asked of it, in order, also one asked for while another runs (#4771): Quickshell
offscreen, no window. Before, the second was written over the first and neither's answer came."""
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
ShellRoot {
    id: root
    property var got: []
    function note(what) {
        got.push(what)
        if (got.length === 5) { console.warn("GOT " + JSON.stringify([got, run.busy])); Qt.quit() }
    }
    Run { id: run }
    Timer {
        running: true; interval: 1
        onTriggered: {
            run.run(["sh", "-c", "sleep 0.2; cat"], "first", (code, out) => {
                root.note([code, out])
                // Asked from an answer: after those waiting already
                run.run(["echo", "-n", "last"], null, (code, out) => root.note([code, out]))
            })
            run.run(["cat"], "second", (code, out) => root.note([code, out]))
            run.run(["no-such-command-4771"], null, (code, out) => root.note([code, out]))
            run.run(["sh", "-c", "echo why >&2; exit 3"], null, (code, out, err) => root.note([code, err]))
        }
    }
    Timer { running: true; interval: 8000; onTriggered: { console.warn("GOT " + JSON.stringify([root.got, run.busy])); Qt.quit() } }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs qs")
class RunTest(unittest.TestCase):
    def test_each_is_answered_in_turn(self):
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(HERE / "Run.qml", d)
            (Path(d) / "shell.qml").write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            r = subprocess.run(["qs", "-p", d], env=env, capture_output=True, text=True, timeout=30)
        m = re.search(r"GOT (\[.*\])", r.stdout + r.stderr)
        self.assertTrue(m, r.stdout + r.stderr)
        got, busy = json.loads(m.group(1))
        self.assertEqual(got, [[0, "first"], [0, "second"], [-1, ""], [3, "why"], [0, "last"]])
        self.assertFalse(busy)


if __name__ == "__main__":
    unittest.main()
