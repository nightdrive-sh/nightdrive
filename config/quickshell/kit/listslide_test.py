#!/usr/bin/env python3
"""A row moved with the keys slides into its place (ListSlide, #5162): the moved row and the one it passes start where
they were and go to zero, the moved one drawn over; a new move finishes the running one at once; rows replaced mid-slide
(a read) don't hold the next move back; the rows of a Column (a Repeater's) slide too, with play() after the change. In a
Quickshell window, offscreen. And each list that moves rows with the keys has one.
Run it with `.github/ci/check.py --test config/quickshell/kit/listslide_test.py`."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]

# Rows 30 px high: b moved below a goes from y 0 to 30, a from 30 to 0
RUNNER = """
import QtQuick
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 300; implicitHeight: 300
        property var rows: ["b", "a", "c", "d"]
        ListView {
            id: list; anchors.fill: parent; model: win.rows
            delegate: Rectangle { required property var modelData; property string task: modelData; width: 300; height: 30 }
        }
        Column {
            id: col; y: 200
            Repeater { id: rep; model: ["x", "y", "z"]; delegate: Item { required property var modelData; property string task: modelData; width: 10; height: 20 } }
        }
        // A delegate with a heading over its row on the first one only, as Home's rooms and Tasks' projects
        Column {
            id: heads; y: 260
            Repeater {
                id: headRep; model: ["a", "b"]
                delegate: Column {
                    required property var modelData; required property int index; property string task: modelData
                    readonly property Item row: rowItem
                    Item { width: 10; height: 10; visible: index === 0 }
                    Item { id: rowItem; width: 10; height: 20 }
                }
            }
        }
        ListSlide { id: headSlide; rows: heads; key: it => it.task || undefined; part: it => it.row || it }
        ListSlide { id: slide; rows: list.contentItem; layout: () => list.forceLayout(); key: it => it.task || undefined }
        ListSlide { id: colSlide; rows: col; key: it => it.task || undefined }
        function at(parent) {
            const o = {}
            for (const k of parent.children) if (k.task) o[k.task] = { y: k.y, off: k.transform.length ? k.transform[0].y : 0, z: k.z }
            return o
        }
        function go() {
            const out = {}
            slide.move("b", () => { win.rows = ["a", "b", "c", "d"] })
            out.started = at(list.contentItem); out.sliding = slide.sliding
            slide.move("b", () => { win.rows = ["a", "c", "b", "d"] })
            out.again = at(list.contentItem)
            win.rows = win.rows.slice()                         // a read replaces the rows mid-slide
            slide.move("b", () => { win.rows = ["a", "b", "c", "d"] })
            out.afterRead = at(list.contentItem)
            colSlide.remember("z"); rep.model = ["z", "x", "y"]; colSlide.play()
            out.column = at(col)
            headSlide.remember("a"); headRep.model = ["b", "a"]; headSlide.play()
            out.heads = {}
            for (const k of heads.children) if (k.task) out.heads[k.task] = { off: k.row.transform.length ? k.row.transform[0].y : 0, own: k.transform.length }
            slide.enabled = false
            slide.move("b", () => { win.rows = ["b", "a", "c", "d"] })
            out.off = at(list.contentItem)
            slide.enabled = true
            later.start()
            return out
        }
        property var out: ({})
        // Until the slide is over (a loaded machine draws late), at most 3 s
        property int waited: 0
        Timer { id: later; interval: 100; repeat: true; onTriggered: { if (slide.sliding && ++win.waited < 30) return; stop(); win.out.ended = win.at(list.contentItem); win.out.endSliding = slide.sliding; console.warn("RESULT " + JSON.stringify(win.out)); Qt.quit() } }
        Timer { running: true; interval: 300; onTriggered: { try { win.out = win.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) })); Qt.quit() } } }
    }
}
"""

# Each place a row moves with the keys, and what in its file says it slides
MOVING = {
    "plugins/tasks/app/Reorder.qml": "slide.move(",          # the task list's ⌥↑ ⌥↓
    "plugins/tasks/app/ProjectPins.qml": "slide.remember(",  # the sidebar's projects
    "plugins/tasks/app/AskEdit.qml": "slide.move(",          # Ask's questions
    "plugins/story/app/shell.qml": "slide.remember(",        # Story's tree
    "plugins/home/app/PageEdits.qml": "roomSlide.remember(",  # Home's rooms
    "config/quickshell/Launcher.qml": "slide.moveSoon(",     # Settings' orders (Ctrl+↑ ↓)
}


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Slide(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "kit").symlink_to(HERE)
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("Quickshell gave no result:\n" + log)
        cls.r = json.loads(found.group(1))
        if "error" in cls.r:
            raise AssertionError(cls.r["error"])

    def test_both_start_where_they_were(self):
        s = self.r["started"]
        self.assertEqual((s["b"]["y"], s["b"]["off"]), (30, -30))
        self.assertEqual((s["a"]["y"], s["a"]["off"]), (0, 30))
        self.assertEqual(s["c"]["off"], 0)
        self.assertTrue(self.r["sliding"])

    def test_the_moved_one_is_drawn_over(self):
        s = self.r["started"]
        self.assertGreater(s["b"]["z"], s["a"]["z"])

    def test_a_new_move_finishes_the_last_at_once(self):
        # From its laid-out place (30), not from where it was drawn mid-slide
        a = self.r["again"]
        self.assertEqual((a["b"]["y"], a["b"]["off"]), (60, -30))
        self.assertEqual((a["c"]["y"], a["c"]["off"]), (30, 30))
        self.assertEqual(a["a"]["off"], 0)

    def test_rows_replaced_mid_slide_dont_stop_the_next(self):
        a = self.r["afterRead"]
        self.assertEqual((a["b"]["y"], a["b"]["off"]), (30, 30))

    def test_a_column_slides_after_play(self):
        c = self.r["column"]
        self.assertEqual((c["z"]["y"], c["z"]["off"]), (0, 40))
        self.assertEqual((c["x"]["y"], c["x"]["off"]), (20, -20))

    def test_a_heading_stays_where_it_is(self):
        # a's row went from 10 to 30, b's from 30 to 10; the rows slide, not the entries with the heading
        h = self.r["heads"]
        self.assertEqual((h["a"]["off"], h["b"]["off"]), (-20, 20))
        self.assertEqual((h["a"]["own"], h["b"]["own"]), (0, 0))

    def test_off_jumps(self):
        self.assertTrue(all(v["off"] == 0 for v in self.r["off"].values()))

    def test_ends_at_zero(self):
        self.assertFalse(self.r["endSliding"])
        self.assertTrue(all(v["off"] == 0 for v in self.r["ended"].values()))
        self.assertEqual(len({v["z"] for v in self.r["ended"].values()}), 1)


class EveryKeyMove(unittest.TestCase):
    def test_slides(self):
        missing = [p for p, mark in MOVING.items() if mark not in (ROOT / p).read_text(encoding="utf-8")]
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
