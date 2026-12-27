#!/usr/bin/env python3
"""A name that isn't UTF-8 in the folder view (#4900): `.github/ci/check.py --test plugins/files/app/folder_raw_test.py`.
Qt's FolderListModel decodes a name as UTF-8 and leaves out the file it then can't find, so a Latin-1 name (an old
USB stick, a Windows zip) wasn't in the folder view at all, and a folder whose own path is such a name showed nothing.
lib/listing.py lists and watches those, and Folder.qml adds its rows.

Folder.qml runs in Quickshell (offscreen) on a throwaway folder: its rows must have the Latin-1 file there at the
start, one made while it shows, and in a folder named so, its files; and ⌘R (reread) must still work."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Each Folder prints its rows' names (a byte that isn't UTF-8 as its lone surrogate's code, U+DCxx) at each rebuild;
# the first folder then gets a new Latin-1 file, made by a Process from the bytes (Qt's argv would drop one)
RUNNER = """
import QtQuick
import Quickshell
import Quickshell.Io
import "app" as A
ShellRoot {
    function names(f) {
        return f.rows.map(r => r.name.replace(/[\\uDC80-\\uDCFF]/g, c => "<" + c.charCodeAt(0).toString(16) + ">")).join("|")
    }
    A.Folder {
        id: plain
        path: "%(plain)s"
        property bool made: false
        onRebuilt: {
            console.warn("PLAIN " + names(plain))
            if (!made && rows.length === 2) { made = true; make.running = true }
        }
    }
    A.Folder {
        id: odd
        // The folder's path as a search row has it: its byte as a lone surrogate
        path: "%(parent)s/" + "dir" + String.fromCharCode(0xDCE9)
        onRebuilt: console.warn("ODD " + names(odd) + " " + (rows[0] ? rows[0].path.charCodeAt(rows[0].path.length - 7).toString(16) : ""))
    }
    // One Folder stepping from the plain folder into the Latin-1 one and back: each folder's own listing, not the
    // one before's (only the Latin-1 names in the odd folder, every file twice back in the plain one)
    A.Folder {
        id: step
        path: "%(other)s"
        property int at: 0
        onRebuilt: {
            if (!rows.length || readPath !== path) return
            console.warn("STEP" + at + " " + names(step))
            if (at === 0) { at = 1; path = odd.path }
            else if (at === 1) { at = 2; path = "%(other)s" }
        }
    }
    Process {
        id: make
        command: ["python3", "-I", "-c", "open(b'%(plain)s/na\\\\xefve.txt', 'wb').close()"]
    }
    Timer { running: true; interval: 5000; onTriggered: Qt.quit() }
}
"""


def write(path):
    with open(path, "wb") as f:    # bytes: pathlib takes no such name
        f.write(b"x")


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class RawNames(unittest.TestCase):
    def test_latin1_names_show(self):
        with tempfile.TemporaryDirectory() as tmp:
            plain = Path(tmp) / "plain"
            plain.mkdir()
            (plain / "a.txt").write_bytes(b"x")
            write(os.fsencode(plain) + b"/caf\xe9.txt")
            odd = os.fsencode(tmp) + b"/dir\xe9"
            os.mkdir(odd)
            write(odd + b"/b.txt")
            write(odd + b"/\xe0.txt")
            other = Path(tmp) / "other"
            other.mkdir()
            (other / "x.txt").write_bytes(b"")
            shell = Path(tmp) / "shell"
            shell.mkdir()
            # As Quickshell has the app: its singletons (Mounts) work, and ../lib is beside it
            (shell / "app").symlink_to(HERE)
            (shell / "lib").symlink_to(HERE.parent / "lib")
            (shell / "shell.qml").write_text(RUNNER % {"plain": plain, "parent": tmp, "other": other})
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", XDG_CACHE_HOME=tmp + "/cache")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=60)
            out = run.stdout + run.stderr
            plains = [line.split("PLAIN ", 1)[1].strip() for line in out.splitlines() if "PLAIN " in line]
            odds = [line.split("ODD ", 1)[1].strip() for line in out.splitlines() if "ODD " in line]
            self.assertIn("a.txt|caf<dce9>.txt", plains, out)
            self.assertEqual(plains[-1], "a.txt|caf<dce9>.txt|na<dcef>ve.txt", out)
            # Its rows' paths keep the folder's byte too: "dir" + U+DCE9 then "/b.txt"
            self.assertEqual(odds[-1], "b.txt|<dce0>.txt dce9", out)
            steps = [line.split("STEP", 1)[1].strip() for line in out.splitlines() if "STEP" in line]
            self.assertEqual(steps, ["0 x.txt", "1 b.txt|<dce0>.txt", "2 x.txt"], out)


if __name__ == "__main__":
    unittest.main()
