#!/usr/bin/env python3
"""A knob turns only by a drag, the wheel or a MIDI keyboard (#5334): a press and release on its ring, anywhere on it,
leaves the value as it was (a click used to jump there: Reverb 8 became 98), and so does a click in its middle; a
drag up still turns it relative to where it began, and a double click still puts it back to its default. Real mouse
events (QtTest) on Knob.qml in a Quickshell window, offscreen.

    .github/ci/check.py --test plugins/studio/app/knob_click_test.py
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUICKSHELL = HERE.parents[2] / "config" / "quickshell"

# The knob's value follows moved(), as every panel's binding does. Its dial (50 px) sits 8 px down, centred in the
# knob, so its centre is (w/2, 8 + 25) and its ring 23 px from there.
RUNNER = """
import QtQuick
import QtTest
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 200; implicitHeight: 200
        AppLook { id: look }
        property int moves: 0
        Knob {
            id: k; c: look; label: "Reverb"; value: 0.08; reset: 0.3
            onMoved: v => { value = v; win.moves++ }
        }
        TestCase {
            id: tc; when: false; name: "knob"
            function ring(deg) {                       // a point on the ring, clockwise from the top
                const a = deg * Math.PI / 180
                return { x: k.width / 2 + 23 * Math.sin(a), y: 8 + 25 - 23 * Math.cos(a) }
            }
            function click(p) { mousePress(k, p.x, p.y); wait(20); mouseRelease(k, p.x, p.y); wait(400) }
            function go() {
                const out = {}
                click(ring(120))                       // far up the arc, where a click used to set ~0.94
                out.ringRight = k.value
                click(ring(-120))
                out.ringLeft = k.value
                click(ring(0))
                out.ringTop = k.value
                click({ x: k.width / 2, y: 33 })        // the middle
                out.middle = k.value
                out.movesAfterClicks = win.moves
                // A drag up 40 px from the ring's right side: a quarter of the 160 px span, from 0.08
                const p = ring(120)
                mousePress(k, p.x, p.y)
                for (let i = 1; i <= 4; i++) mouseMove(k, p.x, p.y - 10 * i)
                mouseRelease(k, p.x, p.y - 40); wait(400)
                out.dragged = k.value
                mouseDoubleClickSequence(k, k.width / 2, 33); wait(50)
                out.doubleClick = k.value
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { running: true; interval: 300; onTriggered: { try { tc.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) })); Qt.quit() } } }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class KnobClick(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "kit").symlink_to(QUICKSHELL / "kit")
            (Path(tmp) / "Theme.qml").symlink_to(QUICKSHELL / "Theme.qml")
            shutil.copy(HERE / "Knob.qml", tmp)
            (Path(tmp) / "shell.qml").write_text(RUNNER, encoding="utf-8")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            run = subprocess.run(["qs", "-p", str(Path(tmp) / "shell.qml")], env=env, capture_output=True,
                                 text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("Quickshell gave no result:\n" + log)
        cls.r = json.loads(found.group(1))
        if "error" in cls.r:
            raise AssertionError(cls.r["error"])

    def test_a_click_on_the_ring_changes_nothing(self):
        for where in ("ringRight", "ringLeft", "ringTop", "middle"):
            self.assertAlmostEqual(self.r[where], 0.08, places=6, msg=where)
        self.assertEqual(self.r["movesAfterClicks"], 0)

    def test_a_drag_still_turns_it_from_where_it_was(self):
        self.assertAlmostEqual(self.r["dragged"], 0.08 + 40 / 160, places=3)

    def test_a_double_click_resets(self):
        self.assertAlmostEqual(self.r["doubleClick"], 0.3, places=6)


if __name__ == "__main__":
    unittest.main()
