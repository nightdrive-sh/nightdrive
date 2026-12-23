#!/usr/bin/env python3
"""⌘R reads the folder again (#4723): `.github/ci/check.py --test plugins/files/app/folder_reread_test.py`.
FolderListModel watches a folder's entries, not its files, so a file grown in place kept its old size after ⌘R,
which only rebuilt the rows from the model's old data. Folder.reread() makes the model list the folder anew.

Folder.qml runs in Quickshell (offscreen) on a throwaway folder: a file of 5000 bytes is grown to 12000, then
reread() is called, and the rows must say 12000. A file written in place and closed is read again by itself, once
listing.py says so (#5785)."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

RUNNER = """
import QtQuick
import Quickshell
import Quickshell.Io
import "file:%(app)s" as A
ShellRoot {
    A.Folder {
        id: f
        path: "%(dir)s"
        property int step: 0
        onRebuilt: {
            const r = rows.find(x => x.name === "f.bin")
            if (!r) return
            if (step === 0) { step = 1; grow.running = true }
            else if (step === 2 && r.size !== 5000) { console.warn("RESULT " + r.size); Qt.quit() }
        }
    }
    Process {
        id: grow
        command: %(grow)s
        onExited: { f.step = 2; %(then)s }
    }
    // The old size still after a while: the test says so, not a hang
    Timer { running: true; interval: 4000; onTriggered: { console.warn("RESULT " + (f.rows[0] ? f.rows[0].size : -1)); Qt.quit() } }
}
"""


@unittest.skipUnless(shutil.which("qs") and shutil.which("truncate"), "needs Quickshell (qs) and truncate")
class Reread(unittest.TestCase):
    def test_a_file_grown_in_place_shows_its_new_size(self):
        self.grown("f.reread()", ["truncate", "-s", "12000"])

    def test_a_file_written_in_place_is_read_again_by_itself(self):
        # The wait lets listing.py's watch be there first, as a person's save comes long after the folder is opened
        self.grown("", ["sh", "-c", 'sleep 1; head -c 12000 /dev/zero > "$0"'])

    def test_a_write_told_before_its_row_came(self):
        """listing.py quicker than the model (a slow drive): the write waits for the rows (#5785, in review)"""
        self.grown("f.unmatched = { 'f.bin': { size: 12000, modified: 0 } }; f.rebuild()", ["truncate", "-s", "12000"])

    def grown(self, then, grow):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "d"
            folder.mkdir()
            (folder / "f.bin").write_bytes(b"\0" * 5000)
            shell = Path(tmp) / "shell"
            shell.mkdir()
            (shell / "shell.qml").write_text(RUNNER % {
                "app": HERE, "dir": folder, "then": then, "grow": json.dumps([*grow, f"{folder}/f.bin"])})
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", XDG_CACHE_HOME=tmp + "/cache")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=60)
            sizes = [line.split("RESULT ", 1)[1].strip() for line in (run.stdout + run.stderr).splitlines()
                     if "RESULT " in line]
            if not sizes:
                raise AssertionError("no result from qs:\n" + run.stdout + run.stderr)
            self.assertEqual(sizes[0], "12000")


if __name__ == "__main__":
    unittest.main()
