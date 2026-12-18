#!/usr/bin/env python3
"""What an app's Claude conversation added, as a card where it happened (#5469):
`.github/ci/check.py --test config/quickshell/kit/claudeitems_test.py`.

- ClaudeItems.js reads the thing a line added (Tasks' added_card.things: kind "added", from.kind "items") and nothing
  from any other line: a task's card (from.kind "added"), a reply, a malformed one. The card's facts join the app's
  list without its empty ones, a picture's path becomes an Image's source, and what it shows follows the app's look:
  its name and facts, "No longer here" once the app has it no more, struck through but opening when the app says it
  is over (Tasks' task done, #5470), the line's title alone without a look.
- In a ClaudeThread the line is a ClaudeItemCard (not the line's words), with what itemLook gives, and a click on it is
  openItem(ref).
- The tasks a conversation added (tasks_add in Notes' Claude, #5471) are cards outside Tasks too: "#N", the title and
  Task #N, never asked of the app's itemLook; Tasks' own thread (taskCards false) draws them itself.

ClaudeItems.js is QML's JavaScript, so it runs in Quickshell (offscreen), as dates_age_test.py runs Dates.js."""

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

THING = {"role": "assistant", "kind": "added", "text": "Added: Fidget clicker",
         "from": {"kind": "items", "items": [{"ref": "fidget-clicker", "title": "Fidget clicker"}]}}
TASK = {"role": "assistant", "kind": "added", "text": "Task added: #5 Milk",
        "from": {"kind": "added", "tasks": [{"id": "u", "number": 5, "title": "Milk", "undo": ""}]}}

PARSE = r'''
import QtQuick
import Quickshell
import "%s" as Items
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const lines = %s, out = {}
            for (const [name, line] of Object.entries(lines)) out[name] = Items.items(line)
            out.taskCards = Items.items(lines.task, true)
            out.thingWithTasks = Items.items(lines.thing, true)
            out.taskLook = Items.taskLook({ ref: "#5", title: "Milk", task: true })
            out.facts = Items.facts(["88 × 44 × 18 mm", "", null, "1 h 23 min"])
            out.factsLine = Items.facts("PLA")
            out.factsNone = Items.facts(undefined)
            out.path = Items.source("/home/a b/Prints/x#1/picture.png")
            out.url = Items.source("image://icon/box")
            out.noPicture = Items.source("")
            const it = { ref: "x", title: "Hook" }
            out.looked = Items.shown(it, { name: "Pipe hook", facts: ["30 × 20 × 10 mm"], picture: "/p.png" }, "box")
            out.gone = Items.shown(it, null, "box")
            out.struck = Items.shown(it, { name: "Milk", struck: true }, "")
            out.unknown = Items.shown(it, undefined, "")
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
'''

THREAD = r'''
import QtQuick
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 620; implicitHeight: 600
        AppLook { id: look }
        property var opened: []
        ClaudeThread {
            id: t; anchors.fill: parent; c: look; hasSession: true; where: "a"
            lines: [{ role: "user", kind: "text", text: "Add it" }, { role: "assistant", kind: "text", text: "Proposed." }, %s]
            itemLook: ref => ref === "fidget-clicker" ? { name: "Fidget clicker", facts: ["88 × 44 × 18 mm", "1 h 23 min"] } : null
            onOpenItem: ref => w.opened = w.opened.concat([ref])
        }
        function find(it, test) {
            for (const k of it.children) {
                if (test(k)) return k
                const f = find(k, test)
                if (f) return f
            }
            return null
        }
        Timer {
            running: true; interval: 400
            onTriggered: {
                const card = w.find(t, k => k.hasOwnProperty("itemLook") && k.hasOwnProperty("shown"))
                const out = { found: !!card }
                if (card) {
                    out.shown = card.shown
                    out.height = card.height
                    card.opened(card.item.ref)
                    out.opened = w.opened
                }
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
    }
}
'''


# The big preview is a layer over the screen, which offscreen has none of (as claudefailed_test.py)
PREVIEW = "import QtQuick\nItem { property var c; signal dismissed(); function open(list, i) {} }\n"


