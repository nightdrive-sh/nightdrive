#!/usr/bin/env python3
"""What is out of sight in a narrow Tasks window comes forward during a drag (#6349): `.github/ci/check.py --test
plugins/tasks/lib/drag_turn_test.py`.

A project's list has a place for its project manager while something is dragged over it (app/PmDropPlace.qml), and a
task's page turns on its Note / Claude switch (app/PageDrop.qml); a drag that leaves puts the window back as it was. The
whole window (app/shell.qml) runs in Quickshell offscreen, with a QML Drag carrying files or text (page_drop_test.py's).
DRAG_TURN_SHOTS=DIR saves pictures of it."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from window_run import window  # noqa: E402

DRIVER = r"""
    Item {
        id: carrier; parent: keyRoot; width: 2; height: 2; z: 1000
        property var dropUrls: []
        property string dropText: ""
        Drag.keys: dropUrls.length ? ["text/uri-list"] : ["text/plain"]
        Drag.hotSpot: Qt.point(1, 1)
    }
    Timer { running: true; interval: 100; onTriggered: tc.go() }
    TestCase {
        id: tc; when: false; name: "dragturn"; parent: keyRoot
        property var out: ({})
        readonly property string shots: Quickshell.env("DRAG_TURN_SHOTS") || ""
        readonly property var page: taskPage.item
        readonly property var pm: pmPane.item
        // 30 s is for a hang: it ends as soon as f holds
        function until(f, what) {
            const end = Date.now() + 30000
            while (!f() && Date.now() < end) wait(30)
            if (!f()) throw new Error("never: " + what)
        }
        function find(item, test) {
            if (!item) return null
            if (test(item)) return item
            for (const ch of item.children) { const f = find(ch, test); if (f) return f }
            return null
        }
        function shot(name) {
            if (!shots) return
            wait(400)
            let saved = false
            keyRoot.grabToImage(r => { r.saveToFile(shots + "/" + name + ".png"); saved = true })
            until(() => saved, "shot")
        }
        function size(w) {
            const window = keyRoot.Window.window
            window.width = w; window.height = 800
            until(() => keyRoot.width === w && win.width === w, w + " px")
        }
        function files() { carrier.dropUrls = [Quickshell.env("DROP_URLS")]; carrier.dropText = "" }
        function text(t) { carrier.dropUrls = []; carrier.dropText = t }
        // Over x, y (0–1) of item; the first one begins the drag
        function over(item, x, y) {
            const p = item.mapToItem(keyRoot, item.width * x, item.height * y)
            carrier.x = p.x; carrier.y = p.y
            if (!carrier.Drag.active) carrier.Drag.active = true
            carrier.x += 1
            wait(50)
        }
        function away() { carrier.x = -50; carrier.y = -50; wait(50); carrier.Drag.active = false }
        function drop() { carrier.Drag.drop(); carrier.Drag.active = false; wait(50) }
        function pastes(root) { const p = find(root, i => i.files !== undefined && typeof i.discard === "function"); return p ? p.files.length : 0 }
        function attached() { return find(page, i => typeof i.attach === "function" && typeof i.detach === "function").files.length }
        function project(name) { win.openId = ""; win.pickSource(win.sources.findIndex(s => s.name === name)); wait(100) }
        function go() {
            try { runPm(); runPage(); runWide() } catch (e) { out.error = String(e) + " " + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        // The place at the list's foot
        function place() { return find(keyRoot, i => typeof i.stayed === "function" && i.lit !== undefined) }
        function runPm() {
            until(() => win.whole && win.tasks.length > 0, "read")
            size(1500); project("Main"); files()
            over(taskList, 0.3, 0.5)
            out.wide = { place: place().visible, shown: win.pmShown }
            away()
            size(600)
            until(() => !win.pmShown, "the list")
            out.idle = place().visible
            shot("pm-before")
            over(taskList, 0.5, 0.4)
            out.overList = { place: place().visible, region: textDrop.region }
            shot("pm-place")
            // Passed over: nothing turns
            over(place(), 0.5, 0.5)
            out.lit = place().lit
            over(taskList, 0.5, 0.4); wait(800)
            out.passed = win.pmShown
            // Held still: turned under a pointer that doesn't move, at its lowest edge, under the pane
            over(place(), 0.5, 0.97)
            until(() => win.pmShown, "the manager")
            out.held = { region: textDrop.region, place: place().visible, choice: win.pmChoice }
            shot("pm-turned")
            away()
            until(() => !win.pmShown, "the list again")
            out.left = { kept: win.pmKept, choice: win.pmChoice, peek: win.pmPeek, region: textDrop.region }
            // Begun on it (its first event before the place shows) and held still
            const at = keyRoot.mapFromItem(taskList, taskList.width / 2, taskList.height - 40)
            carrier.x = at.x; carrier.y = at.y; carrier.Drag.active = true
            until(() => win.pmShown, "the manager, from a drag that began on its place")
            away()
            until(() => !win.pmShown, "the list again")
            // Turned, then let go
            over(place(), 0.5, 0.5); over(taskList, 0.5, 0.4); over(place(), 0.5, 0.5)
            until(() => win.pmShown, "the manager")
            drop()
            until(() => pastes(pm) === 1, "the file in the message")
            out.dropped = { shown: win.pmShown, prompt: panels.askNew.shown }
            shot("pm-dropped")
            win.choosePm(null); wait(50)
            // At once, text
            text("Mail: \"Lunch\" (thread:1)")
            over(taskList, 0.5, 0.4); over(place(), 0.5, 0.5); drop()
            out.text = { shown: win.pmShown, draft: pm.draft }
            // The user's own ⇧M is as it was: another project shows its list
            project("Other"); out.other = win.pmShown
            // On the list as before: New task
            over(taskList, 0.5, 0.4); drop()
            out.list = { prompt: panels.askNew.shown, shown: win.pmShown }
            keyClick(Qt.Key_Escape)
            // A task of this window dragged isn't one from elsewhere
            until(() => !panels.askNew.shown, "the prompt closed")
            win.pickSource(win.sources.findIndex(s => s.name === "Today")); wait(100)
            over(taskList, 0.5, 0.4); out.today = place().visible; away()
        }
        function held(p) { return find(p, i => i.objectName === "pageDrop") }
        function segments(p) { return find(p, i => typeof i.partAt === "function") }
        function runPage() {
            win.openNumber(1)
            until(() => page && page.task.number === 1 && !page.loading, "the page")
            size(620); wait(300)
            const sw = segments(page)
            page.pane = 0
            files()
            shot("page-before")
            over(page, 0.5, 0.7); wait(800)
            out.note = { pane: page.pane, lit: held(page).containsDrag }
            shot("page-note")
            over(sw, 0.8, 0.5)
            until(() => page.pane === 1, "Claude's side")
            shot("page-switch")
            over(page, 0.5, 0.6); shot("page-turned")
            away()
            out.back = page.pane
            // Turned both ways in one drag, it still goes back to where it began
            over(sw, 0.8, 0.5); until(() => page.pane === 1, "Claude's side")
            over(sw, 0.2, 0.5); until(() => page.pane === 0, "the note's side")
            over(sw, 0.8, 0.5); until(() => page.pane === 1, "Claude's side again")
            away(); out.backAgain = page.pane
            // Let go on the conversation it turned to
            over(sw, 0.8, 0.5); until(() => page.pane === 1, "Claude's side")
            over(page, 0.5, 0.6); drop()
            until(() => pastes(page) === 1, "the file in the message")
            out.message = page.pane
            shot("page-dropped")
            // On the switch at once
            page.pane = 0; over(page, 0.5, 0.7); over(sw, 0.8, 0.5); drop()
            until(() => pastes(page) === 2, "the second file")
            out.atOnce = page.pane
            until(() => attached() === 2, "the message's files as the task's")
            // A message being written: turned to the note and left, the keys and the cursor are back in it
            page.focusMessage(); page.draft = "hello"; page.resumeField({ where: "message", cursor: 3 })
            over(sw, 0.2, 0.5); until(() => page.pane === 0, "the note's side")
            away()
            keyClick("X")
            out.keys = { pane: page.pane, draft: page.draft }
            over(sw, 0.2, 0.5); drop()
            until(() => attached() === 3, "attached")
            out.attached = { pane: page.pane, pastes: pastes(page) }
            // Text: the note doesn't take it, Claude's side does
            page.draft = ""; text("some words")
            over(page, 0.5, 0.7); drop()
            out.textNote = { pane: page.pane, draft: page.draft }
            over(page, 0.5, 0.7); over(sw, 0.8, 0.5); until(() => page.pane === 1, "Claude's side")
            over(page, 0.5, 0.5); drop()
            out.textClaude = { pane: page.pane, draft: page.draft }
            // New task over the page, on Claude's side: the prompt's, not the message's behind it
            const had = pastes(page)
            files(); jumpMenu.newTask("")
            until(() => panels.askNew.shown, "the prompt")
            over(page, 0.5, 0.85)
            out.prompt = { region: textDrop.region }
            drop()
            until(() => pastes(panels.askNew.card) === 1, "the file in the prompt")
            out.prompt.message = pastes(page) - had
            keyClick(Qt.Key_Escape)
        }
        function runWide() {
            size(1500); wait(200)
            const sw = segments(page)
            files(); page.pane = 0
            over(page, 0.2, 0.7); wait(700)
            out.widePage = { pane: page.pane, lit: held(page).containsDrag, sw: sw.visible }
            away()
            text("some words"); over(page, 0.2, 0.7)
            out.wideText = carrier.Drag.target !== null
            away()
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class DragTurn(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            app = window(tmp, DRIVER, (HERE / "cli.py").read_text(), "import QtTest\n")
            shot = tmp / "dropped shot.png"
            shot.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0" * 64)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_TASKS_DIR=str(tmp / "tasks"),
                       XDG_STATE_HOME=str(tmp / "state"), DROP_URLS=shot.as_uri())
            for name, title in (("Main", "Order the tickets"), ("Main", "Plan the route"), ("Other", "Water the plants")):
                subprocess.run([sys.executable, str(HERE / "cli.py"), "add", "--json", "--list", name, title],
                               env=env, capture_output=True, text=True, check=True)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=400)
        cls.log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", cls.log)
        if not found:
            raise AssertionError("The window didn't run:\n" + cls.log[-4000:])
        cls.r = json.loads(found.group(1))
        assert "error" not in cls.r, (cls.r, cls.log[-3000:])

    def test_the_place_shows_only_where_the_manager_is_out_of_sight(self):
        self.assertEqual(self.r["wide"], {"place": False, "shown": True})
        self.assertFalse(self.r["idle"])
        self.assertEqual(self.r["overList"], {"place": True, "region": "list"})
        self.assertFalse(self.r["today"])

    def test_held_on_it_the_manager_comes_and_goes_with_the_drag(self):
        self.assertTrue(self.r["lit"])
        self.assertFalse(self.r["passed"], "passing over it turned the window")
        self.assertEqual(self.r["held"], {"region": "pm", "place": False, "choice": None})
        self.assertEqual(self.r["left"], {"kept": "", "choice": None, "peek": None, "region": ""})

    def test_let_go_it_is_in_the_managers_message(self):
        self.assertEqual(self.r["dropped"], {"shown": True, "prompt": False})
        self.assertEqual(self.r["text"], {"shown": True, "draft": 'Mail: "Lunch" (thread:1)'})
        self.assertFalse(self.r["other"], "another project's list gave way too")

    def test_the_list_still_makes_a_new_task(self):
        self.assertEqual(self.r["list"], {"prompt": True, "shown": False})

    def test_the_page_turns_on_its_switch_and_back(self):
        self.assertEqual(self.r["note"], {"pane": 0, "lit": True})
        self.assertEqual((self.r["back"], self.r["backAgain"]), (0, 0))
        self.assertEqual(self.r["keys"], {"pane": 1, "draft": "helXlo"})

    def test_let_go_the_side_it_went_to_stays(self):
        self.assertEqual((self.r["message"], self.r["atOnce"]), (1, 1))
        self.assertEqual(self.r["attached"], {"pane": 0, "pastes": 2})

    def test_text_goes_only_into_the_message(self):
        self.assertEqual(self.r["textNote"], {"pane": 0, "draft": ""})
        self.assertEqual(self.r["textClaude"], {"pane": 1, "draft": "some words"})

    def test_a_wide_page_is_as_it_was(self):
        self.assertEqual(self.r["widePage"], {"pane": 0, "lit": True, "sw": False})
        self.assertFalse(self.r["wideText"], "text over the note looked as if it could be let go there")

    def test_a_panel_over_the_page_has_the_drop(self):
        self.assertEqual(self.r["prompt"], {"region": "new", "message": 0})


if __name__ == "__main__":
    unittest.main()
