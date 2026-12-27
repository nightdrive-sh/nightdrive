#!/usr/bin/env python3
"""The kit's AppMenu stays where it opened (#6122): `.github/ci/check.py --test config/quickshell/kit/menuplace_test.py`.

A list whose model is a JS array makes its rows anew when the array changes, and the row a menu was opened on goes with
them: the menu then jumped from Tasks' sidebar to the middle of the window. The card's place is looked at before and
after, in Quickshell offscreen."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUICKSHELL = HERE.parent

SHELL = r'''
import QtQuick
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 900; implicitHeight: 600
        property var names: ["a", "b", "c"]
        property var log: ({})
        AppLook { id: look }
        Column {
            y: 40
            Repeater { id: rep; model: w.names; delegate: Item { required property var modelData; width: 200; height: 30 } }
        }
        Item { id: button; x: 500; y: 100; width: 80; height: 30 }
        AppMenu { id: menu; c: look; search: false; onClosed: w.log.closed = (w.log.closed || 0) + 1 }
        // Another row: a model that compares equal to the last keeps its rows
        function anew() { names = names.concat("x") }
        function at() { return menu.shown ? [menu.cardX, menu.cardY] : null }
        readonly property var items: [{ text: "One" }, { text: "Two" }]
        property var held: null
        // Each with a moment after it, as a row given up is deleted once the event is over
        property var steps: [
            () => menu.open(rep.itemAt(1), items),
            () => { log.opened = at(); anew() },
            () => { log.anew = at(); menu.place() },
            // Another list in its place, as Tasks' Due menu's Repeat…: at the same row, gone by now
            () => { log.placed = at(); menu.close(); menu.open(menu.anchorItem, items) },
            () => { log.again = at(); menu.close() },
            // Its rows read first, the anchor gone before the answer
            () => { held = menu.hold(rep.itemAt(1)); anew() },
            () => menu.open(held, items),
            () => { log.held = at(); menu.close() },
            // An anchor still there is followed when asked (Contacts' card), and at the pointer has no height
            () => menu.open(button, items),
            () => { log.button = at(); button.x = 400; menu.place() },
            () => { log.followed = at(); menu.close(); menu.openAt(button, Qt.point(10, 10), items) },
            () => { log.pointer = at(); menu.place() },
            () => { log.pointerStill = at(); menu.close(); menu.open(null, items) },
            () => { log.none = at(); log.closed = 0; menu.gone = true },
            () => { log.gone = [at(), log.closed]; menu.open(button, items) },
            () => { log.goneStill = at() }
        ]
        property int n: 0
        Timer {
            running: true; repeat: true; interval: 120
            onTriggered: {
                if (w.n < w.steps.length) { w.steps[w.n++](); return }
                stop(); console.warn("RESULT " + JSON.stringify(w.log)); Qt.quit()
            }
        }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class MenuPlace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            (app / "kit").symlink_to(HERE)
            for name in ("Theme.qml", "Icons.qml", "TouchScroll.qml"):
                (app / name).symlink_to(QUICKSHELL / name)
            (app / "shell.qml").write_text(SHELL)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
        cls.log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", cls.log)
        if not found:
            raise AssertionError("AppMenu didn't run:\n" + cls.log)
        cls.r = json.loads(found.group(1))

    def test_it_stays_when_its_row_is_made_anew(self):
        # Under the second row, 24 px in
        self.assertEqual(self.r["opened"], [24, 102])
        self.assertEqual([self.r["anew"], self.r["placed"], self.r["again"]], [[24, 102]] * 3, self.log[-1500:])

    def test_a_place_held_while_the_rows_are_read(self):
        self.assertEqual(self.r.get("held"), [24, 102], self.log[-1500:])

    def test_an_anchor_still_there_is_followed(self):
        self.assertEqual([self.r["button"], self.r["followed"]], [[524, 132], [424, 132]])

    def test_at_the_pointer_and_with_no_anchor(self):
        self.assertEqual([self.r["pointer"], self.r["pointerStill"]], [[410, 112]] * 2)
        self.assertEqual(self.r["none"], [280, 200])        # the window's middle, a third down

    def test_it_closes_when_what_it_is_on_is_gone(self):
        self.assertEqual([self.r["gone"], self.r["goneStill"]], [[None, 1], None])


if __name__ == "__main__":
    unittest.main()
