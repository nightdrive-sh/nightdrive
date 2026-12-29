#!/usr/bin/env python3
"""Three quick ⌃Enter on three apps keep all three (#4755): LauncherApps' pin wrote through one Process whose command was
set again while it ran, so the middle one of three was lost (the row showed it, then went back). The same for ⌥Enter's
start at login.

LauncherApps.qml runs in Quickshell (offscreen) with a stand-in launcher, a throwaway HOME, and a slow sync-apps and
autostart, so the second and third presses come while the first is still being written."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

RUNNER = """
import QtQuick
import Quickshell
ShellRoot {
    LauncherApps {
        id: apps
        launcher: QtObject { property bool open: false; property string scripts: "%(scripts)s"; function keepSelection() {} }
    }
    Timer {
        running: true; interval: 200
        onTriggered: {
            for (const n of ["a", "b", "c"]) {
                apps.togglePin({ path: "/apps/" + n + ".desktop", shown: false })
                apps.toggleAutostart({ path: "/apps/" + n + ".desktop" })
            }
        }
    }
    // done once both queues are empty again
    Timer {
        running: true; interval: 100; repeat: true
        property int ticks: 0
        onTriggered: { if (++ticks > 6 && !pinsBusy() || ticks > 100) { console.warn("RESULT {}"); Qt.quit() } }
        function pinsBusy() { const r = apps.resources; for (let i = 0; i < r.length; i++) if (r[i].busy === true) return true; return false }
    }
}
"""

SLOW_SYNC = "#!/bin/sh\nsleep 0.3\n"
# The real one adds an id to a list; this one only says in which order they came
SLOW_AUTOSTART = '#!/bin/sh\n[ "$1" = add ] || exit 0\nsleep 0.2\necho "$2" >> "$HOME/autostart.log"\n'


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Pins(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            shell = Path(tmp) / "shell"
            scripts = Path(tmp) / "scripts"
            for d in (home / ".config/fuzzel", home / ".config/hypr/scripts", shell / "prefs", scripts):
                d.mkdir(parents=True)
            for name, body in ((home / ".config/fuzzel/sync-apps", SLOW_SYNC), (home / ".config/hypr/scripts/autostart", SLOW_AUTOSTART)):
                name.write_text(body)
                name.chmod(0o755)
            for f in ("ndsettings.py", "ndsettings_legacy.py", "ndsettings_region.py"):
                (scripts / f).symlink_to(HERE.parent / "hypr/scripts" / f)
            for f in ("LauncherApps.qml", "ShQueue.qml", "Sh.qml", "WebappClass.js"):
                shutil.copy(HERE / f, shell / f)
            for f in ("InstalledApps.qml", "LoginApps.qml", "Writes.qml", "Lasting.js"):
                shutil.copy(HERE / "prefs" / f, shell / "prefs" / f)
            (shell / "shell.qml").write_text(RUNNER % {"scripts": scripts})
            env = dict(os.environ, HOME=str(home), QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell / "shell.qml")], env=env, capture_output=True, text=True, timeout=60)
            if not re.search(r"RESULT", run.stdout + run.stderr):
                raise AssertionError("LauncherApps didn't run:\n" + run.stdout + run.stderr)
            state = home / ".config/nightdrive/settings/apps.json"
            cls.apps = json.loads(state.read_text()) if state.exists() else {}
            log = home / "autostart.log"
            cls.autostart = log.read_text().split() if log.exists() else []

    def test_three_pins_kept(self):
        self.assertEqual(self.apps, {"a.desktop": "shown", "b.desktop": "shown", "c.desktop": "shown"})   # hidden ones shown

    def test_three_login_apps_in_order(self):
        self.assertEqual(self.autostart, ["a.desktop", "b.desktop", "c.desktop"])


if __name__ == "__main__":
    unittest.main()
