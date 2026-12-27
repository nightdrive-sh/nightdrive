#!/usr/bin/env python3
"""A network drive that doesn't answer doesn't stop the window (#6171): `.github/ci/check.py --test
plugins/files/app/folder_slow_test.py`. Qt's FolderListModel asks the disk in the window's own thread, and holds a lock
the window waits for while its thread reads: with a drive that didn't answer Files hung ("Application Not Responding").
So lib/listing.py reads the folders on such a drive, and the one its mount point is in, in a process of its own.

Folder.qml runs in Quickshell (offscreen) on an rclone mount made here, whose process is then stopped (SIGSTOP): every
call on it waits, as while rclone renames a big folder. Meanwhile a timer must go on ticking, the folder must say it
waits, others must open; and once the drive answers again its folder comes."""
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "netdrive/lib"))
from mounttest import fuse_usable  # noqa: E402

STILL = 700            # ms the window may stand still at most: a hang is seconds long
RUNNER = """
import QtQuick
import Quickshell
import "app" as A
ShellRoot {
    A.Folder { id: f; path: "%(mnt)s" }
    property real last: Date.now()
    property real worst: 0
    property int at: 0
    property real since: Date.now()
    function names() { return f.readPath === f.path ? f.rows.map(r => r.name + (r.dir ? "/" : "")).join("|") : "-" }
    // [when, then]: each step waits for its when
    property var steps: [
        [() => names() === "a.txt|sub/" || names() === "sub/|a.txt", () => console.warn("STOP")],
        [() => Date.now() - since > 1500, () => f.reread()],
        [() => Date.now() - since > 500, () => f.path = "%(mnt)s/sub"],
        [() => f.waiting && !f.rows.length, () => { console.warn("WAITING " + f.drive); f.path = "%(local)s" }],
        [() => names() === "mine", () => { console.warn("LOCAL"); f.path = "%(root)s" }],
        [() => names().indexOf("mnt/") >= 0, () => { console.warn("PARENT"); f.path = "%(mnt)s/sub" }],
        [() => f.waiting && !f.rows.length, () => console.warn("GO")],
        [() => names() === "b.txt", () => { console.warn("BACK, still for " + worst + " ms"); Qt.quit() }],
    ]
    Timer {
        running: true; repeat: true; interval: 50
        onTriggered: {
            const now = Date.now()
            if (at > 0) worst = Math.max(worst, now - last)
            last = now
            if (steps[at][0]()) { since = now; steps[at++][1]() }
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
@unittest.skipUnless(shutil.which("rclone") and fuse_usable(), "needs rclone and /dev/fuse")
class Slow(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="files-slow-")).resolve()
        served, self.mnt = self.tmp / "served", self.tmp / "root/mnt"
        (served / "sub").mkdir(parents=True)
        (served / "a.txt").write_text("x")
        (served / "sub/b.txt").write_text("x")
        (self.tmp / "local").mkdir()
        (self.tmp / "local/mine").write_text("x")
        self.mnt.mkdir(parents=True)
        self.rclone = subprocess.Popen(["rclone", "mount", str(served), str(self.mnt), "--config", "/dev/null",
                                        "--cache-dir", str(self.tmp / "cache")],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.monotonic() + 20
        while not os.path.ismount(self.mnt):
            self.assertLess(time.monotonic(), end, "rclone didn't mount")
            time.sleep(0.1)

    def tearDown(self):
        self.rclone.send_signal(signal.SIGCONT)
        self.rclone.terminate()
        self.rclone.wait(15)
        subprocess.run(["fusermount3", "-uz", str(self.mnt)], capture_output=True)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_window_goes_on(self):
        shell = self.tmp / "shell"
        shell.mkdir()
        # As Quickshell has the app: its singletons (Mounts) work, and ../lib is beside it
        (shell / "app").symlink_to(HERE)
        (shell / "lib").symlink_to(HERE.parent / "lib")
        (shell / "shell.qml").write_text(RUNNER % {"mnt": self.mnt, "local": self.tmp / "local",
                                                   "root": self.tmp / "root"})
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", XDG_CACHE_HOME=str(self.tmp / "qs"))
        qs = subprocess.Popen(["qs", "-p", str(shell)], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        over = threading.Timer(25, qs.kill)
        over.start()
        out = ""
        for line in qs.stdout:
            out += line
            if "STOP" in line:
                self.rclone.send_signal(signal.SIGSTOP)
            elif "GO" in line:
                self.rclone.send_signal(signal.SIGCONT)
        over.cancel()
        qs.wait()
        for said in ("WAITING mnt", "LOCAL", "PARENT", "BACK"):
            self.assertIn(said, out)
        self.assertLess(int(re.search(r"still for (\d+) ms", out)[1]), STILL, out)


if __name__ == "__main__":
    unittest.main()
