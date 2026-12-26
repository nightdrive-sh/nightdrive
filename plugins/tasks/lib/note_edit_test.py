#!/usr/bin/env python3
"""A note's box ticked and a note saved from an old copy lose nothing (#4765):
`.github/ci/check.py --test plugins/tasks/lib/note_edit_test.py`. The rules (note_edit.py), the commands, and the whole
window offscreen: a step ticked after another was removed, and the note's editor (NoteWrite, #5003): a note only
looked at isn't written, one written in is saved as typed, merged with a session's line added meanwhile, or held as a
conflict when both changed the same line."""

import hashlib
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

    def test_exact_keeps_the_ends(self):
        """The window's editor (#5003): an indented first line and a newline typed at the end aren't stripped"""
        self.assertEqual(note_edit.merge("    code\nfoo", "    code\nbar", "    code\nfoo\n\nlog", exact=True),
                         ("    code\nbar\n\nlog", False))
        self.assertEqual(note_edit.merge("a\nb", "a\nb\n", "a\nb\n\nlog", exact=True), ("a\nb\n\nlog\n", False))
        self.assertEqual(note_edit.merge("a", "a\n", "a", exact=True), ("a\n", False))

    def test_keep_mine_takes_mine_where_lines_clash_only(self):
        self.assertEqual(note_edit.merge("one\ntwo", "mine\ntwo", "theirs\ntwo\n\nlog", exact=True, prefer_mine=True),
                         ("mine\ntwo\n\nlog", False))

    def test_the_same_line_is_a_clash_with_both(self):
        self.same("x\na\ny", "x\nmine\ny", "x\ntheirs\ny", "x\nmine\ntheirs\ny", True)
        self.same("x\na\ny", "x\ny", "x\ntheirs\ny", "x\ntheirs\ny", True)      # removed here, changed there


CLI = r"""
import os, subprocess, sys
sys.exit(subprocess.run([sys.executable, os.environ["REAL_CLI"]] + sys.argv[1:]).returncode)
"""