def run(shell):
    with tempfile.TemporaryDirectory() as tmp:
        app = Path(tmp)
        (app / "shell.qml").write_text(shell)
        if "qs.kit" in shell:
            (app / "kit").mkdir()
            for f in HERE.iterdir():
                if f.name != "AppImagePreview.qml":
                    (app / "kit" / f.name).symlink_to(f)
            (app / "kit" / "AppImagePreview.qml").write_text(PREVIEW)
            for name in ("Theme.qml", "Icons.qml", "TouchScroll.qml", "ClipCopy.qml", "Spin.qml"):
                (app / name).symlink_to(QUICKSHELL / name)
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
        done = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=100)
    log = done.stdout + done.stderr
    found = re.search(r"RESULT (\{.*\})", log)
    if not found:
        raise AssertionError("it didn't run:\n" + log)
    return json.loads(found.group(1)), log


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Parse(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        lines = {"thing": THING, "task": TASK, "reply": {"role": "assistant", "kind": "text", "text": "Hi"},
                 "noRef": {"kind": "added", "from": {"kind": "items", "items": [{"title": "x"}, {"ref": "", "title": "y"}]}},
                 "notList": {"kind": "added", "from": {"kind": "items", "items": "x"}},
                 "noTitle": {"kind": "added", "from": {"kind": "items", "items": [{"ref": "r"}]}},
                 "nothing": None}
        cls.out, _ = run(PARSE % ((HERE / "ClaudeItems.js").as_uri(), json.dumps(lines)))

    def test_only_the_lines_of_things(self):
        self.assertEqual(self.out["thing"], [{"ref": "fidget-clicker", "title": "Fidget clicker"}])
        for name in ("task", "reply", "noRef", "notList", "nothing"):
            with self.subTest(name):
                self.assertEqual(self.out[name], [])
        self.assertEqual(self.out["noTitle"], [{"ref": "r", "title": ""}])

    def test_tasks_where_asked(self):
        self.assertEqual(self.out["taskCards"], [{"ref": "#5", "title": "Milk", "task": True}])
        self.assertEqual(self.out["thingWithTasks"], [{"ref": "fidget-clicker", "title": "Fidget clicker"}])
        self.assertEqual(self.out["taskLook"], {"name": "Milk", "facts": ["Task #5"], "glyph": "list-checks"})

    def test_facts_and_picture(self):
        self.assertEqual(self.out["facts"], "88 × 44 × 18 mm  ·  1 h 23 min")
        self.assertEqual(self.out["factsLine"], "PLA")
        self.assertEqual(self.out["factsNone"], "")
        self.assertEqual(self.out["path"], "file:///home/a%20b/Prints/x%231/picture.png")
        self.assertEqual(self.out["url"], "image://icon/box")
        self.assertEqual(self.out["noPicture"], "")

    def test_what_the_card_shows(self):
        looked = self.out["looked"]
        self.assertEqual((looked["name"], looked["facts"], looked["picture"], looked["glyph"]),
                         ("Pipe hook", "30 × 20 × 10 mm", "file:///p.png", "box"))
        self.assertTrue(looked["opens"])
        self.assertFalse(looked["gone"])
        gone = self.out["gone"]
        self.assertEqual((gone["name"], gone["facts"], gone["picture"]), ("Hook", "No longer here", ""))
        self.assertTrue(gone["gone"])
        self.assertFalse(gone["opens"])
        self.assertTrue(gone["struck"])
        self.assertFalse(looked["struck"])
        struck = self.out["struck"]
        self.assertTrue(struck["struck"] and struck["opens"], "over (a task done), still there")
        self.assertFalse(struck["gone"])
        unknown = self.out["unknown"]
        self.assertEqual((unknown["name"], unknown["facts"], unknown["glyph"]), ("Hook", "", "package"))
        self.assertFalse(unknown["opens"] or unknown["gone"])


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class InTheThread(unittest.TestCase):
    def test_a_card_that_opens(self):
        out, log = run(THREAD % json.dumps(THING))
        self.assertTrue(out["found"], log)
        self.assertEqual((out["shown"]["name"], out["shown"]["facts"]), ("Fidget clicker", "88 × 44 × 18 mm  ·  1 h 23 min"))
        self.assertGreater(out["height"], 40)
        self.assertEqual(out["opened"], ["fidget-clicker"])
        self.assertNotRegex(log, r"ClaudeItemCard\.qml:\d+|ClaudeSaid\.qml:\d+")

    def test_a_task_outside_tasks(self):
        # Not clicked: it would start `tasks task 5` (here a path that isn't there, but never on a desktop)
        out, log = run(THREAD.replace("card.opened(card.item.ref)", "") % json.dumps(TASK))
        self.assertTrue(out["found"], log)
        self.assertEqual((out["shown"]["name"], out["shown"]["facts"], out["shown"]["glyph"]), ("Milk", "Task #5", "list-checks"))
        self.assertTrue(out["shown"]["opens"], "not the app's itemLook, which knows no #5")
        self.assertNotRegex(log, r"ClaudeItemCard\.qml:\d+|ClaudeSaid\.qml:\d+|ClaudeThread\.qml:\d+")

    def test_not_in_tasks_own_thread(self):
        out, log = run(THREAD.replace("where: \"a\"", "where: \"a\"; taskCards: false") % json.dumps(TASK))
        self.assertFalse(out["found"], "Tasks' AddedCard draws them")


if __name__ == "__main__":
    unittest.main()
