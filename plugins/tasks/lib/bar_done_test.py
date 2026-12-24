#!/usr/bin/env python3
"""Done in the window tells the bottom bar at the press, and again once the command has answered (#5871):
`.github/ci/check.py --test plugins/tasks/lib/bar_done_test.py`. One task done, one whose Done fails, one opened again,
and two marked ones. What the bar does with it: config/quickshell/sessions_hidden_test.py."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from window_run import window  # noqa: E402

# In cli.py's place: the real one, its changes written down as they begin and end, and #2's done fails
CLI = r'''
import json, os, subprocess, sys
args = sys.argv[1:]
def note(word):
    with open(os.environ["CALLS"], "a") as f:
        f.write(word + "\n")
change = args[0] in ("done", "undone", "batch")
if args[0] == "done" and args[-1] == os.environ["FAILS"]:
    note("cli ends")
    print("No.", file=sys.stderr)
    sys.exit(1)
code = subprocess.run([sys.executable, os.environ["REAL_CLI"]] + args).returncode
if change:
    note("cli ends")
sys.exit(code)
'''

# In qs's place on the window's PATH: what the bar would be told
QS = '#!/bin/sh\n[ "$4" = tasksPage ] || echo "$4 $5" >> "$CALLS"\n'

DRIVER = r'''
    Timer {
        property int at: -1
        property real began: 0
        running: true; repeat: true; interval: 50
        function task(n) { return win.tasks.find(t => t.number === n) }
        readonly property var steps: [
            () => taskEdits.toggleDone(task(1)),
            () => taskEdits.toggleDone(task(2)),
            () => taskEdits.toggleDone(task(1)),
            () => taskEdits.toggleDoneAll([task(3), task(4)])
        ]
        onTriggered: {
            if (at < 0 ? !task(4) : Date.now() - began < 2500) return
            if (++at < steps.length) { began = Date.now(); steps[at](); return }
            running = false
            console.warn("RESULT")
            Qt.quit()
        }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class BarDone(unittest.TestCase):
    def test_the_bar_is_told(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            app = window(tmp, DRIVER, CLI)
            (tmp / "bin").mkdir()
            (tmp / "bin/qs").write_text(QS)
            (tmp / "bin/qs").chmod(0o755)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_TASKS_DIR=str(tmp / "tasks"),
                       XDG_STATE_HOME=str(tmp / "state"), REAL_CLI=str(HERE / "cli.py"), CALLS=str(tmp / "calls"))
            ids = [json.loads(subprocess.run([sys.executable, str(HERE / "cli.py"), "add", "--json", "--list", "Test", t],
                                             env=env, capture_output=True, text=True, check=True).stdout)["id"]
                   for t in ("One", "Two", "Three", "Four")]
            env.update(FAILS=ids[1], PATH=f"{tmp / 'bin'}:{env['PATH']}")
            run = subprocess.run([shutil.which("qs"), "-p", str(app)], env=env, capture_output=True, text=True, timeout=90)
            log = run.stdout + run.stderr
            self.assertTrue(re.search("RESULT", log), "The window didn't run:\n" + log[-4000:])
            calls = (tmp / "calls").read_text().splitlines()
        self.assertEqual(calls, ["tasksDone 1", "cli ends", "tasksSettled 1",
                                 "tasksDone 2", "cli ends", "tasksSettled 2",
                                 "cli ends", "tasksSettled 1",
                                 "tasksDone 3,4", "cli ends", "tasksSettled 3,4"], log[-3000:])


if __name__ == "__main__":
    unittest.main()