# real() changes a task behind the window's back and waits for it
DRIVER = r"""
    Cli { id: other; helper: Quickshell.env("REAL_CLI") }
    Timer { running: true; interval: 100; onTriggered: tc.go() }
    TestCase {
        id: tc; when: false; name: "note"; parent: keyRoot
        property var ids: JSON.parse(Quickshell.env("IDS"))
        property var out: ({})
        function until(f) { const end = Date.now() + 60000; while (!f() && Date.now() < end) wait(30); return !!f() }
        function real(args) { let r; other.run(args, (d, err) => r = d || { err: err }); until(() => r); return r }
        function kept(id) { return real(["show", "--json", id]) }
        function open(id) { win.open(win.tasks.find(t => t.id === id)); wait(200) }
        function ed() { return taskPage.made().noteWrite.editor }
        // Past the editor's save delay, and its save answered
        function settle() { wait(1200); until(() => !ed().busy); wait(300) }
        function go() {
            try { steps() } catch (e) { out.error = String(e) + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        function steps() {
            until(() => win.whole && !reads.listing)

            // A note only looked at isn't written: the spaces and lines at its end stay
            const before = kept(ids.untouched).note
            open(ids.untouched)
            wait(1500)
            out.untouched = [before, kept(ids.untouched).note === before]

            // A step, after another before it was removed
            open(ids.steps)
            real(["step", "--json", "--remove", "1", ids.steps])
            taskPage.made().tickStep(1, true)
            until(() => !cli.busy)
            out.steps = kept(ids.steps).steps.map(s => s.text + (s.done ? " done" : ""))

            // A newline typed at its end is saved as typed (#5003: no strip)
            open(ids.note)
            taskPage.editNote()
            ed().insert("\n")
            settle()
            out.newline = kept(ids.note).note

            // A click outside the note (the conversation's side) takes the keys out of it, saving what was written
            // at once, and the window's keys work again: j isn't typed into the note
            ed().insert("x")
            mouseClick(keyRoot, keyRoot.width - 60, keyRoot.height / 2)
            out.clicked = [ed().focused, keyRoot.activeFocus]
            until(() => !ed().busy && !ed().dirty)
            out.clickSaved = kept(ids.note).note
            keyClick(Qt.Key_J)
            out.afterJ = ed().text === out.clickSaved
            open(ids.note)
            taskPage.editNote()
            ed().edit([[ed().text.length - 1, -1]], -1)     // the x out again
            settle()

            // ⌘S saves at once, takes the keys out of the note, and j moves in the window (#5015)
            taskPage.editNote()
            ed().insert("s")
            const typed = ed().text
            keyClick(Qt.Key_S, Qt.ControlModifier)
            out.saveKey = [ed().focused, keyRoot.activeFocus, ed().busy]    // busy: saving already, before the delay
            until(() => !ed().busy && !ed().dirty)
            out.saveKept = kept(ids.note).note === typed
            keyClick(Qt.Key_J)
            out.saveJ = ed().text === typed
            open(ids.note)
            taskPage.editNote()
            ed().edit([[ed().text.indexOf("s"), -1]], -1)
            settle()

            // Added to by a session while it is written: merged in, and the field shows it
            ed().edit([[0, -3], [0, "ONE"]], -1)
            real(["edit", "--json", "--note-append", "log", ids.note])
            settle()
            until(() => ed().text === kept(ids.note).note)
            out.added = kept(ids.note).note
            out.shown = ed().text

            // The same line changed: held as a conflict, nothing written over theirs
            ed().edit([[0, -3], [0, "mine"]], -1)
            real(["edit", "--json", "--note", "theirs\ntwo", ids.note])
            settle()
            until(() => ed().conflicted)
            out.clash = [ed().conflicted, kept(ids.note).note]
            // Kept with its task while another is open, and a conflict again once back
            open(ids.steps)
            out.draft = !!taskPage.made().noteDrafts[ids.note]
            open(ids.note)
            settle()
            until(() => ed().conflicted)
            out.again = [ed().conflicted, ed().text]
            real(["edit", "--json", "--note-append", "late", ids.note])
            wait(500)
            ed().keepMine()
            settle()
            out.mine = kept(ids.note).note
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

    def write(self, i, text, *args, code=0):
        r = subprocess.run([sys.executable, str(HERE / "cli.py"), "note", "--json", "write", *args, i], env=self.env,
                           input=text, capture_output=True, text=True)
        self.assertEqual(r.returncode, code, r.stderr)
        return json.loads(r.stdout) if code == 0 else r.stderr

    def test_note_write_command(self):
        """`tasks note write` (#5003): as given, checked, merged from its base, or refused with exit 3"""
        i = self.add("t", "one\ntwo")
        md5 = lambda t: hashlib.md5(t.encode()).hexdigest()
        r = self.write(i, "one\ntwo\n", "--md5", md5("one\ntwo\n"), "--expect", md5("one\ntwo"))
        self.assertEqual((r["text"], r["md5"], r["id"]), ("one\ntwo\n", md5("one\ntwo\n"), "#1"))
        self.write(i, "cut", "--md5", md5("cut short"), code=1)
        self.write(i, "x", "--expect", md5("old"), code=3)
        self.cli("edit", "--note-append", "log", i)
        both = json.dumps({"text": "ONE\ntwo\n", "base": "one\ntwo\n"})
        self.assertEqual(self.write(i, both, "--with-base")["text"], "ONE\ntwo\n\nlog\n")    # its newline kept
        clash = json.dumps({"text": "mine\ntwo\n\nlog", "base": "one\ntwo\n\nlog\n"})
        self.write(i, clash, "--with-base", code=3)
        self.assertEqual(self.cli("show", i)["note"], "ONE\ntwo\n\nlog\n")
        # A conflict's text kept: a task inside, the text its note
        r = subprocess.run([sys.executable, str(HERE / "cli.py"), "note", "--json", "create", "--parent", i, "Note of #1"],
                           env=self.env, input="mine", capture_output=True, text=True, check=True)
        made = json.loads(r.stdout)
        dash = subprocess.run([sys.executable, str(HERE / "cli.py"), "note", "--json", "create", "--parent", i, "x"],
                              env=self.env, input="---\nfoo", capture_output=True, text=True)
        self.assertEqual(dash.returncode, 0, dash.stderr)
        self.assertEqual((made["id"], made["title"], made["parent"]), ("#2", "Note of #1", self.cli("show", i)["id"]))
        self.assertEqual(self.cli("show", "2")["note"], "mine")
        self.assertEqual(self.cli("show", "3")["note"], "---\nfoo")
        mine = json.dumps({"text": "mine\ntwo\n\nlog", "base": "ONE\ntwo\n\nlog\n"})
        self.cli("edit", "--note", "theirs\ntwo\n\nlog\n\nlate", i)
        self.assertEqual(self.write(i, mine, "--with-base", "--keep-mine")["text"], "mine\ntwo\n\nlog\n\nlate")
        # The files named once the note is left: a file named in it, and not before, kept as the user's given (#4624)
        f = self.tmp / "given.txt"
        f.write_text("x")
        self.cli("note", "given", i, stdin=json.dumps({"before": "a", "text": f"a\n[File: {f}]"}))
        given = json.loads((self.tmp / "state/nightdrive/tasks/files-given.json").read_text())
        self.assertIn(str(f), [p for ps in given.values() for p in ps])

    @unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
    def test_window(self):
        ids = {"untouched": self.add("untouched", "x"), "steps": self.add("steps", "x"),
               "note": self.add("note", "one\ntwo")}
        self.cli("note", "write", ids["untouched"], stdin="x\n\n- [ ] a  \n\n")      # spaces at its end, as typed
        for s in ("first", "second", "third"):
            self.cli("edit", "--step", s, ids["steps"])
        self.env["IDS"] = json.dumps(ids)
        app = window(self.tmp, DRIVER, CLI, "import QtTest\n")
        run = subprocess.run(["qs", "-p", str(app)], env=self.env, capture_output=True, text=True, timeout=120)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        self.assertTrue(found, "The window didn't run:\n" + log[-4000:])
        self.assertEqual(json.loads(found[1]), {
            "untouched": ["x\n\n- [ ] a  \n\n", True], "steps": ["second done", "third"], "newline": "one\ntwo\n", "clicked": [False, True], "clickSaved": "one\ntwo\nx", "afterJ": True,
            "saveKey": [False, True, True], "saveKept": True, "saveJ": True,
            "added": "ONE\ntwo\n\nlog\n", "shown": "ONE\ntwo\n\nlog\n",
            "clash": [True, "theirs\ntwo"], "draft": True, "again": [True, "mine\ntwo\n\nlog\n"],
            "mine": "mine\ntwo\n\nlate\n"}, log[-1500:])


if __name__ == "__main__":
    unittest.main()
