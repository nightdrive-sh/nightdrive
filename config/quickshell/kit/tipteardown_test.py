#!/usr/bin/env python3
"""A tip whose window's look is destroyed before it says nothing in the log (#5936):
`.github/ci/check.py --test config/quickshell/kit/tipteardown_test.py`.

On every reload of the desktop's shell, New task's look (AppLook) went before the tips of its buttons, and Tip's
bindings on it filled the log with "Unable to assign [undefined]" or "Cannot read property 'solid' of null". Here a
look is destroyed under a shown tip, in Quickshell offscreen.

On the desk's reload the tip's context is gone too by then, and Qt sets undefined without running the binding (#6057).
Offscreen a reload doesn't come to that (tried: a file changed, Quickshell.reload, New task's own window), only the
sandbox's does, with the tasks plugin on. So the second test reads Tip.qml: what is bound to the look or the window has to
be let go in its onDestruction."""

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
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 300; implicitHeight: 200
        property var look: null
        Component { id: looks; AppLook {} }
        Component { id: tips; Tip { text: "Archive"; keys: "e"; hovered: true } }
        Component.onCompleted: { look = looks.createObject(null); tips.createObject(win.contentItem, { c: look }) }
        Timer { running: true; interval: 800; onTriggered: { console.warn("DESTROY"); win.look.destroy() } }
        Timer { running: true; interval: 1300; onTriggered: { console.warn("RESULT"); Qt.quit() } }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class TipTeardown(unittest.TestCase):
    def test_look_destroyed_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for name in ("kit", "Theme.qml", "Icons.qml", "TouchScroll.qml"):     # as an app links them
                (d / name).symlink_to(HERE.parent / name)
            (d / "shell.qml").write_text(SHELL)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(d)], env=env, capture_output=True, text=True, timeout=60)
        log = run.stdout + run.stderr
        self.assertIn("DESTROY", log)
        self.assertIn("RESULT", log)
        self.assertEqual([line for line in log.splitlines() if "Tip.qml" in line], [])

    def test_every_binding_on_the_look_is_let_go(self):
        code = re.sub(r"//.*", "", (HERE / "Tip.qml").read_text())
        bound = re.findall(r"([\w.]+): (?:root\.c\b|Window\.window\b)", code)
        self.assertIn("border.color", bound)
        handler = re.search(r"Component\.onDestruction: \{(.*?)\n    \}", code, re.S)
        self.assertIsNotNone(handler, "Tip.qml has no onDestruction")
        # x.color = x.color: written to itself, the binding is gone and the tip looks the same
        freed = re.findall(r"\b\w+\.([\w.]+) = (?=\w)", handler[1])
        self.assertEqual(sorted(freed), sorted(bound))


if __name__ == "__main__":
    unittest.main()
