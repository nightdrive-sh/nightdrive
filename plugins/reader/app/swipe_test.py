#!/usr/bin/env python3
"""Reader's two-finger page swipe (#5652): a short quick flick turns the page, a slow short one doesn't, a long one
does at any speed, and a vertical scroll with some sideways drift never does; the page follows the fingers meanwhile
and springs back when it doesn't turn. And every wheel event reaches PageSwipe, clicks still reach the page, and a
page set while it springs back stays: a WheelHandler at rest wasn't given an event off its orientation (the old,
vertical one no purely sideways swipe), which went to the ListView's own scrolling, so a swipe turned the page only
past half its width.

The kit's Swipe.js and PageSwipe.qml run in Quickshell (offscreen) in a horizontal ListView as Pages.qml's; the touchpad's events
are fed to PageSwipe.feed and lift with their times (a test can't send pixelDelta), the wheel's are sent with QtTest's
mouseWheel. The results come back as JSON."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

RUNNER = """
import QtQuick
import QtTest
import Quickshell
import "kit/Swipe.js" as S
ShellRoot {
    id: root
    property var out: ({})
    property int taps: 0
    FloatingWindow {
        implicitWidth: 400; implicitHeight: 300
        ListView {
            id: list
            anchors.fill: parent
            orientation: ListView.Horizontal
            snapMode: ListView.SnapOneItem
            highlightRangeMode: ListView.StrictlyEnforceRange
            highlightMoveDuration: 0
            boundsBehavior: Flickable.StopAtBounds
            model: 10
            delegate: Rectangle { width: list.width; height: list.height; color: index % 2 ? "red" : "blue"
                                  TapHandler { onTapped: root.taps++ } }
            PageSwipe {
                id: sw
                listView: list
                onTurn: d => list.currentIndex = Math.max(0, Math.min(list.count - 1, list.currentIndex + d))
            }
        }
    }
    TestCase { id: tc; name: "swipe"; when: false }

    // A gesture: `n` events `every` ms apart, each the fingers' (px, py); the lift `liftAfter` ms after the last.
    // Gives where the page was at its last event (its offset from the page) and the page after the lift.
    property double clock: 1000
    function gesture(n, every, px, py, liftAfter) {
        const from = list.currentIndex, rest = list.currentItem.x
        for (let i = 0; i < n; i++) { clock += every; sw.feed(clock, px, py) }
        const followed = list.contentX - rest
        clock += liftAfter
        sw.lift(clock)
        const r = { from: from, to: list.currentIndex, followed: followed, springing: sw.spring.running }
        sw.spring.complete()
        r.restedAt = list.contentX - list.currentItem.x
        clock += 1000
        return r
    }

    Timer {
        running: true; interval: 200
        onTriggered: {
            const out = root.out
            out.t = S.TUNING
            out.lock = [S.lock(3, 2), S.lock(20, 5), S.lock(14, 10), S.lock(-30, 2), S.lock(5, 40)]
            out.decide = [S.decide(-64, 0), S.decide(64, 0), S.decide(-30, 0), S.decide(-30, -800), S.decide(-30, 800),
                          S.decide(-10, -2000)]
            out.speedRested = S.speedAt([[0, 10], [10, 10]], 200)
            out.speedLift = S.speedAt([[0, 10], [10, 10], [20, 10]], 25)
            out.follow = [S.follow(30, 400, true, true), S.follow(300, 400, true, true), S.follow(-30, 400, false, true),
                          S.follow(-300, 400, false, true)]

            // Fingers to the left: the next page. 8 px every 10 ms, four times (26 content px at ~730 px/s)
            out.quickShort = root.gesture(4, 10, -8, 0, 5)
            // The same distance slowly: 4 px every 40 ms, eight times (~80 px/s)
            out.slowShort = root.gesture(8, 40, -4, 0, 5)
            // Slowly but far: 25 times (80 px), the fingers resting before they lift
            out.slowLong = root.gesture(25, 40, -4, 0, 200)
            // Back, quickly
            out.quickBack = root.gesture(4, 10, 8, 0, 5)
            // A quick vertical scroll drifting sideways: 10 px down and 4 px to the left an event
            out.vertical = root.gesture(10, 10, -4, 10, 5)
            // Before the first page: nothing that way, so the page only gives a little
            list.currentIndex = 0
            out.atStart = root.gesture(30, 10, 8, 0, 5)

            // The wheel, as the window gets it: sideways and down a notch each turn a page, the ListView not moving
            list.currentIndex = 3
            tc.mouseWheel(list, 200, 150, 0, -120)
            out.wheelDown = list.currentIndex
            sw.cool.stop()
            tc.mouseWheel(list, 200, 150, -120, 0)
            out.wheelSideways = list.currentIndex
            // A click goes through to the page under it
            tc.mouseClick(list, 200, 150)
            out.taps = root.taps
            // A page set while a swipe that didn't turn springs back stays (a key's turn, a book's part put in place)
            for (let i = 0; i < 8; i++) { root.clock += 40; sw.feed(root.clock, -4, 0) }
            sw.lift(root.clock + 5)
            out.springing = sw.spring.running
            list.currentIndex = 8
            settle.start()
        }
    }
    // The ListView puts the page in place on its next layout; a wheel that went to the ListView would have moved it
    Timer {
        id: settle; interval: 300
        onTriggered: {
            root.out.wheelRest = list.contentX - list.currentItem.x
            root.out.afterSpring = list.currentIndex
            console.warn("RESULT " + JSON.stringify(root.out))
            Qt.quit()
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class SwipeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("PageSwipe.qml", "kit"):
                (Path(tmp) / name).symlink_to(HERE / name)
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        line = next((l for l in (run.stdout + run.stderr).splitlines() if "RESULT " in l), None)
        if line is None:
            raise AssertionError("Quickshell gave no result:\n" + run.stdout + run.stderr)
        cls.r = json.loads(line.split("RESULT ", 1)[1])
        cls.t = cls.r["t"]

    def test_direction_is_decided_by_the_first_pixels(self):
        self.assertEqual(self.r["lock"], ["", "x", "y", "x", "y"])

    def test_rule(self):
        # Far enough either way, a quick flick the way it moved, not a slow one, not a flick back, not a tiny one
        self.assertEqual(self.r["decide"], [1, -1, 0, 1, 0, 0])

    def test_lift_speed(self):
        self.assertEqual(self.r["speedRested"], 0)
        self.assertAlmostEqual(self.r["speedLift"], 30 / 25 * 1000)

    def test_follow(self):
        self.assertEqual(self.r["follow"][:2], [30, 400 * self.t["followMax"]])
        self.assertAlmostEqual(self.r["follow"][2], -30 * self.t["rubber"])
        self.assertEqual(self.r["follow"][3], -self.t["rubberMax"])

    def test_a_short_quick_flick_turns(self):
        g = self.r["quickShort"]
        self.assertEqual(g["to"], g["from"] + 1)
        self.assertAlmostEqual(g["followed"], 4 * 8 * 0.8, places=3)    # the page went with the fingers
        self.assertEqual(g["restedAt"], 0)

    def test_a_slow_short_swipe_does_not_turn_and_springs_back(self):
        g = self.r["slowShort"]
        self.assertEqual(g["to"], g["from"])
        self.assertGreater(g["followed"], 20)
        self.assertTrue(g["springing"])
        self.assertEqual(g["restedAt"], 0)

    def test_a_long_slow_swipe_turns(self):
        g = self.r["slowLong"]
        self.assertEqual(g["to"], g["from"] + 1)
        self.assertAlmostEqual(g["followed"], 80, places=3)

    def test_a_quick_flick_back_turns_back(self):
        g = self.r["quickBack"]
        self.assertEqual(g["to"], g["from"] - 1)
        self.assertLess(g["followed"], 0)

    def test_a_vertical_scroll_with_drift_does_not_turn_or_move(self):
        g = self.r["vertical"]
        self.assertEqual(g["to"], g["from"])
        self.assertEqual(g["followed"], 0)

    def test_before_the_first_page_it_only_gives(self):
        g = self.r["atStart"]
        self.assertEqual((g["from"], g["to"]), (0, 0))
        self.assertEqual(g["followed"], -self.t["rubberMax"])
        self.assertEqual(g["restedAt"], 0)

    def test_the_wheel_reaches_it_and_turns_a_page_a_notch(self):
        # Down first, from rest: a horizontal WheelHandler wasn't given it
        self.assertEqual(self.r["wheelDown"], 4)
        self.assertEqual(self.r["wheelSideways"], 5)

    def test_clicks_reach_the_page(self):
        self.assertEqual(self.r["taps"], 1)

    def test_a_page_set_while_springing_back_stays(self):
        self.assertTrue(self.r["springing"])
        self.assertEqual(self.r["afterSpring"], 8)
        self.assertEqual(self.r["wheelRest"], 0)


if __name__ == "__main__":
    unittest.main()
