#!/usr/bin/env python3
"""Two promises of config/quickshell/prefs (#5877), the real parts in Quickshell offscreen with stand-ins for the scripts: a
program that a change leaves running (EasyEffects, by `eq set`) doesn't hold up the changes after it, and VNC Display's
password is neither read nor kept once a device's page is left, also when a change made on it ends only then.
Run: .github/ci/check.py --test config/quickshell/prefs_writes_test.py"""
# verify-scans: config/quickshell/prefs/Writes.qml config/quickshell/prefs/VncPrefs.qml config/quickshell/prefs/Lasting.js
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PREVIEW = "import QtQuick\nItem { property var c; signal dismissed() }\n"
VNC = """#!/bin/sh
case $1 in
  list) echo '[{"name": "ipad", "port": 5900, "on": true}]' ;;
  show) echo show >> "$HOME/shown"; echo '{"name": "ipad", "password": "made-up"}' ;;
  *) sleep 1 ;;
esac
"""
SHELL = '''import QtQuick
import Quickshell
import qs.prefs
FloatingWindow {
    id: w
    property var out: ({ written: [] })
    property bool page: true
    property int at: 0
    Writes { id: writes; name: "test"; onWritten: job => w.out.written.push(job) }
    VncPrefs { id: vnc; connects: w.page }
    property var steps: [
        () => { writes.write(["bash", "-c", "sleep 25 >/dev/null 2>&1 &"], "first"); writes.write(["true"], "second"); vnc.read(); vnc.cur = "ipad" },
        () => { out.open = vnc.info ? vnc.info.password : ""; vnc.turn("ipad", false); page = false; out.left = vnc.info },
        () => {},
        () => { out.after = vnc.info; out.busy = vnc.busy; page = true; vnc.readInfo() },
        () => { out.again = vnc.info ? vnc.info.password : ""; console.warn("RESULT " + JSON.stringify(out)); Qt.quit() },
    ]
    Timer { running: true; repeat: true; interval: 2000; triggeredOnStart: true; onTriggered: w.steps[w.at++]() }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Prefs(unittest.TestCase):
    def test_writes_and_the_password(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, home, run = (Path(tmp) / n for n in ("app", "home", "run"))
            app.mkdir()
            (home / ".local/bin").mkdir(parents=True)
            run.mkdir(mode=0o700)
            for f in HERE.iterdir():
                if f.is_file() and f.suffix in (".qml", ".js", "") and f.name != "shell.qml":
                    (app / f.name).symlink_to(f)
            for folder in ("kit", "prefs"):
                (app / folder).mkdir()
                for f in (HERE / folder).iterdir():
                    if f.is_file() and f.suffix in (".qml", ".js") and f.name != "AppImagePreview.qml":
                        (app / folder / f.name).symlink_to(f)
            (app / "kit/AppImagePreview.qml").write_text(PREVIEW)
            (app / "shell.qml").write_text(SHELL)
            (home / ".local/bin/vnc-display").write_text(VNC)
            (home / ".local/bin/vnc-display").chmod(0o755)
            env = {"PATH": os.environ["PATH"], "HOME": str(home), "XDG_RUNTIME_DIR": str(run), "QT_QPA_PLATFORM": "offscreen",
                   "QT_QPA_PLATFORMTHEME": "generic", "NO_COLOR": "1", "LANG": "C.UTF-8"}
            r = subprocess.run(["qs", "-p", str(app)], env=env, cwd=home, capture_output=True, text=True, timeout=60)
            found = re.search(r"RESULT (\{.*\})", r.stdout + r.stderr)
            self.assertTrue(found, r.stdout + r.stderr)
            out = json.loads(found[1])
            self.assertEqual(out["written"], ["first", "second"], "the second waits for what the first left running")
            self.assertEqual((out["open"], out["left"], out["busy"], out["after"], out["again"]), ("made-up", None, "", None, "made-up"))


if __name__ == "__main__":
    unittest.main()
