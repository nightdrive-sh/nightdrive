#!/usr/bin/env python3
"""AppReload waits while `hold` is true (#6380): the desktop's reload took the open launcher away. It comes once the hold
ends and a moment has passed, not if it is held again at once, and at the latest after holdMax. The real AppReload
runs offscreen, with Quickshell's own reload put aside; that a held reload then does come, on the new code, is
../launcher_keeps_place_sandbox_test.py's, in the sandbox."""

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
import Quickshell.Io
ShellRoot {
    id: root
    property int reloads: 0
    property int step: 0
    AppReload { id: r; holdAfter: 200; holdMax: 60000; onReloading: root.reloads++ }
    function say(name) { console.warn("SAID " + name + "=" + root.reloads) }
    // A step is taken once the reload the last one asks for is there; one that asks for none, after a second and a half
    property int want: 0
    property int waited: 0
    Timer {
        running: true; interval: 100; repeat: true
        onTriggered: {
            if (++root.waited > 200) { console.warn("GAVE UP"); Qt.quit(); return }
            if (root.want > 0 ? root.reloads < root.want : root.waited < 15) return
            root.waited = 0; root.want = 0
            const s = root.step++
            if (s === 0) { r.ask(); say("free"); r.hold = true; r.ask(); r.ask() }
            else if (s === 1) { say("held"); r.hold = false; r.hold = true }       // closed and opened again at once
            else if (s === 2) { say("reopened"); r.hold = false; r.ask(); say("closing"); root.want = 2 }   // not before holdAfter
            else if (s === 3) { say("closed"); r.hold = true; r.hold = false }     // nothing asked for meanwhile
            // Closed while another change is being written: git's lock is there, so it waits for that to end
            else if (s === 4) { say("idle"); lock.running = true; r.hold = true; r.ask() }
            else if (s === 5) { r.hold = false }
            else if (s === 6) { say("locked"); unlock.running = true; root.want = 3 }
            else if (s === 7) { say("unlocked"); r.holdMax = 200; r.hold = true; r.ask(); root.want = 4 }
            else { say("longest"); Qt.quit() }
        }
    }
    Process { id: lock; command: ["touch", Quickshell.shellDir + "/.git/index.lock"] }
    Process { id: unlock; command: ["rm", Quickshell.shellDir + "/.git/index.lock"] }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Hold(unittest.TestCase):
    def test_it_waits(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = (HERE / "AppReload.qml").read_text()
            self.assertEqual(text.count("Quickshell.reload(false)"), 1)
            (Path(tmp) / "AppReload.qml").write_text(text.replace("Quickshell.reload(false)", ""))
            (Path(tmp) / "shell.qml").write_text(SHELL)
            (Path(tmp) / ".git").mkdir()
            for name in ("reload_watch.py", "folderwatch.py"):
                (Path(tmp) / "kit").mkdir(exist_ok=True)
                (Path(tmp) / "kit" / name).symlink_to(HERE / name)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", tmp], env=env, capture_output=True, text=True, timeout=60)
        said = dict(re.findall(r"SAID (\w+)=(\d+)", run.stdout + run.stderr))
        self.assertEqual(said, {"free": "1", "held": "1", "reopened": "1", "closing": "1", "closed": "2", "idle": "2",
                                "locked": "2", "unlocked": "3", "longest": "4"}, run.stdout + run.stderr)


if __name__ == "__main__":
    unittest.main()
