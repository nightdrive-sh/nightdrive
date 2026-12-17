#!/usr/bin/env python3
"""AppTestKeys reaches a window's Shortcuts past a list it can't count (#5351, #5323):
`.github/ci/check.py --test config/quickshell/kit/apptestkeys_test.py`.

Under testwin, AppTestKeys walks the window's items and gives each Shortcut the program's context, so a test's ⌘ keys
reach it with no focus window (kit/AppTestKeys.qml, #4311). A Quickshell Scope's children (a ReloadPropagator) can't be
counted: reading their length threw "List doesn't define a Count function", which ended the whole walk, so Studio's
Shortcuts after one got none of `testwin keys`' ⌘ keys. Here a window with a Scope before its Shortcut runs in
Quickshell offscreen as under testwin: the Shortcut gets Qt.ApplicationShortcut, a ⌘ key reaches it, and no warning."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

SHELL = r'''
import QtQuick
import QtTest
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 300; implicitHeight: 200
        property int fired: 0
        AppTestKeys {}
        // Its children are a list Qt can't count; the walk meets it before the window's own Shortcut
        Item { Scope {} }
        Shortcut { id: cut; sequences: ["Ctrl+O", "Meta+O"]; onActivated: win.fired++ }
        TestEvent { id: events }
        Timer {
            running: true; interval: 600
            onTriggered: {
                const out = { app: cut.context === Qt.ApplicationShortcut }
                events.keyClick(Qt.Key_O, Qt.MetaModifier, -1)
                out.fired = win.fired
                console.warn("RESULT " + JSON.stringify(out)); Qt.quit()
            }
        }
        Timer { running: true; interval: 15000; onTriggered: { console.warn("RESULT {}"); Qt.quit() } }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class WalkPastScope(unittest.TestCase):
    def test_shortcut_widened(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "kit").mkdir()
            for f in HERE.iterdir():
                (d / "kit" / f.name).symlink_to(f)
            (d / "shell.qml").write_text(SHELL)
            run_dir = d / "run"
            (run_dir / "nightdrive/testwin").mkdir(parents=True)   # where AppTestKeys writes NAME.quiet
            run_dir.chmod(0o700)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_TESTWIN="TESTWIN-1",
                       XDG_RUNTIME_DIR=str(run_dir))
            run = subprocess.run(["qs", "-p", str(d)], env=env, capture_output=True, text=True, timeout=60)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found or found.group(1) == "{}":
            raise AssertionError(f"the window didn't run:\n{log}")
        self.assertNotIn("Count function", log)
        out = json.loads(found.group(1))
        self.assertTrue(out["app"], "the Shortcut past the Scope kept the window's context")
        self.assertEqual(out["fired"], 1, "⌘O didn't reach the Shortcut")


if __name__ == "__main__":
    unittest.main()
