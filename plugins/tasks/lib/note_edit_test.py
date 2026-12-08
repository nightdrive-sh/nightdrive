#!/usr/bin/env python3
"""A note's box ticked and a note saved from an old copy lose nothing (#4765):
`.github/ci/check.py --test plugins/tasks/lib/note_edit_test.py`. The rules (note_edit.py), the commands, and the whole
window offscreen: boxes ticked one after another, a step ticked after another was removed, a note being written while a
session adds to it or changes the same line."""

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
import note_edit  # noqa: E402
from window_run import window  # noqa: E402


class Tick(unittest.TestCase):
    def test_boxes_in_code_dont_count(self):
        for f in ("~~~", "```"):
            self.assertEqual(note_edit.tick(f"{f}\n- [ ] in code\n{f}\n- [ ] real", 1), f"{f}\n- [ ] in code\n{f}\n- [x] real")

    def test_crlf(self):
        self.assertEqual(note_edit.tick("- [ ] a\r\n- [x] b\r\n", 2, False), "- [ ] a\n- [ ] b\n")

    def test_found_by_its_line(self):
        self.assertEqual(note_edit.tick("- [ ] new\n- [ ] a\n- [ ] b", 1, True, "- [ ] a"), "- [ ] new\n- [x] a\n- [ ] b")
        self.assertEqual(note_edit.tick("- [ ] a\n- [ ] a", 2, True, "- [ ] a"), "- [ ] a\n- [x] a")

    def test_one_that_is_gone_is_refused(self):
        for note, k, line in (("- [ ] b", 1, "- [ ] a"), ("- [ ] b", 2, None), ("", 1, None), ("- [ ] b", 0, None)):
            with self.assertRaises(ValueError):
                note_edit.tick(note, k, True, line)


class Merge(unittest.TestCase):
    def same(self, base, mine, theirs, want, clash=False):
        self.assertEqual(note_edit.merge(base, mine, theirs), (want, clash))

    def test_one_side_only(self):
        self.same("a", "b", "a", "b")
        self.same("a", "a", "b", "b")
        self.same("a\r\nb", "a\nc", "a\r\nb\r\n", "a\nc")

    def test_added_at_the_end(self):
        self.same("a\nb", "A\nb", "a\nb\n\nlog", "A\nb\n\nlog")
        self.same("a\nb", "a\nB", "a\nb\n\nlog", "a\nB\n\nlog")
        self.same("a", "a\nmine", "a\n\nlog", "a\nmine\n\nlog")
        self.same("", "mine", "log", "mine\nlog")
        self.same("a\n\nb", "a", "a\n\nb\n\nlog", "a\n\nlog")

    def test_different_lines(self):
        self.same("- [ ] a\nx\n- [ ] b", "- [ ] a\nx\n- [ ] bb", "- [x] a\nx\n- [ ] b", "- [x] a\nx\n- [ ] bb")

    def test_the_same_line_is_a_clash_with_both(self):
        self.same("x\na\ny", "x\nmine\ny", "x\ntheirs\ny", "x\nmine\ntheirs\ny", True)
        self.same("x\na\ny", "x\ny", "x\ntheirs\ny", "x\ntheirs\ny", True)      # removed here, changed there


CLI = r"""
import os, subprocess, sys
sys.exit(subprocess.run([sys.executable, os.environ["REAL_CLI"]] + sys.argv[1:]).returncode)
"""

