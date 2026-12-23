#!/usr/bin/env python3
"""⇧⏎ on the list's marked tasks starts them all (#5089): `.github/ci/check.py --test
plugins/tasks/lib/marksstart_test.py`.

The whole window (app/shell.qml) runs in Quickshell offscreen on tasks of its own, with QtTest's keys, as
marksdrag_test.py. `start` is a stand-in that only writes down what it was asked, so no Claude runs."""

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

# In cli.py's place: the real one, but a start is written down and answered; e's fails
CLI = r"""
import json, os, subprocess, sys
args = sys.argv[1:]
if args[0] == "start":
    ids = json.loads(os.environ["IDS"])
    name = next(n for n, i in ids.items() if i == args[-1])
    with open(os.environ["CALLS"], "a") as f:
        f.write(" ".join(args[:-1] + [name]) + "\n")
    if name == "e":
        sys.exit("No room for it.")
    print(json.dumps({"number": list(ids).index(name) + 1, "session": "s-" + name, "resumed": False}))
    sys.exit(0)
sys.exit(subprocess.run([sys.executable, os.environ["REAL_CLI"]] + args).returncode)
"""

DRIVER = r"""
    Timer { running: true; interval: 100; onTriggered: tc.go() }
    TestCase {
        id: tc; when: false; name: "marksstart"; parent: keyRoot
        property var out: ({})
        function until(f) { const end = Date.now() + 60000; while (!f() && Date.now() < end) wait(30); return !!f() }
        function press(key, text, mods) { return taskKeys.pressed({ key: key, text: text, modifiers: mods || 0, isAutoRepeat: false }) }
        function marks() { return markSet.tasks.map(t => t.title).join(" ") }
        function go() {
            try { steps() } catch (e) { out.error = String(e) + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        function steps() {
            until(() => win.opened)
            win.pickSource(win.sources.findIndex(s => s.kind === "list" && s.name === "Main"))
            wait(300)
            out.start = win.shown.map(t => t.title).join(" ")

            // s s s from the top: a b c marked, the picked row now d
            win.moveTo(0)
            for (let i = 0; i < 3; i++) press(Qt.Key_S, "s")
            out.marked = marks()
            out.picked = win.picked().title
            press(Qt.Key_Return, "\r", Qt.ShiftModifier)
            out.marksAfter = marks()
            out.pending = win.shown.filter(t => (win.states[t.id] || {}).pending).map(t => t.title).join(" ")
            until(() => !cli.busy)
            out.said = toast.text

            // d and e, whose start fails: d starts all the same, the toast names e
            markSet.clear()
            for (const t of win.shown) if (t.title === "d" || t.title === "e") markSet.set(t, true)
            press(Qt.Key_Return, "\r", Qt.ShiftModifier)
            until(() => !cli.busy)
            out.saidFailed = toast.text

            // One mark, the picked row another: the marked one
            markSet.clear()
            markSet.set(win.shown.find(t => t.title === "f"), true)
            win.moveTo(0)
            press(Qt.Key_Return, "\r", Qt.ShiftModifier)
            out.oneAfter = marks()
            until(() => !cli.busy)
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class MarksStart(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            app = window(tmp, DRIVER, CLI, "import QtTest\n")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_TASKS_DIR=str(tmp / "tasks"),
                       XDG_STATE_HOME=str(tmp / "state"), REAL_CLI=str(HERE / "cli.py"), CALLS=str(tmp / "calls"))
            (tmp / "calls").write_text("")

            def cli(*args):
                r = subprocess.run([sys.executable, str(HERE / "cli.py"), args[0], "--json", *args[1:]], env=env,
                                   capture_output=True, text=True, check=True)
                return json.loads(r.stdout)
            ids = {x: cli("add", "--list", "Main", x)["id"] for x in "abcdef"}
            # Places of their own: those made within a second have none but their UIDs
            for first, then in zip("abcde", "bcdef"):
                cli("move", "--after", ids[first], "--", ids[then])
            cli("list-pin", "--", next(x["id"] for x in cli("list", "--view", "all")["lists"] if x["name"] == "Main"))
            env["IDS"] = json.dumps(ids)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=150)
            cls.calls = (tmp / "calls").read_text().splitlines()
        cls.log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", cls.log)
        if not found:
            raise AssertionError("The window didn't run:\n" + cls.log[-4000:])
        cls.r = json.loads(found.group(1))

    def same(self, **want):
        self.assertEqual({k: self.r.get(k) for k in want}, want, (self.r, self.log[-1500:]))

    def test_each_marked_one_starts_once_in_order(self):
        self.same(start="a b c d e f", marked="a b c", picked="d")
        self.assertEqual(self.calls, ["start --json " + x for x in "abcdef"], self.log[-1500:])

    def test_the_marks_go_and_the_rows_show_it_at_once(self):
        self.same(marksAfter="", pending="a b c", said="Working on 3 tasks")

    def test_one_that_fails_leaves_the_others_started(self):
        self.same(saidFailed="Working on #4; #5: No room for it.")

    def test_one_mark_is_started_not_the_picked_row(self):
        self.same(oneAfter="")


if __name__ == "__main__":
    unittest.main()
