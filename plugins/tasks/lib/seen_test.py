#!/usr/bin/env python3
"""Seen (#4941): `.github/ci/check.py --test plugins/tasks/lib/seen_test.py`.

A run that only checked upstream left its task open on purpose and sat in Needs you as Your turn, with Done as its only
way out. Seen, on the Needs you row and the task's page (Ctrl+⇧D), takes a reply or a turn that broke off out of Needs
you without touching the task: it stays open, its due as it was, and the run's next turn brings it back; Undo puts the
row back at once. A run whose task's due is ahead isn't in Needs you at all.

The whole window (app/shell.qml) runs in Quickshell offscreen, its tasks' runs written as runs.py keeps them (an end
event in runs/SID.jsonl). SEEN_SHOTS=DIR saves the Needs you view's pictures before and after Seen."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from window_run import window  # noqa: E402

DRIVER = r"""
    Timer { running: true; interval: 100; onTriggered: tc.go() }
    TestCase {
        id: tc; when: false; name: "seen"; parent: keyRoot
        property var out: ({})
        readonly property string shots: Quickshell.env("SEEN_SHOTS") || ""
        function until(f, n) { for (let i = 0; i < (n || 250) && !f(); i++) wait(20); return !!f() }
        function find(item, test) {
            if (!item) return null
            if (test(item)) return item
            for (const ch of item.children) { const f = find(ch, test); if (f) return f }
            return null
        }
        function shot(name) {
            if (!shots) return
            let saved = false
            keyRoot.grabToImage(r => { r.saveToFile(shots + "/" + name + ".png"); saved = true })
            until(() => saved, 50)
        }
        function titles() { return win.shown.map(t => t.title).sort() }
        function byTitle(s) { return win.tasks.find(t => t.title === s) }
        function seenButton(root) {
            return find(root, i => i.label === "Seen" && i.glyph === "eye" && i.visible && i.width > 0)
        }
        function go() {
            try { steps() } catch (e) { out.error = String(e) + " " + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        function steps() {
            until(() => win.opened && win.tasks.length === 4)
            until(() => Object.keys(win.runs).length === 4)
            win.source = win.sources.findIndex(s => s.kind === "needs"); until(() => win.view.kind === "needs")
            until(() => win.shown.length === 2)
            wait(300)
            out.needs = titles()
            shot("before")
            // The row's Seen
            const row = find(taskList, i => i.task !== undefined && i.task.title === "Checked upstream" && i.seeable !== undefined)
            const button = seenButton(row)
            out.rowButton = !!button
            if (!button) return
            mouseClick(button)
            out.leftAt = until(() => !win.shown.some(t => t.title === "Checked upstream"))
            until(() => toast.action === "Undo")
            out.toast = toast.text
            wait(300)
            shot("after")
            // Its Undo puts it back
            toast.act()
            out.undone = until(() => win.shown.some(t => t.title === "Checked upstream"))
            // Ctrl+⇧D on the picked row does the same
            win.keys = true
            win.moveTo(win.shown.findIndex(t => t.title === "Checked upstream"))
            wait(100)
            keyClick(Qt.Key_D, Qt.ControlModifier | Qt.ShiftModifier)
            out.keyLeft = until(() => !win.shown.some(t => t.title === "Checked upstream"))
            // ⌘Z takes it back too, once the command's step has come (the row leaves before it)
            until(() => undoSteps.steps.length === 1)
            undoSteps.undo()
            out.zBack = until(() => win.shown.length === 2)
            // On the marked rows: one batch, one Undo for them all
            win.marks.all(); wait(100)
            keyClick(Qt.Key_D, Qt.ControlModifier | Qt.ShiftModifier)
            out.marksLeft = until(() => win.shown.length === 0)
            until(() => undoSteps.steps.length === 1)
            out.marksToast = toast.text
            toast.act()
            out.marksBack = until(() => win.shown.length === 2)
            win.marks.clear(); wait(100)
            taskEdits.acknowledge(byTitle("Checked upstream"))
            until(() => win.shown.length === 1)
            // The page's Seen, on a turn that broke off (opening a page reads only a reply)
            win.open(byTitle("Broke off"))
            until(() => win.openTask && win.openTask.title === "Broke off")
            wait(300)
            const pageButton = seenButton(taskPage)
            out.pageButton = !!pageButton
            if (pageButton) mouseClick(pageButton)
            out.pageLeft = until(() => !Status.needsYou(byTitle("Broke off"), win.states[byTitle("Broke off").id], win.now))
            win.openId = ""
            until(() => win.shown.length === 0)
            out.empty = win.shown.length
            // The run's next turn brings it back: its end appended, as runs.py writes it
            nextTurn.command = ["sh", "-c", "printf '%s\\n' \"$1\" >> \"$2\"", "sh",
                                JSON.stringify({ type: "nightdrive_end", status: "done", at: Date.now() + 1000 }), Quickshell.env("SEEN_NEXT")]
            nextTurn.running = true
            out.back = until(() => win.shown.some(t => t.title === "Checked upstream"), 400)
            out.final = titles()
        }
    }
    Process {
        id: nextTurn
        onExited: win.load()
    }
}
"""


def cli(env, *args):
    r = subprocess.run([sys.executable, str(HERE / "cli.py"), args[0], "--json", *args[1:]], env=env,
                       capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def with_run(env, tmp, t, status, at):
    """A run that has ended on task t: its session on the task, its spec and its end as runs.py keeps them"""
    sid = str(uuid.uuid4())
    ics = next((tmp / "tasks").rglob(t["id"] + ".ics"))
    text = ics.read_bytes()      # as it is: read_text would turn its CRLF into LF
    ics.write_bytes(text.replace(b"\r\nEND:VTODO", f"\r\nX-NIGHTDRIVE-SESSION:{sid}\r\nEND:VTODO".encode(), 1))
    runs = tmp / "state/nightdrive/tasks/runs"
    runs.mkdir(parents=True, exist_ok=True)
    (runs / f"{sid}.json").write_text(json.dumps({"number": t["number"], "name": t["title"]}))
    (runs / f"{sid}.jsonl").write_text(json.dumps({"type": "nightdrive_turn", "at": at - 5000}) + "\n"
                                       + json.dumps({"type": "nightdrive_end", "status": status, "at": at}) + "\n")
    return runs / f"{sid}.jsonl"


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Seen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            app = window(tmp, DRIVER, (HERE / "cli.py").read_text(), "import QtTest\n")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_TASKS_DIR=str(tmp / "tasks"),
                       XDG_STATE_HOME=str(tmp / "state"), NIGHTDRIVE_TASKS_NO_SIGNALS="1")
            at = int(time.time() * 1000) - 60000
            today = date.today().isoformat()
            # Your turn, due today: in Needs you, Seen takes it out
            nxt = with_run(env, tmp, cli(env, "add", "--list", "Main", "--due", today, "Checked upstream"), "done", at)
            # A turn that broke off: in Needs you, its page's Seen
            with_run(env, tmp, cli(env, "add", "--list", "Main", "Broke off"), "error", at)
            # Ended with its due moved on: not in Needs you at all
            with_run(env, tmp, cli(env, "add", "--list", "Main", "--due", "2099-01-04", "Due ahead"), "done", at)
            with_run(env, tmp, cli(env, "add", "--list", "Main", "--due", "2099-01-04", "Finished ahead"), "done", at)
            env["SEEN_NEXT"] = str(nxt)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=150)
            cls.rows = {r["title"]: r for r in cli(env, "list", "--view", "all")["tasks"]}
            cls.today = today
        cls.log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", cls.log)
        if not found:
            raise AssertionError("The window didn't run:\n" + cls.log[-4000:])
        cls.r = json.loads(found.group(1))
        assert "error" not in cls.r, (cls.r, cls.log[-3000:])

    def test_needs_you_has_the_reply_and_the_broken_turn_not_the_due_ahead(self):
        self.assertEqual(self.r.get("needs"), ["Broke off", "Checked upstream"], self.r)

    def test_the_rows_seen_takes_it_out_and_undo_back(self):
        self.assertTrue(self.r.get("rowButton"), self.r)
        self.assertTrue(self.r.get("leftAt"), self.r)
        self.assertIn("Seen", self.r.get("toast", ""))
        self.assertTrue(self.r.get("undone"), self.r)

    def test_the_key_takes_it_out(self):
        self.assertTrue(self.r.get("keyLeft"), self.r)
        self.assertTrue(self.r.get("zBack"), self.r)

    def test_the_marked_ones_at_once_with_one_undo(self):
        self.assertTrue(self.r.get("marksLeft"), self.r)
        self.assertIn("2 tasks", self.r.get("marksToast", ""))
        self.assertTrue(self.r.get("marksBack"), self.r)

    def test_the_pages_seen_on_a_broken_turn(self):
        self.assertTrue(self.r.get("pageButton"), self.r)
        self.assertTrue(self.r.get("pageLeft"), self.r)
        self.assertEqual(self.r.get("empty"), 0, self.r)

    def test_the_next_turn_brings_it_back(self):
        self.assertTrue(self.r.get("back"), self.r)
        self.assertEqual(self.r.get("final"), ["Checked upstream"], self.r)

    def test_the_task_is_left_as_it_was(self):
        for title, due in (("Checked upstream", self.today), ("Broke off", None), ("Due ahead", "2099-01-04")):
            self.assertFalse(self.rows[title]["done"], title)
            self.assertEqual(self.rows[title]["due"], due, title)


if __name__ == "__main__":
    unittest.main()
