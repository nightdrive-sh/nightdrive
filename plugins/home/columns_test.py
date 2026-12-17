#!/usr/bin/env python3
"""Sections moved by hand among a page's rows and columns (#5129): `.github/ci/check.py --test plugins/home/columns_test.py`.
The whole window (app/shell.qml) offscreen, with QtTest's mouse and keys (drag_test's): a section dragged by its heading
and by its handle to a column, over and under another, beside one, between rows; the same with the menu and the keys; the
arrows and h j k l across columns; a block into the column beside; ⌘Z for each.
The settings live in a throwaway home; nothing reaches Home Assistant."""

import json
import shutil
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "lib"))
import layout  # noqa: E402
import rows  # noqa: E402
from drag_test import DRIVER, run_window  # noqa: E402


def section(sid, *blocks, **more):
    return {"id": sid, "blocks": [{"id": b, "type": "light", "entity": "light." + b} for b in blocks], **more}


ROOMS = [{"id": "r", "name": "Room", "lights": [{"id": "light.a1"}], "sections": [
    section("a", "a1", "a2", title="A"), section("b", "b1"), section("c", "c1", "c2", title="C"), section("d", "d1", title="D")]}]

HELPERS = DRIVER[:DRIVER.index("        function steps() {")]
STEPS = r"""
        function said() { return Rows.shape(page.sections).map(r => r.map(c => c.map(i => page.sections[i].id.length > 2 ? "new" : page.sections[i].id).join("/")).join(" | ")).join(", ") }
        function was(want) { until(() => said() === want); wait(200); return said() }
        function view(id) { return page.placed["s:" + id] }
        function hold(item, id, x, y) {
            let p = spot(item, 0.5, 0.5)
            mousePress(parent, p.x, p.y); to(p.x + 8, p.y + 3); to(p.x + 18, p.y + 5)
            p = spot(view(id), x, y); to(p.x, p.y - 3); to(p.x, p.y)
            return blockDrag.target
        }
        function undo(want) { edits.turn(true); return was(want) }
        function steps() {
            until(() => store.loaded && page.places.length)
            win.inPage = true; keys.forceActiveFocus(); wait(300)
            out.start = said()
            // By the heading: beside another, under one, between rows
            let t = hold(view("c").face, "a", 0.97, 0.5)
            out.marks = [t.mark.width, t.mark.height > 30]
            drop(); out.beside = was("a | c, b, d")
            hold(view("d").face, "c", 0.5, 0.8); drop(); out.under = was("a | c/d, b")
            out.shown = Math.round(view("c").y) === Math.round(view("a").y) && view("d").y >= view("c").y + view("c").height && view("b").y > view("d").y + view("d").height - 1
            // By the handle of one without a heading
            const grip = named(view("a").parent, i => i.handleOf === "s:b")
            hold(grip, "c", 0.5, 0.2); drop(); out.over = was("a | b/c/d")
            out.aimless = hold(view("a").face, "a", 0.5, 0.5); drop()
            hold(view("c").face, "a", 0.5, 0.01); drop(); out.between = was("c, a | b/d")
            hold(view("c").face, "b", 0.5, 0.2); keyClick(Qt.Key_Escape); drop(); wait(300); out.letGo = said()
            out.undone = [undo("a | b/c/d"), undo("a | c/d, b"), undo("a | c, b, d"), undo("a, b, c, d")].join(" ; ")
            edits.turn(false); was("a | c, b, d"); edits.turn(false); was("a | c/d, b"); edits.turn(false); out.again = was("a | b/c/d")

            // The keys over the columns: j k stay in one, h l go across, h from the first to the groups
            page.goTo("a1")
            const go = k => { keyClick(k); return page.key }
            out.walk = [go(Qt.Key_J), go(Qt.Key_J), go(Qt.Key_L), go(Qt.Key_J), go(Qt.Key_J), go(Qt.Key_K), go(Qt.Key_H)].join(" ")
            page.goTo("s:a"); out.heading = [go(Qt.Key_Right), go(Qt.Key_H)].join(" ")
            page.goTo("a1"); keyClick(Qt.Key_H); out.home = win.inPage; win.inPage = true
            // A light among rows keeps ← → for its brightness
            page.goTo("a1"); out.dims = go(Qt.Key_Right)

            // ⌥ and the arrows: a section, a block, and with ⇧ the section of the block
            const alt = (k, more) => keyClick(k, Qt.AltModifier | (more || 0))
            page.goTo("s:d"); alt(Qt.Key_Right); out.keyOut = was("a | b/c | d")
            alt(Qt.Key_Left); out.keyIn = was("a | d/b/c")
            alt(Qt.Key_Down); out.keyDown = was("a | b/d/c")
            alt(Qt.Key_Down); was("a | b/c/d"); alt(Qt.Key_Down); out.keyRow = was("a | b/c, d")
            alt(Qt.Key_Right); out.keyJoin = was("a | b/c | d")
            page.goTo("b1"); alt(Qt.Key_Up, Qt.ShiftModifier); out.whole = was("b, a | c | d")
            out.keyKept = page.key
            page.goTo("a1"); alt(Qt.Key_Right); until(() => names().indexOf("a2 |") > 0); wait(200); out.block = names()
            alt(Qt.Key_Left); until(() => names().indexOf("a1 a2") >= 0 || names().indexOf("a2 a1") >= 0); wait(200); out.blockBack = names()
            page.goTo("a2"); alt(Qt.Key_Up); wait(400); page.goTo("b1"); alt(Qt.Key_Down); out.emptied = was("a | c | d")

            // The menu: a new column, the width, Move…
            page.goTo("s:d")
            edits.openMenu(page.face); const has = edits.rows().filter(r => r.section === "Section D").map(r => r.text); keyClick(Qt.Key_Escape); wait(100)
            out.menu = has.join(", ")
            edits.sections.add(page.sections.find(s => s.id === "d"), "below"); out.added = was("a | c | d, new")
            out.picked = page.place.kind
            edits.sections.step(page.place.section, 1, 0); out.full = was("a | c | d | new")
            page.goTo("s:a"); keyClick(Qt.Key_W); wait(200); keyClick(Qt.Key_2); until(() => page.sections[0].share === 2); wait(200)
            out.wide = page.slots.map(s => s.width).join(" ")
            out.shared = page.sections.map(s => s.share || 1).join(" ")
            edits.sections.move(page.sections.find(s => s.id === "c"), page); wait(100)
            out.moves = edits.sections.asking; keyClick(Qt.Key_Escape); wait(100)

            // A block dragged into a column, and the free space under a short column is that column's
            const a1 = face("c1"); grab("d1"); let p = spot(a1, 0.5, 0.8); to(p.x, p.y - 3); to(p.x, p.y); drop()
            until(() => names().indexOf("d1 c2") > 0); out.dropped = names()
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Window(unittest.TestCase):
    def test_moved(self):
        layout.save(json.loads(json.dumps(ROOMS)))
        got, log = run_window(HELPERS + STEPS, 1800, 'import "Rows.js" as Rows\n')
        self.assertTrue(got, log[-4000:])
        want = {
            "start": "a, b, c, d", "marks": [3, True], "beside": "a | c, b, d", "under": "a | c/d, b", "shown": True, "over": "a | b/c/d",
            "aimless": None, "between": "c, a | b/d", "letGo": "c, a | b/d",
            "undone": "a | b/c/d ; a | c/d, b ; a | c, b, d ; a, b, c, d", "again": "a | b/c/d",
            "walk": "a2 a2 s:c c1 c2 c1 a2", "heading": "b1 s:a", "home": False, "dims": "a1",
            "keyOut": "a | b/c | d", "keyIn": "a | d/b/c", "keyDown": "a | b/d/c", "keyRow": "a | b/c, d", "keyJoin": "a | b/c | d",
            "whole": "b, a | c | d", "keyKept": "b1", "block": "b1 | a2 | a1 c1 c2 | d1", "blockBack": "b1 | a1 a2 | c1 c2 | d1", "emptied": "a | c | d",
            "menu": "As cards, Closed until opened, Rename…, Move…, New column beside, New section under it, New row under, The column's width…, Remove",
            "added": "a | c | d, new", "picked": "section", "full": "a | c | d | new", "wide": "587 280 279 280", "shared": "2 1 1 1", "moves": True,
            "dropped": "a2 a1 | b1 c1 d1 c2 |  | "}
        self.maxDiff = None
        self.assertEqual(got, want, log[-1500:])


if __name__ == "__main__":
    unittest.main()
