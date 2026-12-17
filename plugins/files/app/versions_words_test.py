#!/usr/bin/env python3
"""Previous versions' words (Versions.js, #5042): when a version is from, and why there is none. The .js is QML's, so it
runs in Quickshell (offscreen), as filemenu_test.py does."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parent
RUNNER = """
import QtQuick
import Quickshell
import "%s" as Words
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const r = { medium: "d MMM yyyy", time: "HH:mm" }, now = new Date(2026, 11, 13, 0, 10)
            console.warn("RESULT " + JSON.stringify({
                when: ["2026-12-13T00:05:00", "2026-12-12T23:50:00", "2026-12-08T21:09:00", ""].map(t => Words.when(t, r, now)),
                none: [{ left_out: "why", snapshots: 3 }, { snapshots: 0 }, { snapshots: 1 }, { snapshots: 7 }, null, { snapshots: 7, unread: 2 }].map(Words.none) }))
            Qt.quit()
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Words(unittest.TestCase):
    def test_words(self):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % (APP / "Versions.js").as_uri())
            run = subprocess.run(["qs", "-p", str(shell)], env=dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1"),
                                 capture_output=True, text=True, timeout=30)
        found = re.search(r"RESULT (\{.*\})", run.stdout + run.stderr)
        self.assertTrue(found, run.stdout + run.stderr)
        out = json.loads(found.group(1))
        self.assertEqual(out["when"], ["Today 00:05", "Yesterday 23:50", "Tue 8 Dec 2026, 21:09", ""])
        self.assertIn("why", out["none"][0])
        self.assertIn("no backup", out["none"][1])
        self.assertIn("one backup", out["none"][2])
        self.assertIn("None of the 7", out["none"][3])
        self.assertEqual(out["none"][4], "")
        self.assertIn("2 of 7", out["none"][5])


if __name__ == "__main__":
    unittest.main()
