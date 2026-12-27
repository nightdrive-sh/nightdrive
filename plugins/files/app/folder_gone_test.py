#!/usr/bin/env python3
"""A folder that isn't there has no rows (#5823): `.github/ci/check.py --test plugins/files/app/folder_gone_test.py`.
FolderListModel, given one as its first folder, reads the process's working directory and says Ready, so a window
opened again on a disk unmounted since listed that folder's files under the missing one's path.

Folder.qml runs in Quickshell (offscreen) with a file in its working directory, and goes step by step: a missing
folder first, hidden files on, ⌘R once it is made, into one that is there, to another missing one, and back; one
deleted while it shows; and one with a # in its name, which the model takes for missing though it is there."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
sys.path.insert(0, str(HERE))
import appkeys  # noqa: E402
import appkeys_test  # noqa: E402

APP = "plugins/files/app/"
PROBE = """
    IpcHandler {
        target: "probe"
        function state(): string { return JSON.stringify([win.path, win.rows.map(r => r.name), win.gone, win.loading]) }
    }
"""

# [rows, gone, read, loading] at the start and after each of the steps
GONE, THERE = ["", True, True, False], ["mine", False, True, False]
STEPS = [
    GONE,                               # the first folder, missing
    GONE,                               # hidden files on
    GONE,                               # made meanwhile: nothing tells the model
    ["new", False, True, False],        # ⌘R finds it
    THERE, GONE,
    GONE, GONE,                         # hidden files off, ⌘R
    THERE, GONE,
    ["stray", False, True, False],      # the working directory itself is a folder like any other
    ["odd", False, True, False], ["last", False, True, False],
    GONE,                               # deleted while it shows
]

RUNNER = """
import QtQuick
import Quickshell
import Quickshell.Io
import "app" as A
ShellRoot {
    A.Folder { id: f; path: "%(dir)s/late 100%%25 #1" }
    Process { id: make; command: ["sh", "-c", 'mkdir "$0" && : > "$0/new"', f.path] }
    Process { id: remove; command: ["rm", "-r", "%(dir)s/doomed"] }
    A.Folder { id: first; path: "%(dir)s/a #1" }
    property var steps: [
        () => f.showHidden = true,
        () => make.running = true,
        () => f.reread(),
        () => f.path = "%(dir)s/there",
        () => f.path = "%(dir)s/nowhere",
        () => f.showHidden = false,
        () => f.reread(),
        () => f.path = "%(dir)s/there/../there/",
        () => f.path = "%(dir)s/nowhere",
        () => f.path = "%(cwd)s",
        () => f.path = "%(dir)s/a #1",
        () => f.path = "%(dir)s/doomed",
        () => remove.running = true,
    ]
    // Each step's state is taken after half a second, so a wrong one has the time to come; and a slow machine gets more
    readonly property var wanted: %(wanted)s
    property int at: 0
    property int ticks: 0
    Timer {
        running: true; repeat: true; interval: 100
        onTriggered: {
            const state = JSON.stringify([f.rows.map(r => r.name).join("|"), f.gone, f.readPath === f.path, f.loading])
            ticks++
            if (ticks < 5 || ticks < 60 && (state !== JSON.stringify(wanted[at]) || !first.rows.length)) return
            ticks = 0
            console.warn("STEP " + state)
            if (at === 0) console.warn("FIRST " + first.rows.map(r => r.name).join("|"))
            if (at === steps.length) Qt.quit()
            else steps[at++]()
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Gone(unittest.TestCase):
    def test_no_rows_of_another_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            for d, file in (("cwd", "stray"), ("there", "mine"), ("a #1", "odd"), ("doomed", "last")):
                (Path(tmp) / d).mkdir()
                (Path(tmp) / d / file).write_text("x")
            shell = Path(tmp) / "shell"
            shell.mkdir()
            # As Quickshell has the app: its singletons (Mounts) work, and ../lib is beside it
            (shell / "app").symlink_to(HERE)
            (shell / "lib").symlink_to(HERE.parent / "lib")
            (shell / "shell.qml").write_text(RUNNER % {"dir": tmp, "cwd": tmp + "/cwd",
                                                       "wanted": json.dumps(STEPS)})
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", XDG_CACHE_HOME=tmp + "/cache")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=60, cwd=tmp + "/cwd")
            out = run.stdout + run.stderr
            steps = [json.loads(line.split("STEP ", 1)[1]) for line in out.splitlines() if "STEP " in line]
            self.assertEqual(steps, STEPS, out)
            self.assertIn("FIRST odd\n", out)


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class InFiles(unittest.TestCase):
    """The same in Files' own window, where listing.py is found another way than from a test's shell"""
    def test_the_window_says_so(self):
        window = (ROOT / APP / "FilesWindow.qml").read_text()
        self.assertIn("    AppTestKeys {}", window)
        app = appkeys.App(APP.rstrip("/"), appkeys_test.Files.fill, stubs=appkeys_test.Files.STUBS,
                          stays=appkeys_test.Files.STAYS,
                          stand_ins={**appkeys_test.Files.STAND_INS,
                                     APP + "FilesWindow.qml": window.replace("    AppTestKeys {}", PROBE + "    AppTestKeys {}", 1)})
        self.addCleanup(app.close)
        odd = app.home / "a #1"
        odd.mkdir()
        (odd / "mine").write_text("x")
        with open(os.fsencode(odd) + b"/caf\xe9", "wb"):
            pass
        # The Latin-1 name in it is one only listing.py gives (IPC writes its byte as U+FFFD)
        for path, wanted in ((app.home / "nowhere/x", [[], True, False]), (odd, [["caf\ufffd", "mine"], False, False])):
            app.call("files", "openFolder", path)
            end, state = time.monotonic() + 15, None
            while state != [str(path), *wanted] and time.monotonic() < end:
                time.sleep(0.1)
                state = json.loads(app.call("probe", "state") or "null")
            self.assertEqual(state, [str(path), *wanted])


if __name__ == "__main__":
    unittest.main()