# real() changes a task behind the window's back and waits for it; the window's own reads are stopped with hold()
DRIVER = r"""
    Cli { id: other; helper: Quickshell.env("REAL_CLI") }
    Timer { running: true; interval: 100; onTriggered: tc.go() }
    TestCase {
        id: tc; when: false; name: "note"; parent: keyRoot
        property var ids: JSON.parse(Quickshell.env("IDS"))
        property var out: ({})
        function until(f) { for (let i = 0; i < 200 && !f(); i++) wait(30); return !!f() }
        function real(args) { let r; other.run(args, (d, err) => r = d || { err: err }); until(() => r); return r }
        function kept(id) { return real(["show", "--json", id]) }
        function hold(on) { reads.listing = on; if (!on) reads.load() }     // a read on its way: none other begins
        function open(id) { win.open(win.tasks.find(t => t.id === id)); wait(200) }
        function editor() { return find(taskPage, x => x.clashed !== undefined) }
        function find(item, test) {
            if (test(item)) return item
            for (const x of item.children) { const f = find(x, test); if (f) return f }
            return null
        }
        function write(f) { const e = editor(); e.resume(f(e.text), 0, true); e.save(e.text) }
        function idle() { return until(() => !cli.busy) }
        function go() {
            try { steps() } catch (e) { out.error = String(e) + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        function steps() {
            until(() => win.opened && !reads.listing)

            // Two boxes before the next read, and a session's line the window hasn't read
            open(ids.boxes)
            hold(true)
            win.settled(win.patchTasks({ [ids.boxes]: { note: win.openTask.note.replace(/\n/g, "\r\n") } }), true)    // CRLF as read
            real(["edit", "--json", "--note-append", "log", ids.boxes])
            taskPage.toggleBox(0); taskPage.toggleBox(1)
            out.shown = win.openTask.note
            idle()
            out.boxes = kept(ids.boxes).note

            // A step, after another before it was removed
            open(ids.steps)
            real(["step", "--json", "--remove", "1", ids.steps])
            taskPage.tickStep(1, true)
            idle()
            out.steps = kept(ids.steps).steps.map(s => s.text + (s.done ? " done" : ""))

            // Added to while it is written
            open(ids.note)
            taskPage.editNote()
            real(["edit", "--json", "--note-append", "log", ids.note])
            write(t => t.replace("one", "ONE"))
            idle()
            out.added = kept(ids.note).note
            out.closed = !taskPage.editing
            out.page = win.openTask.note        // before any read

            // The same line changed
            taskPage.editNote()
            real(["edit", "--json", "--note", "theirs\ntwo", ids.note])
            write(t => "mine\ntwo")
            idle()
            out.unsaved = kept(ids.note).note
            out.clash = [taskPage.editing, editor().clash, editor().busy, editor().text]
            write(t => t)
            idle()
            out.saved = kept(ids.note).note
            out.closedAfter = !taskPage.editing

            hold(false)
            out.read = until(() => win.tasks.find(t => t.id === ids.boxes).note === out.boxes)
        }
    }
}
"""


class InTasks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.env = dict(os.environ, NIGHTDRIVE_TASKS_DIR=str(self.tmp / "tasks"), XDG_STATE_HOME=str(self.tmp / "state"),
                        REAL_CLI=str(HERE / "cli.py"), QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_TASKS_BY="user")

    def cli(self, *args, stdin=""):
        r = subprocess.run([sys.executable, str(HERE / "cli.py"), args[0], "--json", *args[1:]], env=self.env,
                           input=stdin, capture_output=True, text=True, check=True)
        return json.loads(r.stdout)

    def add(self, title, note):
        i = self.cli("add", title)["id"]
        self.cli("edit", "--note-file", "-", i, stdin=note)
        return i

    def test_box_command(self):
        i = self.add("t", "~~~\n- [ ] in code\n~~~\n- [ ] real")
        r = self.cli("box", "--tick", "1", "--line=- [ ] real", i)
        self.assertEqual(r["note"], "~~~\n- [ ] in code\n~~~\n- [x] real")
        self.cli("restore", r["undo"])
        self.assertTrue(self.cli("show", i)["note"].endswith("- [ ] real"))

    @unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
    def test_window(self):
        ids = {"boxes": self.add("boxes", "~~~\n- [ ] in code\n~~~\n- [ ] a\n- [ ] b"),
               "steps": self.add("steps", "x"), "note": self.add("note", "one\ntwo")}
        for s in ("first", "second", "third"):
            self.cli("edit", "--step", s, ids["steps"])
        self.env["IDS"] = json.dumps(ids)
        app = window(self.tmp, DRIVER, CLI, "import QtTest\n")
        run = subprocess.run(["qs", "-p", str(app)], env=self.env, capture_output=True, text=True, timeout=120)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        self.assertTrue(found, "The window didn't run:\n" + log[-4000:])
        ticked = "~~~\n- [ ] in code\n~~~\n- [x] a\n- [x] b"
        self.assertEqual(json.loads(found[1]), {
            "shown": ticked, "boxes": ticked + "\n\nlog", "steps": ["second done", "third"],
            "added": "ONE\ntwo\n\nlog", "closed": True, "page": "ONE\ntwo\n\nlog",
            "unsaved": "theirs\ntwo", "clash": [True, True, False, "mine\ntheirs\ntwo"],
            "saved": "mine\ntheirs\ntwo", "closedAfter": True, "read": True}, log[-1500:])


if __name__ == "__main__":
    unittest.main()
