#!/usr/bin/env python3
"""A due changed in the window leaves the list where it is (#4939):
`.github/ci/check.py --test plugins/tasks/lib/due_stay_test.py`.

The picked row followed its task to where the new due put it (the pick was kept by its id, #4766), and the list scrolled
after it: moving today's tasks one by one to later days lost the place each time. Now the scroll stays and the picked
row goes to the task that takes the moved one's place, the one before when it was the last. The whole window
(app/shell.qml) runs in Quickshell offscreen on 30 tasks due today, and each way a due changes is tried on the third row
in sight: the due menu and picker (edits.save), Later and its z key, the marked tasks' due, No due, and a task's own
window; in Upcoming and the project's view, where the task stays in sight, too (these failed before)."""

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
    Timer { running: true; interval: 100; onTriggered: tc.go() }
    TestCase {
        id: tc; when: false; name: "duestay"; parent: keyRoot
        property var out: ({})
        function until(f) { const end = Date.now() + 60000; while (!f() && Date.now() < end) wait(30); return !!f() }
        function lv() { return taskList.listView }
        function view(kind) { win.source = win.sources.findIndex(s => s.kind === kind); until(() => win.view.kind === kind); wait(300) }
        function tomorrow() {
            const d = new Date(win.today + "T12:00"); d.setDate(d.getDate() + 1)
            return Qt.formatDate(d, "yyyy-MM-dd")
        }
        function due(id) { const t = win.tasks.find(x => x.id === id); return t ? (t.due || "") : "?" }
        // The row r picked by the keys, then act(task) changes its due; what is picked and the scroll once it is read
        function tryIt(name, r, act) {
            win.current = r; win.keys = true; wait(200)
            const t = win.shown[r], y = lv().contentY
            const want = (win.shown[r + 1] || win.shown[r - 1]).title
            act(t)
            const read = until(() => due(t.id) !== (t.due || ""))
            wait(400)
            const now = win.shown[win.current]
            out[name] = { read: read, moved: t.title, picked: now ? now.title : null, want: want,
                          scrolled: Math.round(lv().contentY - y), keys: win.keys, atEnd: lv().atYEnd }
        }
        function first() { return lv().indexAt(20, lv().contentY + 5) }
        function go() {
            try { steps() } catch (e) { out.error = String(e) + " " + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        function steps() {
            until(() => win.opened)
            view("today")
            until(() => win.shown.length === 30)
            out.rows = win.shown.length
            out.height = Math.round(lv().height)
            const h = lv().itemAtIndex(0).height
            lv().contentY = h * 3; wait(200)
            out.top = first()
            const r = () => first() + 2
            tryIt("save", r(), t => taskEdits.save(t, { day: tomorrow(), time: "" }))
            // A key goes on from the row picked instead
            const was = win.shown[win.current].title
            keyClick(Qt.Key_J, Qt.NoModifier); wait(200)
            out.afterKey = [was, win.shown[win.current].title]
            tryIt("later", r(), t => taskEdits.later(t, "tomorrow"))
            tryIt("keyZ", r(), t => keyClick(Qt.Key_Z))
            tryIt("marked", r(), t => taskEdits.setDueAll([t], { day: tomorrow(), time: "" }))
            tryIt("noDue", r(), t => taskEdits.clearDue(t))
            tryIt("ownWindow", r(), t => {
                taskWindows.open(t)
                const w = taskWindows.windows[taskWindows.windows.length - 1]
                until(() => w.openTask)
                w.pressing.pressed({ key: Qt.Key_Z, text: "z", modifiers: 0, isAutoRepeat: false })
            })
            if (taskWindows.count) taskWindows.windows[0].visible = false
            // The last row: the one before it takes the pick
            lv().positionViewAtEnd(); wait(200)
            tryIt("last", win.shown.length - 1, t => taskEdits.save(t, { day: tomorrow(), time: "" }))
            // Upcoming: the moved task stays in sight, under Tomorrow; the list doesn't go after it
            view("upcoming")
            lv().contentY = h * 3; wait(200)
            tryIt("upcoming", r(), t => taskEdits.save(t, { day: tomorrow(), time: "" }))
            // The project's own view, where it goes down among tomorrow's
            win.source = win.sources.findIndex(s => s.kind === "list" && s.name === "Main")
            until(() => win.view.kind === "list"); wait(300)
            lv().contentY = h * 3; wait(200)
            tryIt("project", r(), t => taskEdits.later(t, "tomorrow"))
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class DueStay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            app = window(tmp, DRIVER, (HERE / "cli.py").read_text(), "import QtTest\n")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_TASKS_DIR=str(tmp / "tasks"),
                       XDG_STATE_HOME=str(tmp / "state"))

            def cli(*args):
                r = subprocess.run([sys.executable, str(HERE / "cli.py"), args[0], "--json", *args[1:]], env=env,
                                   capture_output=True, text=True, check=True)
                return json.loads(r.stdout)
            ids = [cli("add", "--list", "Main", "--due", "today", f"t{n:02}")["id"] for n in range(1, 31)]
            # Places of their own, in this order: those made within a second have none but their UIDs
            for first, then in zip(ids, ids[1:]):
                cli("move", "--after", first, "--", then)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=150)
        cls.log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", cls.log)
        if not found:
            raise AssertionError("The window didn't run:\n" + cls.log[-4000:])
        cls.r = json.loads(found.group(1))

    def stays(self, name):
        got = self.r.get(name)
        self.assertTrue(got and got["read"], (name, self.r, self.log[-1500:]))
        self.assertEqual((got["picked"], got["scrolled"], got["keys"]), (got["want"], 0, True), (name, got))

    def test_the_list_can_scroll(self):
        self.assertEqual(self.r["rows"], 30)
        self.assertGreater(self.r["top"], 0, self.r)

    def test_each_way_leaves_the_scroll_and_picks_the_next(self):
        for name in ("save", "later", "keyZ", "marked", "noDue", "ownWindow"):
            with self.subTest(name):
                self.stays(name)

    def test_the_last_one_picks_the_one_before(self):
        # The list was at its end, which comes a row nearer as the row goes: it stays at its end
        got = self.r["last"]
        self.assertEqual((got["read"], got["picked"], got["atEnd"]), (True, got["want"], True), got)

    def test_upcoming_and_the_project_do_not_follow_the_task(self):
        for name in ("upcoming", "project"):
            with self.subTest(name):
                self.stays(name)

    def test_a_key_moves_on_from_there(self):
        was, now = self.r["afterKey"]
        self.assertEqual(now, "t%02d" % (int(was[1:]) + 1), self.r)


if __name__ == "__main__":
    unittest.main()
