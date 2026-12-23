#!/usr/bin/env python3
"""A read in the middle of a drag or a pick acts on no other task (#4766):
`.github/ci/check.py --test plugins/tasks/lib/drag_test.py`.

The whole window (app/shell.qml) runs in Quickshell offscreen on tasks of its own, with QtTest's mouse. New rows set
while one was dragged destroyed it, which Qt may give as its drop (a move of whatever was in its place, before the
button was let go) or never end. And the picked row was a place, so a task added above it left the next key on the one before."""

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

# In cli.py's place: the real one, with each change written down, and a move failing while the file FAIL is there
CLI = r"""
import json, os, subprocess, sys
args = sys.argv[1:]
# A batch (#4940) is written down as the changes it makes, each as its own command was
given = sys.stdin.read() if args[0] == "batch" else None
for one in json.loads(given) if given else [args]:
    if args[0] == "batch":
        one = one[:-1] + ["--json", one[-1]]
    if one[0] in ("move", "edit", "list-pin"):
        with open(os.environ["CALLS"], "a") as f:
            f.write(" ".join(one) + "\n")
if args[0] == "move" and os.path.exists(os.environ["FAIL"]):
    sys.exit("no room on the disk")
sys.exit(subprocess.run([sys.executable, os.environ["REAL_CLI"]] + args, input=given, text=True).returncode)
"""

