#!/usr/bin/env python3
"""Tasks' card of the tasks a thread added is the kit's ClaudeItemCard (#5470):
`.github/ci/check.py --test plugins/tasks/app/addedcard_test.py`.

The card was Tasks' own (#4481); now the kit's, as Forge's prints are (#5469), and nothing it did is lost:
- One task: its title, "#N · list · due", its type's glyph; a click opens it; Do task while it is open with no session,
  Undo while it is there.
- Done: struck through, still opens, no Do task. Gone (undone, thrown away): struck, "No longer here", opens nothing,
  no Undo.
- Just added, the window's tasks read before it: never struck, not even at first (#5913); once a read begun after it has
  come without it, gone.
- A click on Do task or Undo is the button's alone: it doesn't open the task or fold the list too.
- Several: "3 tasks added" and their numbers, Undo of those still there (newest first); a click opens the list, a
  compact card each, a click on one opening its task.
AddedCard runs in Quickshell offscreen over made-up tasks."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

SHELL = r'''
import QtQuick
import QtTest
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 600; implicitHeight: 600
        AppLook { id: look }
        property var opened: []
        property var fresh: tasks
        property double freshAt: 4000
        property var struck: []         // each look the just added one's card had, from its first
        property var done: []
        property var undone: []
        readonly property var tasks: [
            { number: 1, title: "Milk", list: "Home", due_label: "Today", kind: "bug", done: false, session: "" },
            { number: 2, title: "Bread", list: "Home", due_label: "", kind: "", done: true, session: "" },
            { number: 3, title: "Eggs", list: "Home", due_label: "Tomorrow", kind: "idea", done: false, session: "s" }
        ]
        Column {
            width: 560
            AddedCard { id: one; c: look; tasks: w.tasks; from: ({ kind: "added", tasks: [{ id: "a", number: 1, title: "Milk", undo: "u1" }] })
                        onOpenNumber: n => w.opened = w.opened.concat([n]); onDoNumber: n => w.done = w.done.concat([n]); onUndo: s => w.undone = s }
            AddedCard { id: fin; c: look; tasks: w.tasks; from: ({ kind: "added", tasks: [{ id: "b", number: 2, title: "Bread", undo: "u2" }] }) }
            AddedCard { id: gone; c: look; tasks: w.tasks; from: ({ kind: "added", tasks: [{ id: "c", number: 9, title: "Gone", undo: "u9" }] }) }
            AddedCard { id: fresh; c: look; tasks: w.fresh; tasksAt: w.freshAt
                        from: ({ kind: "added", tasks: [{ id: "h", number: 12, title: "New", undo: "u12", at: 5 }] }) }
            AddedCard { id: many; c: look; tasks: w.tasks
                        from: ({ kind: "added", tasks: [{ id: "d", number: 1, title: "Milk", undo: "u1" }, { id: "e", number: 2, title: "Bread", undo: "u2" },
                                                        { id: "f", number: 3, title: "Eggs", undo: "u3" }, { id: "g", number: 4, title: "Gone", undo: "u4" }] })
                        onOpenNumber: n => w.opened = w.opened.concat([n]) }
        }
        Connections {
            target: w.cards(fresh)[0] || null
            function onShownChanged() { w.struck = w.struck.concat([target.shown.struck]) }
        }
        function all(it, test, out) {
            for (const k of it.children) { if (test(k)) out.push(k); w.all(k, test, out) }
            return out
        }
        function cards(it) { return w.all(it, k => k.visible && k.hasOwnProperty("itemLook") && k.hasOwnProperty("shown"), []) }
        function buttonItems(it) {
            return w.all(it, k => k.hasOwnProperty("glyph") && k.hasOwnProperty("label") && k.hasOwnProperty("compact")
                                && !k.hasOwnProperty("shown"), []).filter(b => b.visible)
        }
        function buttons(it) { return w.buttonItems(it).map(b => b.label) }
        TestEvent { id: events }
        function click(item, x, y) { events.mouseClick(item, x === undefined ? item.width / 2 : x, item.height / 2, Qt.LeftButton, Qt.NoModifier, -1) }
        function seen(card) { const s = card.shown; return { name: s.name, facts: s.facts, glyph: s.glyph, struck: s.struck, gone: s.gone, opens: s.opens } }
        Timer {
            running: true; interval: 300
            onTriggered: {
                const out = {}
                out.fresh = w.seen(w.cards(fresh)[0]); out.freshButtons = w.buttons(fresh)
                w.fresh = w.tasks.concat([{ number: 12, title: "New", list: "Home", due_label: "Today", kind: "bug", done: false, session: "" }])
                w.freshAt = 6000
                out.read = w.seen(w.cards(fresh)[0]); out.readButtons = w.buttons(fresh)
                out.struck = w.struck
                w.fresh = w.tasks           // undone, and read again
                w.freshAt = 7000
                out.undone = w.seen(w.cards(fresh)[0]); out.undoneButtons = w.buttons(fresh)
                // Real clicks first: a button's is its own, not the card's too
                const doIt = w.buttonItems(one).find(b => b.label === "Do task")
                w.click(doIt)
                out.clickDo = { opened: w.opened, done: w.done }
                w.click(w.buttonItems(many).find(b => b.label === "Undo"))
                out.clickUndoOpen = many.open
                w.click(w.cards(one)[0], 100)
                out.clickCard = w.opened
                w.opened = []
                out.one = w.seen(w.cards(one)[0]); out.oneButtons = w.buttons(one)
                w.cards(one)[0].opened(w.cards(one)[0].item.ref)
                out.fin = w.seen(w.cards(fin)[0]); out.finButtons = w.buttons(fin)
                out.gone = w.seen(w.cards(gone)[0]); out.goneButtons = w.buttons(gone)
                out.head = w.seen(w.cards(many)[0]); out.headButtons = w.buttons(many); out.sids = many.sids
                out.closedCards = w.cards(many).length
                w.cards(many)[0].opened("many")
                out.open = many.open
                w.later = out
            }
        }
        property var later: null
        Timer {
            running: true; interval: 700
            onTriggered: {
                const out = w.later
                const rows = w.cards(many).slice(1)
                out.rows = rows.map(r => Object.assign(w.seen(r), { compact: r.compact }))
                rows[2].opened(rows[2].item.ref)
                out.opened = w.opened
                out.oneHeight = one.implicitHeight; out.manyHeight = many.implicitHeight
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class AddedCardOnTheKit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            for f in HERE.iterdir():
                if f.name != "shell.qml":
                    (app / f.name).symlink_to(f)
            (app / "shell.qml").write_text(SHELL)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
        cls.log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", cls.log)
        if not found:
            raise AssertionError("AddedCard didn't run:\n" + cls.log[-4000:])
        cls.r = json.loads(found.group(1))

    def test_one_task(self):
        one = self.r["one"]
        self.assertEqual((one["name"], one["facts"], one["glyph"]), ("Milk", "#1  ·  Home  ·  Today", "bug"))
        self.assertTrue(one["opens"])
        self.assertFalse(one["struck"])
        self.assertEqual(self.r["oneButtons"], ["Do task", "Undo"])
        self.assertIn(1, self.r["opened"])

    def test_a_button_click_is_only_the_buttons(self):
        self.assertEqual(self.r["clickDo"], {"opened": [], "done": [1]}, "Do task starts it without opening it")
        self.assertFalse(self.r["clickUndoOpen"], "Undo doesn't fold the list open")
        self.assertEqual(self.r["clickCard"], [1], "a click on the card itself opens the task")

    def test_done_and_gone(self):
        fin = self.r["fin"]
        self.assertTrue(fin["struck"] and fin["opens"])
        self.assertFalse(fin["gone"])
        self.assertEqual(fin["facts"], "#2  ·  Home  ·  Done")
        self.assertEqual(self.r["finButtons"], ["Undo"], "a done task can't be started")
        gone = self.r["gone"]
        self.assertTrue(gone["struck"] and gone["gone"])
        self.assertFalse(gone["opens"])
        self.assertEqual((gone["name"], gone["facts"]), ("Gone", "No longer here"))
        self.assertEqual(self.r["goneButtons"], [])

    def test_just_added_is_never_struck(self):
        fresh = self.r["fresh"]
        self.assertEqual((fresh["name"], fresh["facts"]), ("New", "#12"))
        self.assertFalse(fresh["struck"] or fresh["gone"])
        self.assertEqual(self.r["freshButtons"], ["Undo"])
        self.assertEqual(self.r["read"]["facts"], "#12  ·  Home  ·  Today")
        self.assertEqual(self.r["readButtons"], ["Do task", "Undo"])
        self.assertTrue(self.r["struck"], "the card's looks were watched")
        self.assertNotIn(True, self.r["struck"])

    def test_undone_is_struck_once_read(self):
        self.assertTrue(self.r["undone"]["struck"] and self.r["undone"]["gone"])
        self.assertEqual(self.r["undoneButtons"], [])

    def test_several_fold(self):
        head = self.r["head"]
        self.assertEqual((head["name"], head["facts"]), ("4 tasks added", "#1–#4"))
        self.assertEqual(self.r["headButtons"], ["Undo"])
        self.assertEqual(self.r["sids"], ["u3", "u2", "u1"], "those still there, newest first")
        self.assertEqual(self.r["closedCards"], 1)
        self.assertTrue(self.r["open"])

    def test_several_opened(self):
        rows = self.r["rows"]
        self.assertEqual([r["name"] for r in rows], ["Milk", "Bread", "Eggs", "Gone"])
        self.assertTrue(all(r["compact"] for r in rows))
        self.assertEqual(rows[2]["facts"], "#3  ·  Home", "a task at work shows no due")
        self.assertEqual([r["struck"] for r in rows], [False, True, False, True])
        self.assertFalse(rows[3]["opens"])
        self.assertIn(3, self.r["opened"])
        self.assertGreater(self.r["manyHeight"], self.r["oneHeight"] * 2)

    def test_no_qml_warnings(self):
        self.assertNotRegex(self.log, r"(AddedCard|ClaudeItemCard)\.qml:\d+")
        self.assertNotIn("Binding loop", self.log)


if __name__ == "__main__":
    unittest.main()
