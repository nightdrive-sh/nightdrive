#!/usr/bin/env python3
"""A sidebar whose rows don't fit scrolls under its title (AppSidebar, #5040): the wheel goes to the last row, the title
and the foot stay, the picked row comes into sight, and the rows made again (a model read again) don't take the sidebar
back from where it was scrolled. One that fits is laid out as it would be without scrolling, a list of its own (ownList)
keeps the sidebar's height, and a drag with the mouse is the row's. In a Quickshell window, offscreen.
Run it with `.github/ci/check.py --test config/quickshell/kit/sidebarscroll_test.py`."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
DESKTOP = HERE.parent

RUNNER = """
import QtQuick
import QtQuick.Layouts
import QtTest
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 700; implicitHeight: 400
        AppLook { id: look }
        property int picked: 0
        property var names: Array.from({ length: 20 }, (_, i) => "Row " + i)
        property real dragged: 0
        RowLayout {
            anchors.fill: parent; spacing: 0
            AppSidebar {
                id: side; c: look; title: "Tasks"; Layout.preferredWidth: 200
                Repeater {
                    id: rows; model: win.names
                    AppNavRow {
                        required property var modelData
                        required property int index
                        c: look; label: modelData; selected: index === win.picked
                        DragHandler { target: null; xAxis.enabled: false; onCentroidChanged: if (active) win.dragged = centroid.scenePosition.y }
                    }
                }
                Item { Layout.fillHeight: true }
                foot: Rectangle { id: foot; Layout.fillWidth: true; implicitHeight: 30 }
            }
            AppSidebar {
                id: fits; c: look; title: "Mail"; Layout.preferredWidth: 200
                AppNavRow { id: one; c: look; label: "One"; selected: true }
                Item { Layout.fillHeight: true }
                AppNavRow { id: last; c: look; label: "Last" }
            }
            AppSidebar {
                id: owner; c: look; title: "Story"; Layout.preferredWidth: 200; ownList: true
                ListView { id: own; Layout.fillWidth: true; Layout.fillHeight: true; model: 50; delegate: Item { height: 30 } }
            }
        }
        TestCase {
            id: tc; when: false; name: "sidebar"
            function topOf(item) { return item.mapToItem(side, 0, 0).y }
            function inSight(i) { const r = rows.itemAt(i); return topOf(r) >= side.contentTop - 0.5 && topOf(r) + r.height <= topOf(foot) + 0.5 }
            function pick(i) { win.picked = i; wait(50); return inSight(i) }
            function go() {
                const out = {}
                out.overflows = [side.overflows, fits.overflows, owner.overflows]
                out.startTop = topOf(rows.itemAt(0)) === side.contentTop
                out.foot = side.height - topOf(foot) - foot.height
                out.lastBottom = fits.height - last.mapToItem(fits, 0, 0).y - last.height
                out.ownHeight = owner.height - owner.contentTop - owner.bottomMargin - own.height
                for (let i = 0; i < 40; i++) { mouseWheel(side, 100, 200, 0, -120); wait(10) }
                wait(400)
                out.wheelLast = inSight(19)
                out.wheelFirst = inSight(0)
                out.footStays = side.height - topOf(foot) - foot.height === out.foot
                win.names = win.names.slice()               // the rows made again, the same one picked
                wait(100)
                out.keptLast = inSight(19)
                const hidden = rows.itemAt(0).mapToItem(null, 50, 10)
                out.hiddenTakesDrop = side.overRows(hidden)
                out.shownTakesDrop = side.overRows(rows.itemAt(19).mapToItem(null, 50, 10))
                const over = side.clampToRows(Qt.point(50, 2)), under = side.clampToRows(Qt.point(50, 399))
                out.clamped = side.overRows(Qt.point(50, over.y + 1)) && side.overRows(Qt.point(50, under.y - 1))
                              && over.y === side.contentTop && under.y === topOf(foot)
                out.first = pick(1) && pick(0)
                out.down = [8, 9, 10, 15].every(pick)
                out.end = pick(19)
                out.up = [12, 5].every(pick)
                const at = topOf(rows.itemAt(5)), r = rows.itemAt(5)
                mousePress(r, 50, 10); for (let d = 5; d <= 60; d += 5) { mouseMove(r, 50, 10 + d); wait(5) } mouseRelease(r, 50, 70)
                out.drag = win.dragged > 0 && topOf(rows.itemAt(5)) === at
                win.names = win.names.concat(["New"]); win.picked = 20; wait(100)
                out.newRow = inSight(20)
                win.names = win.names.slice(0, 3); win.picked = 0; wait(100)
                out.shrunk = !side.overflows && topOf(rows.itemAt(0)) === side.contentTop
                win.names = Array.from({ length: 20 }, (_, i) => "Doc " + i); win.picked = 19
                win.names = win.names.slice(); wait(100)
                out.grown = inSight(19)                     // Text's files opened at once: it overflows only now
                // A lower window (a taller foot here): the picked row follows if it was in sight, not if scrolled away
                win.names = win.names.slice(0, 6); win.picked = 5; wait(100)
                const fit = !side.overflows
                foot.implicitHeight = 200; wait(100)
                out.lower = fit && side.overflows && inSight(5)
                for (let i = 0; i < 10; i++) { mouseWheel(side, 100, 100, 0, 120); wait(10) }
                wait(400)
                foot.implicitHeight = 220; wait(100)
                out.leftAway = !inSight(5) && topOf(rows.itemAt(0)) === side.contentTop
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { running: true; interval: 300; onTriggered: { try { tc.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) })); Qt.quit() } } }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class SidebarScroll(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            for name, to in (("kit", HERE), ("Theme.qml", DESKTOP / "Theme.qml"), ("Icons.qml", DESKTOP / "Icons.qml"),
                             ("TouchScroll.qml", DESKTOP / "TouchScroll.qml")):
                (Path(tmp) / name).symlink_to(to)
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=40)
        cls.log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", cls.log)
        if not found:
            raise AssertionError("Quickshell gave no result:\n" + cls.log)
        cls.r = json.loads(found.group(1))
        if "error" in cls.r:
            raise AssertionError(cls.r["error"])

    def yes(self, *keys):
        self.assertEqual({k: self.r[k] for k in keys}, {k: True for k in keys})

    def test_only_rows_that_do_not_fit_scroll(self):
        self.assertEqual(self.r["overflows"], [True, False, False])
        self.yes("startTop")

    def test_one_that_fits_is_laid_out_as_before(self):
        self.assertEqual(self.r["lastBottom"], 18)      # the sidebar's bottomMargin
        self.assertEqual(self.r["ownHeight"], 0)

    def test_the_wheel_reaches_the_last_row_and_the_foot_stays(self):
        self.yes("wheelLast", "footStays")
        self.assertFalse(self.r["wheelFirst"])
        self.assertEqual(self.r["foot"], 18)

    def test_rows_made_again_do_not_scroll_it_back(self):
        self.yes("keptLast")

    def test_the_picked_row_comes_into_sight(self):
        self.yes("first", "down", "end", "up", "newRow", "shrunk", "grown")

    def test_a_row_out_of_sight_takes_no_drop(self):
        self.assertFalse(self.r["hiddenTakesDrop"])
        self.yes("shownTakesDrop", "clamped")

    def test_a_lower_window_keeps_the_picked_row_in_sight(self):
        self.yes("lower", "leftAway")

    def test_every_drop_on_a_row_asks_if_it_shows(self):
        for app, file in (("mail", "FolderSidebar"), ("tasks", "Sidebar"), ("notes", "NavSidebar")):
            text = (HERE.parents[2] / f"plugins/{app}/app/{file}.qml").read_text(encoding="utf-8")
            self.assertRegex(text, r"function dropAt\([^)]*\) \{\n[^\n]*!overRows\(", app)

    def test_a_mouse_drag_is_the_rows(self):
        self.yes("drag")

    def test_no_warnings(self):
        self.assertNotRegex(self.log, r"binding loop|TypeError|ReferenceError|polish\(\) loop")


if __name__ == "__main__":
    unittest.main()
