#!/usr/bin/env python3
"""What the grid asks thumbs.py for (#5785): `.github/ci/check.py --test plugins/files/app/thumbs_asked_test.py`.
Files that can't be drawn were asked again at every change of the rows, and a picture changed while the window was
open never was. Thumbs.qml now asks for each file once as it is (path and modified time), the paths on stdin.

Thumbs.qml runs in Quickshell (offscreen) with a made-up thumbs.py, which writes down what each run was asked and
answers for the .png files, /b.png only in its first two runs."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

HELPER = '''
import json, os, sys, time
from urllib.parse import unquote_to_bytes
here = os.path.dirname(os.path.abspath(__file__))
paths = [os.fsdecode(unquote_to_bytes(p)) for p in sys.stdin.buffer.read().split(b"\\0")]
n = sum(1 for _ in open(here + "/log")) if os.path.exists(here + "/log") else 0
with open(here + "/log", "a") as f:
    f.write(json.dumps([sys.argv[1:], paths]) + "\\n")
if "/slow.png" in paths and n == 0:
    time.sleep(30)          # stopped by the next rows
for p in paths:
    if p.endswith(".png") and not (p == "/b.png" and n >= 2):
        print(json.dumps({"path": p, "thumb": "/t/" + str(len(p)) + ".png"}), flush=True)
'''

# Each step sets the rows; the next one comes 700 ms on (Thumbs waits 150 ms, then Python starts)
RUNNER = """
import QtQuick
import Quickshell
import "file:%(app)s" as A
ShellRoot {     // the result in ASCII: the log drops a lone surrogate
    property var steps: %(steps)s
    property int at: 0
    property var seen: []
    A.Thumbs { id: t; helperDir: "%(helper)s"; on: true }
    Timer {
        running: true; repeat: true; interval: 700; triggeredOnStart: true
        onTriggered: {
            if (at) seen.push(Object.assign({}, t.got))
            if (at === steps.length) { console.warn("RESULT " + JSON.stringify(seen).replace(/[^ -~]/g, c => "\\\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"))); Qt.quit(); return }
            const s = steps[at++]
            if (s.size) t.size = s.size
            t.rows = s.rows.map(r => ({ path: r[0], dir: r[0].endsWith("/"), modified: r[1] === null ? new Date(NaN) : new Date(r[1]) }))
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Asked(unittest.TestCase):
    def run_steps(self, steps):
        """(the paths of each run, its arguments, got after each step)"""
        with tempfile.TemporaryDirectory() as tmp:
            helper = Path(tmp) / "lib"
            helper.mkdir()
            (helper / "thumbs.py").write_text(HELPER)
            shell = Path(tmp) / "shell"
            shell.mkdir()
            (shell / "shell.qml").write_text(RUNNER % {"app": HERE, "helper": helper, "steps": json.dumps(steps)})
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", XDG_CACHE_HOME=tmp + "/cache")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=60)
            line = next((x for x in (run.stdout + run.stderr).splitlines() if "RESULT " in x), None)
            if line is None:
                raise AssertionError("no result from qs:\n" + run.stdout + run.stderr)
            log = [json.loads(x) for x in (helper / "log").read_text().splitlines()]
            return [p for _, p in log], [a for a, _ in log], json.loads(line.split("RESULT ", 1)[1])

    def test_each_file_once_as_it_is(self):
        a, b, txt, link = ["/a.png", 1000], ["/b.png", 1000], ["/n.txt", 1000], ["/link", None]
        odd = ["/k\udce4 100%.png", 1000]
        runs, args, got = self.run_steps([
            {"rows": [a, b, txt, link, odd, ["/dir/", 1]]},
            {"rows": [a, b, txt, link, odd]},                       # a change of rows with nothing new: no run
            {"rows": [["/a.png", 2000], b, txt, link, odd]},        # a picture changed: it alone
            {"rows": [["/a.png", 2000], ["/b.png", 2000], txt]},    # one that can't be drawn any more
            {"rows": [["/a.png", 2000], ["/b.png", 2000], txt]},
        ])
        self.assertEqual(runs, [["/a.png", "/b.png", "/n.txt", "/link", odd[0]], ["/a.png"], ["/b.png"]])
        self.assertEqual(args[0], ["large", "--paths-from", "-"])
        self.assertEqual(set(got[0]), {"/a.png", "/b.png", odd[0]})
        self.assertEqual(got[0]["/a.png"], "file:///t/6.png?1000")
        self.assertEqual(got[2]["/a.png"], "file:///t/6.png?2000")   # another URL, or Qt shows its cached old one
        self.assertNotIn("/b.png", got[3])

    def test_a_run_stopped_is_asked_again_and_a_new_size_asks_all(self):
        rows = [["/slow.png", 1000], ["/n.txt", 1000]]
        runs, args, got = self.run_steps([{"rows": rows}, {"rows": rows + [["/a.png", 1]]},
                                          {"rows": rows, "size": "x-large"}])
        self.assertEqual(runs, [["/slow.png", "/n.txt"], ["/slow.png", "/n.txt", "/a.png"], ["/slow.png", "/n.txt"]])
        self.assertEqual([a[0] for a in args], ["large", "large", "x-large"])
        self.assertEqual([set(g) for g in got], [set(), {"/slow.png", "/a.png"}, {"/slow.png"}])


if __name__ == "__main__":
    unittest.main()