DRIVER = r"""
    FileView { id: calls; path: Quickshell.env("CALLS"); blockLoading: true; printErrors: false }
    Timer { running: true; interval: 100; onTriggered: tc.go() }
    TestCase {
        id: tc; when: false; name: "drag"; parent: keyRoot
        property var ids: JSON.parse(Quickshell.env("IDS"))
        property var out: ({})
        function until(f) { const end = Date.now() + 60000; while (!f() && Date.now() < end) wait(30); return !!f() }
        function said() { calls.reload(); return calls.text().split("\n").filter(x => x) }
        function real(args) { Quickshell.execDetached(["python3", Quickshell.env("REAL_CLI")].concat(args)) }
        function titles(rows) { return rows.map(t => t.title).join(" ") }
        function has(title) { return win.tasks.some(t => t.title === title) }
        function names() { return titles(win.shown) }
        function at(id) { return win.shown.findIndex(t => t.id === id) }
        function row(id) { return taskList.listView.itemAtIndex(at(id)) }
        function project(name) { return win.sources.findIndex(s => s.kind === "list" && s.name === name) }
        function descend(item, test) {
            if (test(item)) return item
            for (const x of item.children) { const f = descend(x, test); if (f) return f }
            return null
        }
        function inner(title) { return descend(taskPage, x => x.visible && x.modelData && x.modelData.title === title && x.st !== undefined) }
        function innerBox() { let x = inner("i1"); while (x && x.arranged === undefined) x = x.parent; return x }
        property point last
        function to(x, y) { last = Qt.point(x, y); mouseMove(keyRoot, x, y, 20, Qt.LeftButton) }
        // Pressed on item, and moved by dy in steps: the drag has begun
        function grab(item, dy) {
            const p = item.mapToItem(keyRoot, 90, item.height / 2)
            mousePress(keyRoot, p.x, p.y)
            for (let i = 1; i <= 6; i++) to(p.x, p.y + dy * i / 6)
        }
        function release() { mouseRelease(keyRoot, last.x, last.y) }
        // A change behind the window's back, time enough for it to be read; what was sent meanwhile
        function behind(args) { const n = said().length; real(args); wait(1500); return said().slice(n) }

        function go() {
            try { steps() } catch (e) { out.error = String(e) + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        function steps() {
            until(() => win.opened)
            win.pickSource(project("Main")); wait(300)
            out.start = names()

            // The picked row stays on its task
            win.moveTo(at(ids.b))
            real(["move", "--json", "--before", ids.a, "--", ids.d])
            out.moved = until(() => names() === "d a b c e")
            out.pick = win.picked().title
            win.moveTo(at(ids.b))
            real(["trash", "--json", ids.b])
            until(() => at(ids.b) < 0)
            out.gone = win.picked().title

            // Dragged: d below a. Another comes above it meanwhile
            let n = said().length
            grab(row(ids.d), row(ids.a).height * 1.4)
            out.dragging = win.dragging && reorder.dragging
            out.during = behind(["move", "--json", "--before", ids.d, "--", ids.e])
            out.still = reorder.dragging && names() === "d a c e"
            release()
            out.dropped = until(() => said().length > n) && said().slice(n)
            out.after = until(() => names() === "e a d c")

            // Over a project in the sidebar, not let go; then let go there
            n = said().length
            grab(row(ids.a), 30)
            const other = side.mapToItem(keyRoot, 60, 0)
            for (let y = 60; y < 700 && !(taskDrag.target && taskDrag.target.name === "Other"); y += 8) to(other.x, y)
            out.over = taskDrag.target ? taskDrag.target.name : ""
            out.overDuring = behind(["edit", "--json", "--title=C", ids.c])
            release()
            out.toProject = until(() => said().length > n) && said().slice(n)
            out.readAfter = until(() => names() === "e d C")

            // The rows replaced all the same (another view by a key): the drag ends with nothing moved
            n = said().length
            grab(row(ids.e), row(ids.d).height * 1.4)
            win.source = win.sources.findIndex(s => s.kind === "today"); wait(100)
            release(); wait(300)
            out.otherView = said().length - n
            out.letGo = !win.dragging
            win.pickSource(project("Main")); wait(200)

            // The dragged row gone from the list alone (scrolled far away): the button let go ends it
            grab(row(ids.e), row(ids.d).height * 1.4)
            taskList.listView.model = []; wait(100)
            out.lostHeld = win.dragging
            release(); wait(100)
            out.lostLetGo = !win.dragging && !reorder.dragging
            taskList.listView.model = win.shown; wait(100)
            out.lostSent = said().length - n

            // A pinned project
            n = said().length
            const pins = () => win.sources.filter(s => s.pinned > 0).map(s => s.name).join(" ")
            out.pins = pins()
            const nav = descend(side, x => x.modelData && x.modelData.name === "Main" && x.box !== undefined).box
            grab(nav, nav.height * 1.3)
            out.pinDragging = side.dragging
            out.pinDuring = behind(["add", "--json", "--list", "Other", "more"])
            out.pinStill = side.dragging && !has("more")
            release()
            out.pinDropped = until(() => said().length > n) && said().slice(n)
            out.pinsAfter = until(() => pins() === "Other Main")

            // Tasks inside
            win.open(win.tasks.find(t => t.id === ids.d)); wait(400)
            n = said().length
            grab(inner("i1"), 70)
            out.innerDragging = win.dragging
            out.innerDuring = behind(["move", "--json", "--before", ids.i1, "--", ids.i4])
            out.innerStill = win.dragging && titles(innerBox().rows) === "i1 i2 i3 i4"
            release()
            out.innerDropped = until(() => said().length > n) && said().slice(n)
            out.innerAfter = until(() => titles(innerBox().rows) === "i4 i2 i1 i3")

            // The page closed under a drag, and the sidebar's rows replaced
            n = said().length
            grab(inner("i1"), 70)
            win.openId = ""; wait(100)
            out.pageClosed = !win.dragging
            release(); wait(100)
            grab(descend(side, x => x.modelData && x.modelData.name === "Other" && x.box !== undefined).box, 50)
            out.pinAgain = win.dragging
            win.lists = win.lists.slice(); wait(100)
            out.pinReplaced = !win.dragging
            release(); wait(300)
            out.replacedSent = said().length - n
            win.open(win.tasks.find(t => t.id === ids.d)); wait(400)

            // One that fails goes back
            Quickshell.execDetached(["touch", Quickshell.env("FAIL")]); wait(300)
            grab(inner("i4"), 70); release()
            out.failShows = titles(innerBox().rows)
            out.failBack = until(() => titles(innerBox().rows) === "i4 i2 i1 i3")

            // Quick tasks' pick
            quickData.all = [{ id: "x" }, { id: "y" }]
            quickData.current = 1
            quickData.all = [{ id: "new" }, { id: "x" }, { id: "y" }]
            out.quick = quickData.picked().id
            quickData.all = [{ id: "new" }, { id: "x" }]
            out.quickGone = quickData.picked().id
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Drag(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            app = window(tmp, DRIVER, CLI, "import QtTest\n")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_TASKS_DIR=str(tmp / "tasks"),
                       XDG_STATE_HOME=str(tmp / "state"), REAL_CLI=str(HERE / "cli.py"), CALLS=str(tmp / "calls"),
                       FAIL=str(tmp / "fail"))
            (tmp / "calls").write_text("")

            def cli(*args):
                r = subprocess.run([sys.executable, str(HERE / "cli.py"), args[0], "--json", *args[1:]], env=env,
                                   capture_output=True, text=True, check=True)
                return json.loads(r.stdout)
            ids = {x: cli("add", "--list", "Main", x)["id"] for x in "abcde"}
            cli("add", "--list", "Other", "o")
            for x in ("i1", "i2", "i3", "i4"):
                ids[x] = cli("add", "--parent", ids["d"], x)["id"]
            # Places of their own: those made within a second have none but their UIDs
            for first, then in zip("abcd", "bcde"):
                cli("move", "--after", ids[first], "--", ids[then])
            lists = {x["name"]: x["id"] for x in cli("list", "--view", "all")["lists"]}
            for name in ("Main", "Other"):
                cli("list-pin", "--", lists[name])
            env["IDS"] = json.dumps(ids)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=150)
        cls.ids, cls.lists, cls.log = ids, lists, run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", cls.log)
        if not found:
            raise AssertionError("The window didn't run:\n" + cls.log[-4000:])
        cls.r = json.loads(found.group(1))

    def same(self, **want):
        self.assertEqual({k: self.r.get(k) for k in want}, want, (self.r, self.log[-1500:]))

    def test_the_pick_stays_on_its_task(self):
        self.same(start="a b c d e", moved=True, pick="b", gone="c")

    def test_a_read_waits_for_the_drop(self):
        self.same(dragging=True, during=[], still=True, after=True,
                  dropped=[f"move --json --before {self.ids['c']} -- {self.ids['d']}"])

    def test_a_project_the_pointer_is_over_gets_nothing_before_the_drop(self):
        self.same(over="Other", overDuring=[], readAfter=True,
                  toProject=[f"edit --list={self.lists['Other']} --json {self.ids['a']}"])

    def test_rows_replaced_all_the_same_move_nothing(self):
        self.same(otherView=0, letGo=True, pageClosed=True, pinAgain=True, pinReplaced=True, replacedSent=0)

    def test_a_drag_whose_row_is_gone_holds_no_read_after_it(self):
        self.same(lostHeld=True, lostLetGo=True, lostSent=0)

    def test_a_pinned_project(self):
        self.same(pins="Main Other", pinDragging=True, pinDuring=[], pinStill=True, pinsAfter=True,
                  pinDropped=[f"list-pin --json --after {self.lists['Other']} -- {self.lists['Main']}"])

    def test_tasks_inside(self):
        self.same(innerDragging=True, innerDuring=[], innerStill=True, innerAfter=True,
                  innerDropped=[f"move --json --before {self.ids['i3']} -- {self.ids['i1']}"])

    def test_a_failed_move_inside_goes_back(self):
        self.same(failShows="i2 i4 i1 i3", failBack=True)

    def test_quick_tasks_pick_stays_on_its_row(self):
        self.same(quick="y", quickGone="x")


if __name__ == "__main__":
    unittest.main()
