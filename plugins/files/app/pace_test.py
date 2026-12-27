#!/usr/bin/env python3
"""The time a copy still takes, in words that hold still (Pace.js, #6170): `.github/ci/check.py --test
plugins/files/app/pace_test.py`. An even copy and one whose speed swings: nothing told at first, then only fewer minutes."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

PACE = """
import Quickshell
import QtQuick
import "%s" as Pace
// A timer: Qt.quit() before the event loop runs does nothing
ShellRoot { Timer { running: true; interval: 1; onTriggered: {
    const run = (speed, total) => { let p = Pace.start(), done = 0, told = []
        for (let t = 1; t < 4000 && done < total; t++) { done += speed(t); p = Pace.look(p, t, done, total); told.push(p.minutes) }
        return told }
    const even = run(t => 100, 100 * 1200), rough = run(t => t %% 7 < 3 ? 170 : 50, 100 * 1200)
    console.warn("RESULT " + JSON.stringify({ even: even, rough: rough, stuck: run(t => t >= 100 && t < 300 ? 0 : 100, 100 * 1200),
        words: [-1, 0, 1, 45, 80, 120, 4000].map(Pace.words), files: [1, 999, 83554, 1234567].map(Pace.files) }))
    Qt.quit()
} } }
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class PaceWords(unittest.TestCase):
    def test_the_time_left_comes_late_and_only_counts_down(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "shell.qml").write_text(PACE % (Path(__file__).resolve().parent / "Pace.js"))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", XDG_RUNTIME_DIR=tmp)
            r = subprocess.run(["qs", "-p", tmp + "/shell.qml"], env=env, capture_output=True, text=True, timeout=30)
        out = r.stdout + r.stderr
        self.assertIn("RESULT ", out)
        got = json.loads(out.split("RESULT ", 1)[1].splitlines()[0])
        for name in ("even", "rough", "stuck"):      # stuck: 200 s with nothing done
            told = [m for m in got[name] if m >= 0]
            self.assertTrue(all(m < 0 for m in got[name][:5]), got[name][:9])
            self.assertEqual(told, sorted(told, reverse=True), name)      # never back up
            self.assertEqual(told[-1], 0)
        self.assertEqual(got["words"], ["", "under a minute left", "1 min left", "45 min left", "1 h 20 min left", "2 h left", "3 days left"])
        self.assertEqual(got["files"], ["1 file", "999 files", "83 554 files", "1 234 567 files"])


if __name__ == "__main__":
    unittest.main()
