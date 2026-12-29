#!/usr/bin/env python3
"""Two fingers sideways go back and forward (#6210, AppSwipeNav in AppMouseNav): left is back and right is forward, one
step a swipe, far or fast enough; a vertical scroll, drifting or not, never does; no arrow and no step where there is
nothing to go to; a view that scrolls sideways, an item with ownsSwipe and a menu or panel over the window keep the
swipe; a mouse's wheel does nothing and reaches the list under it, as clicks do.

Run in Quickshell offscreen: the touchpad's events are fed to feed() and lift() with their times (a test can't send a
pixelDelta), the wheel's and clicks are QtTest's. Run through `.github/ci/check.py --test …/swipenav_test.py`."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parent
QS = KIT.parent

RUNNER = """
import QtQuick
import QtTest
import Quickshell
import qs.kit
ShellRoot {
    id: root
    property var out: ({})
    property int at: 5          // the place in a history of 0…9
    property int taps: 0
    FloatingWindow {
        id: win
        implicitWidth: 600; implicitHeight: 400
        AppLook { id: look }
        Item {
            id: content
            anchors.fill: parent
            ListView {
                id: list
                anchors.fill: parent
                model: 100
                delegate: Rectangle { width: list.width; height: 40; color: "gray"; TapHandler { onTapped: root.taps++ } }
            }
            // A code block or table wider than its place, one that fits, and a part with a swipe of its own
            Flickable { x: 0; y: 0; width: 200; height: 100; contentWidth: 500; contentHeight: 100 }
            Flickable { x: 200; y: 0; width: 200; height: 100; contentWidth: 200; contentHeight: 100 }
            Item { x: 400; y: 0; width: 200; height: 100; readonly property bool ownsSwipe: true }
            Item { property var children: ({}) }        // as Files' Archive
            Item { x: 0; y: 300; width: 200; height: 100; visible: false; readonly property bool ownsSwipe: true }
            AppMouseNav {
                id: nav
                canBack: root.at > 0; canForward: root.at < 9
                onBack: root.at--
                onForward: root.at++
            }
            AppPanel { id: panel; c: look; visible: false }
        }
        AppMenu { id: menu; c: look }
    }
    TestCase { id: tc; name: "swipenav"; when: false }

    function find(item, name) {
        if (item.objectName === name) return item
        for (const k of item.children) { const f = find(k, name); if (f) return f }
        return null
    }
    property var sw: null
    property double clock: 1000
    // What was left for after the event, run now: a callLater of the same function goes with it
    function flush() { tc.wait(0) }
    // steps: [n, px, py] runs of events 10 ms apart. Gives the step made, whether the events were taken, and the arrow
    function gesture(steps, x, y, every, liftAfter) {
        const from = at
        const took = []
        for (const s of steps) for (let i = 0; i < s[0]; i++) { clock += every || 10; took.push(sw.feed(clock, s[1], s[2], x ?? 300, y ?? 200)) }
        const r = { side: find(sw, "swipeMark").side, gone: sw.gone, ready: sw.ready, way: sw.way, first: took[0], last: took[took.length - 1] }
        clock += liftAfter ?? 5
        sw.lift(clock)
        r.inside = at - from        // while Qt still hands the lift on: nothing may go yet
        flush()
        r.step = at - from
        at = 5
        clock += 1000
        return r
    }

    Timer {
        running: true; interval: 200
        onTriggered: {
            const out = root.out, g = root.gesture
            root.sw = root.find(nav, "swipeMark").parent
            out.direction = sw.direction
            out.back = g([[12, -10, 0]])
            out.forward = g([[12, 10, 0]])
            out.long = g([[80, -12, 1]])
            out.flick = g([[4, -8, 0]])
            out.slowShort = g([[8, -4, 0]], 300, 200, 40)
            out.returned = g([[12, -10, 0], [11, 10, 0]])
            out.vertical = g([[30, 0, 12]])
            out.drift = g([[30, -5, 12]])
            out.driftLater = g([[5, 0, 12], [30, -14, 2]])
            out.turnedScroll = g([[3, -8, 0], [20, -1, 12]])
            // Nothing that way
            root.at = 0; out.noBack = g([[12, -10, 0]])
            root.at = 9; out.noForward = g([[12, 10, 0]])
            // What is under the pointer has it
            out.overWide = g([[12, -10, 0]], 100, 50)
            out.overFitting = g([[12, -10, 0]], 300, 50)
            out.overOwner = g([[12, -10, 0]], 500, 50)
            out.overHidden = g([[12, -10, 0]], 100, 350)
            panel.visible = true; out.underPanel = g([[12, -10, 0]]); panel.visible = false
            menu.open(list, [{ text: "One" }]); out.underMenu = g([[12, -10, 0]]); menu.close()
            out.afterMenu = g([[12, -10, 0]])
            // Off, midway too
            for (let i = 0; i < 12; i++) sw.feed(clock += 10, -10, 0, 300, 200)
            nav.enabled = false
            sw.lift(clock + 5); root.flush()
            out.offMidway = root.at - 5
            nav.enabled = true
            nav.swipe = false; out.swipeOff = sw.enabled; nav.swipe = true
            // The wheel, up and down and sideways, and a click
            root.at = 5
            tc.mouseClick(content, 300, 200)        // before the wheel: a press on a moving list only stops it
            tc.mouseWheel(content, 300, 200, 0, -120)
            tc.mouseWheel(content, 300, 200, 480, 0)
            tc.mouseWheel(content, 300, 200, -480, 0)
            tc.mouseClick(content, 300, 200, Qt.BackButton)
            out.afterWheel = root.at
            out.taps = root.taps
            settle.start()
        }
    }
    Timer {
        id: settle; interval: 400
        onTriggered: { root.out.scrolled = list.contentY; console.warn("RESULT " + JSON.stringify(root.out)); Qt.quit() }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class SwipeNavTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "kit").symlink_to(KIT)
            for name in ("Theme.qml", "Icons.qml", "TouchScroll.qml"):
                (Path(tmp) / name).symlink_to(QS / name)
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        said = run.stdout + run.stderr
        line = next((l for l in said.splitlines() if "RESULT " in l), None)
        if line is None:
            raise AssertionError("Quickshell gave no result:\n" + said)
        cls.r = json.loads(line.split("RESULT ", 1)[1])

    def steps(self, **want):
        self.assertEqual({k: self.r[k]["step"] for k in want}, want)

    def test_left_is_back_right_is_forward(self):
        self.steps(back=-1, forward=1)
        self.assertEqual((self.r["back"]["side"], self.r["forward"]["side"]), (-1, 1))     # the arrow's edge
        self.assertTrue(self.r["back"]["ready"])
        self.assertAlmostEqual(self.r["back"]["gone"], 12 * 10 * 0.8, places=3)

    def test_the_fingers_way_as_the_desktop_scrolls(self):
        # natural_scroll = false gives fingers to the right a negative delta: the two change together
        natural = re.search(r"natural_scroll\s*=\s*(\w+)", (QS.parent / "hypr/input.lua").read_text()).group(1)
        self.assertEqual(self.r["direction"], {"false": -1, "true": 1}[natural])

    def test_one_swipe_is_one_step(self):
        self.steps(long=-1)

    def test_the_step_waits_for_the_event_to_end(self):
        # A step in the middle of the wheel's delivery destroyed items Qt had yet to give it to: Tasks crashed
        self.assertEqual([self.r[k]["inside"] for k in ("back", "forward", "flick")], [0, 0, 0])

    def test_far_or_fast_enough(self):
        self.steps(flick=-1, slowShort=0, returned=0)

    def test_a_vertical_scroll_never_goes(self):
        self.steps(vertical=0, drift=0, driftLater=0, turnedScroll=0)
        for k in ("vertical", "drift", "driftLater", "turnedScroll"):
            self.assertFalse(self.r[k]["last"], k)          # the list has its events
            self.assertEqual(self.r[k]["gone"], 0, k)       # and no arrow shows

    def test_nothing_that_way_promises_nothing(self):
        self.steps(noBack=0, noForward=0)
        for k in ("noBack", "noForward"):
            self.assertEqual((self.r[k]["way"], self.r[k]["gone"], self.r[k]["last"]), (0, 0, False), k)

    def test_what_is_under_the_pointer_has_it_first(self):
        self.steps(overWide=0, overOwner=0, overFitting=-1, overHidden=-1)

    def test_not_under_a_panel_or_a_menu(self):
        self.steps(underPanel=0, underMenu=0, afterMenu=-1)

    def test_off(self):
        self.assertEqual(self.r["offMidway"], 0)
        self.assertFalse(self.r["swipeOff"])

    def test_the_wheel_and_clicks(self):
        self.assertEqual(self.r["afterWheel"], 4)           # the back button's step alone
        self.assertEqual(self.r["taps"], 1)
        self.assertGreater(self.r["scrolled"], 0)


if __name__ == "__main__":
    unittest.main()
