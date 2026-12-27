#!/usr/bin/env python3
"""Dictation.qml follows a Voxtype installed while the shell runs (#6154): its folder in the runtime dir comes only with
its daemon's first start, and FileView doesn't notice a file whose folder wasn't there when the watch began.

The file itself runs in Quickshell (offscreen), in a throwaway home and runtime dir."""

import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHELL = """
import QtQuick
import Quickshell
import Quickshell.Io
ShellRoot {
    Dictation {
        id: d
        function tell() { out.setText(current + (suppressed ? " suppressed" : "")) }
        onCurrentChanged: tell()
        onSuppressedChanged: tell()
    }
    FileView { id: out; path: Quickshell.env("HOME") + "/out"; atomicWrites: true; printErrors: false }
    Component.onCompleted: ready.setText("1")
    FileView { id: ready; path: Quickshell.env("HOME") + "/ready"; printErrors: false }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.vox = self.home / "run/voxtype"
        self.vox.parent.mkdir(mode=0o700)
        conf, bin_ = self.home / "qs", self.home / "bin"
        conf.mkdir()
        bin_.mkdir()
        shutil.copy(HERE / "Dictation.qml", conf)
        (conf / "shell.qml").write_text(SHELL)
        for name in ("pw-cat", "voxtype-audio-bridge"):     # no sound, no socket
            (bin_ / name).write_text("#!/bin/sh\n")
            (bin_ / name).chmod(0o755)
        self.env = dict(os.environ, HOME=tmp.name, XDG_RUNTIME_DIR=str(self.vox.parent), QT_QPA_PLATFORM="offscreen",
                        PATH=f"{bin_}:{os.environ['PATH']}", NO_COLOR="1")

    def start(self):
        log = open(self.home / "log", "w")
        self.addCleanup(log.close)
        qs = subprocess.Popen(["qs", "-p", str(self.home / "qs/shell.qml")], env=self.env, stdout=log,
                              stderr=subprocess.STDOUT)
        self.addCleanup(qs.wait)
        self.addCleanup(qs.kill)
        self.wait_for("ready", "1")
        time.sleep(1)       # the watches are set by now

    def wait_for(self, name, want):
        path, end = self.home / name, time.monotonic() + 15
        while time.monotonic() < end:
            if path.exists() and path.read_text() == want:
                return
            time.sleep(0.05)
        got = path.read_text() if path.exists() else None
        self.fail(f"{name}: {got!r}, not {want!r}\n" + (self.home / "log").read_text())

    def dictate(self):
        """What the daemon does: its folder if there is none, then the state at each change."""
        self.vox.mkdir(exist_ok=True)
        for state in ("idle", "recording", "transcribing", "idle"):
            (self.vox / "state").write_text(state)
            if state != "idle":
                self.wait_for("out", state)
        self.wait_for("out", "idle")
        (self.vox / "osd_suppressed").write_text("")
        self.wait_for("out", "idle suppressed")
        (self.vox / "osd_suppressed").unlink()
        self.wait_for("out", "idle")

    def test_installed_while_running(self):
        self.start()
        self.dictate()

    def test_there_at_start(self):
        self.vox.mkdir()
        (self.vox / "state").write_text("idle")
        self.start()
        self.dictate()


if __name__ == "__main__":
    unittest.main()
