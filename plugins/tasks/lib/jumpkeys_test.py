#!/usr/bin/env python3
"""⌘K from a message field (#5648): `.github/ci/check.py --test plugins/tasks/lib/jumpkeys_test.py`.

The whole window (app/shell.qml) runs in Quickshell offscreen, with QtTest's keys sent to the window as the user's are:
- In the PM's field, with words written, ⌘K (Ctrl or Meta: Hyprland and keyd send either) opens the jumper and leaves
  the words; Esc gives the keys back to the field, the words still there.
- A task's number typed in the jumper and ⏎ opens that task, the keys the window's.
- In a task's message field ⌘K opens the jumper too; in its note, being written, ⌘K is the note's link (no jumper).
Offscreen's keys are Qt's Windows scheme, where a TextEdit leaves Ctrl+K alone; on the desktop (X11 scheme) it deletes
to the line's end and keeps the key, which the field's appKey (Thread.qml) now takes first."""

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

# In cli.py's place: the real one, but the project's PM has a session (its field as the user has it)
CLI = r"""
import json, os, subprocess, sys
args = sys.argv[1:]
if args[:3] == ["pm", "--json", "show"]:
    print(json.dumps({"session": "s-" + args[-1], "name": "PM", "thread": []}))
    sys.exit(0)
sys.exit(subprocess.run([sys.executable, os.environ["REAL_CLI"]] + args).returncode)
"""

DRIVER = r"""
    Timer { running: true; interval: 100; onTriggered: tc.go() }
    TestCase {
        id: tc; when: false; name: "jumpkeys"; parent: keyRoot
        property var out: ({})
        function until(f) { const end = Date.now() + 60000; while (!f() && Date.now() < end) wait(30); return !!f() }
        function focused() { return keyRoot.Window.activeFocusItem }
        function typeIn(s) { for (const ch of s) keyClick(ch) }
        function go() {
            try { steps() } catch (e) { out.error = String(e) + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        function steps() {
            until(() => win.whole)
            win.pickSource(win.sources.findIndex(s => s.kind === "list" && s.name === "Plain"))
            until(() => pmPane.made().readFor === pmPane.listId && pmPane.listId !== "")
            wait(300)
            win.pane = "list"
            win.keysBack()
            keyClick(Qt.Key_M)
            typeIn("hello world")
            keyClick(Qt.Key_Home)
            const field = focused()
            out.typing = [pmPane.typing, pmPane.made().draft]

            keyClick(Qt.Key_K, Qt.ControlModifier)
            out.ctrlK = [jumpMenu.shown, pmPane.made().draft]
            keyClick(Qt.Key_Escape)
            wait(100)               // AppMenu gives the keys back a moment later (Qt.callLater)
            out.esc = [jumpMenu.shown, focused() === field, pmPane.typing, pmPane.made().draft]

            // Meta as ⌘ too; the number and ⏎ open the task
            keyClick(Qt.Key_K, Qt.MetaModifier)
            out.metaK = jumpMenu.shown
            typeIn(String(NUMBER))
            keyClick(Qt.Key_Return)
            until(() => !!win.openTask)
            wait(100)
            out.opened = [jumpMenu.shown, win.openTask ? win.openTask.number : 0, focused() === keyRoot]

            // The task's message field: ⌘K there too, and Esc back to it
            taskPage.focusMessage()
            wait(50)
            const msg = focused()
            typeIn("x")
            keyClick(Qt.Key_K, Qt.ControlModifier)
            out.pageK = jumpMenu.shown
            keyClick(Qt.Key_Escape)
            wait(100)
            out.pageEsc = [jumpMenu.shown, focused() === msg, msg.text]
            keyClick(Qt.Key_Escape)

            // The note being written: ⌘K is its link, the jumper stays shut
            win.editNote(win.openTask)
            until(() => taskPage.writing)
            out.writing = taskPage.writing
            keyClick(Qt.Key_K, Qt.ControlModifier)
            wait(100)
            out.noteK = jumpMenu.shown
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class JumpKeys(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_TASKS_DIR=str(tmp / "tasks"),
                       XDG_STATE_HOME=str(tmp / "state"), REAL_CLI=str(HERE / "cli.py"))

            def cli(*args):
                r = subprocess.run([sys.executable, str(HERE / "cli.py"), args[0], "--json", *args[1:]], env=env,
                                   capture_output=True, text=True, check=True)
                return json.loads(r.stdout)
            added = [cli("add", "--list", "Plain", "Plain " + x) for x in "ab"]
            cls.number = added[-1]["number"]
            lists = {x["name"]: x["id"] for x in cli("list", "--view", "all")["lists"]}
            cli("list-pin", "--", lists["Plain"])
            app = window(tmp, DRIVER.replace("NUMBER", str(cls.number)), CLI, "import QtTest\n")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=150)
        cls.log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", cls.log)
        if not found:
            raise AssertionError("The window didn't run:\n" + cls.log[-4000:])
        cls.r = json.loads(found.group(1))

    def same(self, **want):
        self.assertEqual({k: self.r.get(k) for k in want}, want, (self.r, self.log[-1500:]))

    def test_cmd_k_in_the_pm_field_opens_the_jumper_and_esc_goes_back(self):
        self.same(error=None, typing=[True, "hello world"], ctrlK=[True, "hello world"],
                  esc=[False, True, True, "hello world"])

    def test_a_number_and_return_open_the_task(self):
        self.same(metaK=True, opened=[False, self.number, True])

    def test_the_task_page_field_too(self):
        self.same(pageK=True, pageEsc=[False, True, "x"])

    def test_the_note_keeps_cmd_k_for_its_link(self):
        self.same(writing=True, noteK=False)


if __name__ == "__main__":
    unittest.main()
