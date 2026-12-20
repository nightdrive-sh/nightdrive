#!/usr/bin/env python3
"""The synth's Wave and Shift selector (#5377, StepDial.qml): a click on a wave picks it, a click in the middle
changes nothing, a wheel's notch is one step (a touchpad's small deltas add up to one), a drag steps every 22 px from
where it began, a double click away from the waves puts it back to its reset, and the step stays within its ends.
Real mouse events (QtTest) in a Quickshell window, offscreen.

    .github/ci/check.py --test plugins/studio/app/step_dial_test.py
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
        property var picks: []
        StepDial {
            id: d; c: look; label: "Shift"; width: 64
            icons: ["none", "sine", "triangle", "saw", "square"]; step: 0; reset: 0
            onPicked: i => { step = i; win.picks.push(i) }
        }
        TestCase {
            id: tc; when: false; name: "dial"
            function at(i) { const a = d.angleOf(i); return { x: d.cx + d.ring * Math.sin(a), y: d.cy - d.ring * Math.cos(a) } }
            function click(p) { mousePress(d, p.x, p.y); wait(20); mouseRelease(d, p.x, p.y); wait(350) }
            function go() {
                const out = {}
                click(at(3)); out.clickSaw = d.step
                click(at(1)); out.clickSine = d.step
                click({ x: d.cx, y: d.cy }); out.clickMiddle = d.step
                mouseWheel(d, d.cx, d.cy, 0, 120); out.wheelUp = d.step
                mouseWheel(d, d.cx, d.cy, 0, -120); mouseWheel(d, d.cx, d.cy, 0, -120); out.wheelDown = d.step
                for (let i = 0; i < 3; i++) mouseWheel(d, d.cx, d.cy, 0, 30)
                out.touchpadThree = d.step
                mouseWheel(d, d.cx, d.cy, 0, 30); out.touchpadFour = d.step
                // A drag up 44 px from the middle: two steps from where it began
                const s0 = d.step
                mousePress(d, d.cx, d.cy)
                for (let i = 1; i <= 4; i++) mouseMove(d, d.cx, d.cy - 11 * i)
                mouseRelease(d, d.cx, d.cy - 44); wait(350)
                out.dragFrom = s0; out.dragged = d.step
                mouseDoubleClickSequence(d, d.cx, d.cy); wait(50)
                out.doubleClick = d.step
                for (let i = 0; i < 8; i++) mouseWheel(d, d.cx, d.cy, 0, -120)
                out.bottom = d.step
                d.turn(500, false); out.top = d.step
                // A value between two waves: the lit one clicked snaps it (picked again), a whole one clicked doesn't
                d.step = 2; d.exact = false
                const n0 = win.picks.length
                click(at(2)); out.snapInexact = win.picks.length - n0
                d.exact = true
                click(at(2)); out.snapExact = win.picks.length - n0
                out.picks = win.picks
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { running: true; interval: 300; onTriggered: { try { tc.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) })); Qt.quit() } } }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class StepDial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "kit").symlink_to(QUICKSHELL / "kit")
            (Path(tmp) / "Theme.qml").symlink_to(QUICKSHELL / "Theme.qml")
            for f in ("StepDial.qml", "WaveIcon.qml"):
                shutil.copy(HERE / f, tmp)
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

    def test_a_click_on_a_wave_picks_it(self):
        self.assertEqual(self.r["clickSaw"], 3)
        self.assertEqual(self.r["clickSine"], 1)
        self.assertEqual(self.r["clickMiddle"], 1)

    def test_the_wheel_steps(self):
        self.assertEqual(self.r["wheelUp"], 2)
        self.assertEqual(self.r["wheelDown"], 0)
        self.assertEqual(self.r["touchpadThree"], 0)
        self.assertEqual(self.r["touchpadFour"], 1)

    def test_a_drag_steps_and_a_double_click_resets(self):
        self.assertEqual(self.r["dragged"], self.r["dragFrom"] + 2)
        self.assertEqual(self.r["doubleClick"], 0)

    def test_the_lit_step_snaps_a_blend(self):
        self.assertEqual(self.r["snapInexact"], 1)
        self.assertEqual(self.r["snapExact"], 1)

    def test_it_stays_within_its_ends(self):
        self.assertEqual(self.r["bottom"], 0)
        self.assertEqual(self.r["top"], 4)


if __name__ == "__main__":
    unittest.main()
