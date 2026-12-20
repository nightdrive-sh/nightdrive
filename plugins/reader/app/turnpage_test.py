#!/usr/bin/env python3
"""A page turn stays smooth in a big window (#5535): the pages the turn brings into the list's buffer are made once it
rests, not in the middle of its motion, and a page in sight is never empty; animations go by the clock.

TurnPage.qml is put in a horizontal ListView set up as Front.qml's and Pages.qml's (a page at a time, a page either
side kept), offscreen in a copy of the app, and turned: once a page on, then three at once, as a held key does. Each
page says when it is made, and every move of the list checks that each page in sight is there.
Measured in a test window at the user's size: dev/turnframes.py."""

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
FloatingWindow {
    id: win
    implicitWidth: 800; implicitHeight: 300
    property bool turning: false
    ListView {
        id: list
        anchors.fill: parent
        orientation: ListView.Horizontal
        snapMode: ListView.SnapOneItem
        highlightRangeMode: ListView.StrictlyEnforceRange
        highlightMoveDuration: 320
        boundsBehavior: Flickable.StopAtBounds
        spacing: 40
        clip: true
        model: 10
        cacheBuffer: width
        delegate: TurnPage {
            id: tp
            listView: list
            width: list.width; height: list.height
            sourceComponent: Item {
                Component.onCompleted: console.warn("MADE " + tp.index + " " + (win.turning && !(list.currentItem && Math.abs(list.contentX - list.currentItem.x) < 1) ? "moving" : "resting"))
            }
        }
        onContentXChanged: {
            Qt.callLater(win.check)
            if (win.turning && currentItem && Math.abs(contentX - currentItem.x) < 1) {
                win.turning = false
                console.warn("REST " + currentIndex)
                next.start()
            }
        }
    }
    // Each page where the list really put it (not where TurnPage reckons it is) and in the viewport: there
    function check() {
        for (const it of list.contentItem.children)
            if (it.listView !== undefined && it.x < list.contentX + list.width && it.x + it.width > list.contentX
                    && it.status !== Loader.Ready)
                console.warn("EMPTY " + it.index + " in sight at " + Math.round(list.contentX))
    }
    // On a page, three at once, then a wider window (which moves the list's origin) and three more
    property var steps: [1, 4, "wider", 7]
    function turn() {
        const to = steps.shift()
        if (to === undefined) { console.warn("DONE"); Qt.quit(); return }
        if (to === "wider") { list.anchors.fill = undefined; list.width = 1100; list.height = 300; next.start(); return }
        turning = true
        console.warn("TURN " + to + " from origin " + list.originX)
        list.currentIndex = to
    }
    Timer { id: next; interval: 600; onTriggered: win.turn() }
    Timer { running: true; interval: 600; onTriggered: win.turn() }
}
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class TurnPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "app"
            shutil.copytree(HERE, app, ignore=shutil.ignore_patterns("*_test.py", "__pycache__", "*.md", "fonts"))
            (app / "shell.qml").write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
            cls.log = run.stdout + run.stderr
        if "DONE" not in cls.log:
            raise AssertionError("the turns didn't run:\n" + cls.log)
        cls.events = re.findall(r"(MADE \d+ \w+|EMPTY .*|TURN \d+|REST \d+)", cls.log)
        cls.wider = re.search(r"TURN 7 from origin (\S+)", cls.log).group(1)

    def made(self, page):
        return [e for e in self.events if e.startswith("MADE %d " % page)]

    def test_the_page_turned_to_was_made_before_the_turn(self):
        self.assertEqual(self.made(1), ["MADE 1 resting"], self.events)
        self.assertLess(self.events.index("MADE 1 resting"), self.events.index("TURN 1"))

    def test_the_page_the_turn_brings_into_the_buffer_waits_for_its_rest(self):
        # Page 2 comes into the buffer as page 1 slides in: made after the turn rests, not in its frames
        self.assertEqual(self.made(2), ["MADE 2 resting"], self.events)
        self.assertGreater(self.events.index("MADE 2 resting"), self.events.index("TURN 1"))

    def test_a_page_in_sight_is_never_empty(self):
        # Three pages on at once: 3 and 4 pass in sight before the buffer had them, so they are made at once
        self.assertEqual([e for e in self.events if e.startswith("EMPTY")], [], self.events)
        self.assertIn("MADE 3 moving", self.events)

    def test_after_a_new_width_too(self):
        # On page 4 the list keeps that page where it was and lays the others out around it (its origin moves): pages
        # 5 and 6 pass in sight on the way to 7, made in time
        self.assertIn("TURN 7", self.events)
        self.assertNotEqual(self.wider, "0", "the new width left the list's origin where it was: nothing is tested")
        self.assertIn("MADE 6 moving", self.events)

    def test_animations_go_by_the_clock(self):
        # Reader's own window: the first frames after a rest come at once, and a step a frame made the turn jump
        first = (HERE / "shell.qml").read_text().splitlines()[0]
        self.assertEqual(first, "//@ pragma Env QSG_USE_SIMPLE_ANIMATION_DRIVER=1")


if __name__ == "__main__":
    unittest.main()
