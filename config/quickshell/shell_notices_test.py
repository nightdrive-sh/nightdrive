#!/usr/bin/env python3
"""Quickshell's notices about itself (#5062): a start (`nightdrive restart`, the session's first) and a reload on save
say nothing; a start after a crash (NIGHTDRIVE_QS_CRASHED, from desktop-shell) says so once, not again on a reload.

ShellNotices.qml runs in Quickshell (offscreen) beside a shell.qml that reloads it once, with a notify-send in PATH that
only writes down what it was given."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Reloads once, then quits after the notice's 1 s sleep has passed in both generations.
RUNNER = """
import QtQuick
import Quickshell
ShellRoot {
    ShellNotices {}
    PersistentProperties {
        id: gen
        reloadableId: "testGen"
        property int n: 0
        onLoaded: { n = n + 1; console.warn("GEN " + n) }
    }
    Timer {
        running: true; interval: 300
        onTriggered: gen.n < 2 ? Quickshell.reload(false) : quit.start()
    }
    Timer { id: quit; interval: 2000; onTriggered: Qt.quit() }
}
"""

NOTIFY = """#!/bin/sh
printf '%s\\n' "$*" >> "$NOTIFY_LOG"
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Notices(unittest.TestCase):
    def run_shell(self, crashed):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            shutil.copy(HERE / "ShellNotices.qml", tmp / "ShellNotices.qml")
            (tmp / "shell.qml").write_text(RUNNER)
            bindir = tmp / "bin"
            bindir.mkdir()
            (bindir / "notify-send").write_text(NOTIFY)
            (bindir / "notify-send").chmod(0o755)
            log = tmp / "notify.log"
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NOTIFY_LOG=str(log),
                       PATH=f"{bindir}:{os.environ.get('PATH', '/usr/bin:/bin')}")
            env.pop("NIGHTDRIVE_QS_CRASHED", None)
            if crashed:
                env["NIGHTDRIVE_QS_CRASHED"] = "1"
            run = subprocess.run(["qs", "-p", str(tmp / "shell.qml")], env=env,
                                 capture_output=True, text=True, timeout=30)
            out = run.stdout + run.stderr
            self.assertIn("GEN 2", out, "the shell didn't reload:\n" + out)
            return log.read_text().splitlines() if log.exists() else []

    def test_start_and_reload_are_quiet(self):
        self.assertEqual(self.run_shell(crashed=False), [])

    def test_crash_says_so_once(self):
        sent = self.run_shell(crashed=True)
        self.assertEqual(len(sent), 1, sent)
        self.assertIn("The top bar crashed and started again", sent[0])
        self.assertNotIn("suppress-sound", sent[0])   # it comes with its sound


if __name__ == "__main__":
    unittest.main()
