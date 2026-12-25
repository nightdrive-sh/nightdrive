#!/usr/bin/env python3
"""A task marked done takes its run off the bottom bar at once (#5871):
`.github/ci/check.py --test config/quickshell/sessions_hidden_test.py`.

The bar's own list of sessions (Claude.qml) runs offscreen, with the scan's answer written by the test, and is told as
Tasks' window tells it: tasksDone hides the run before any look, a look begun meanwhile doesn't bring it back, a failed
Done does (tasksSettled), and so does a task opened again. A run still at work stays."""

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

# What Claude.qml is made of; the whole folder has layers over the screen, which offscreen has none of
PARTS = ("Claude.qml", "Sh.qml", "SessionsSound.qml", "SessionsSignals.qml", "SessionsSignals.js", "SessionGroups.js",
         "SessionsTime.js", "SessionsHidden.js", "SessionsKept.js")
NOTIFS = "pragma Singleton\nimport QtQuick\nQtObject { property bool locked: false; property bool dnd: false }\n"

SHELL = """
import QtQuick
import Quickshell
import Quickshell.Io
import "."
ShellRoot {
    IpcHandler {
        target: "test"
        function seen(): string { return Claude.seen.map(s => s.task).sort().join(" ") }
    }
}
"""

# In topbar/scripts/cached's place: the rows as the test has them, and a line for each look
SCAN = """#!/bin/sh
[ "$1" = claude-sessions ] || exit 1
cat "$HOME/rows.json"
echo look >> "$HOME/looks"
"""


def row(n, status="idle"):
    return {"address": "", "id": f"sid-{n}", "task": n, "project": "", "dir": "/home/u/x", "name": f"#{n} Thing",
            "status": status, "started": 1_764_000_000 + n, "last": "✅ Valmis"}


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class SessionsHidden(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.app = self.home / "app"
        self.app.mkdir()
        for name in PARTS:
            (self.app / name).symlink_to(HERE / name)
        (self.app / "Notifs.qml").write_text(NOTIFS)
        (self.app / "qmldir").write_text("singleton Claude 1.0 Claude.qml\nsingleton Notifs 1.0 Notifs.qml\n"
                                         + "".join(f"{n[:-4]} 1.0 {n}\n" for n in PARTS[1:] if n.endswith(".qml")))
        (self.app / "shell.qml").write_text(SHELL)
        scripts = self.home / ".config/topbar/scripts"
        scripts.mkdir(parents=True)
        (scripts / "cached").write_text(SCAN)
        (scripts / "cached").chmod(0o755)
        run = self.home / "run"
        run.mkdir(mode=0o700)
        self.rows(row(1), row(2, "busy"), row(3))
        self.env = dict(os.environ, HOME=str(self.home), XDG_RUNTIME_DIR=str(run), QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
        self.env.pop("HYPRLAND_INSTANCE_SIGNATURE", None)
        self.log = open(self.home / "log", "w+")
        self.addCleanup(self.log.close)
        self.qs = subprocess.Popen(["qs", "-p", str(self.app)], env=self.env, stdout=self.log, stderr=self.log)
        self.addCleanup(self.stop)
        self.until("1 2 3", 30)

    def stop(self):
        self.qs.terminate()
        try:
            self.qs.wait(10)
        except subprocess.TimeoutExpired:
            self.qs.kill()
            self.qs.wait()

    def rows(self, *rows):
        new = self.home / "rows.new"
        new.write_text(json.dumps(rows))
        new.replace(self.home / "rows.json")     # whole, as a look may be reading it

    def call(self, *args):
        return subprocess.run(["qs", "ipc", "--pid", str(self.qs.pid), "call", *args], env=self.env,
                              capture_output=True, text=True, timeout=20).stdout.strip()

    def until(self, want, wait):
        end = time.monotonic() + wait
        while (got := self.call("test", "seen")) != want:
            if self.qs.poll() is not None or time.monotonic() > end:
                self.log.flush()
                self.fail(f"the bar has {got!r}, not {want!r}:\n" + (self.home / "log").read_text()[-3000:])
            time.sleep(0.05)

    def looks(self):
        return len((self.home / "looks").read_text().splitlines())

    def look(self):
        """Waits for a look of the bar's own, begun after now"""
        n, end = self.looks(), time.monotonic() + 20
        while self.looks() < n + 2:
            self.assertLess(time.monotonic(), end, "the bar no longer looks")
            time.sleep(0.05)
        time.sleep(0.3)      # its answer read

    def test_done_then_failed(self):
        self.call("claude", "tasksDone", "1,2")
        self.assertEqual(self.call("test", "seen"), "2 3", "off at once; the one at work stays")
        self.look()
        self.assertEqual(self.call("test", "seen"), "2 3", "a look while the command runs still has it")
        self.call("claude", "tasksSettled", "1,2")      # it failed: the rows are as they were
        self.until("1 2 3", 15)

    def test_done_then_opened_again(self):
        self.call("claude", "tasksDone", "1")
        self.rows(row(2, "busy"), row(3))
        self.call("claude", "tasksSettled", "1")
        self.look()
        self.assertEqual(self.call("test", "seen"), "2 3")
        self.rows(row(1), row(2, "busy"), row(3))
        self.until("1 2 3", 15)


if __name__ == "__main__":
    unittest.main()
