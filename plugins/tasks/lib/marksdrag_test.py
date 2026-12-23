#!/usr/bin/env python3
"""A marked task dragged takes the other marked ones along (#4857): `.github/ci/check.py --test
plugins/tasks/lib/marksdrag_test.py`.

The whole window (app/shell.qml) runs in Quickshell offscreen on tasks of its own, with QtTest's mouse, as drag_test.py.
Dropped on another project in the sidebar, the marked tasks all go there, in their order, with the tasks inside them,
and one ⌘Z brings them all back; a task that isn't marked goes alone, and ⌘Z pressed before its move has answered
undoes it, not a change made after it. Dropped in the list, the marked ones move together to the gap, and one ⌘Z puts them back too."""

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

# In cli.py's place: the real one, with each change written down
CLI = r"""
import json, os, subprocess, sys
args = sys.argv[1:]
# A batch (#4940) is written down as the changes it makes, each as its own command was
given = sys.stdin.read() if args[0] == "batch" else None
for one in json.loads(given) if given else [args]:
    if args[0] == "batch":
        one = one[:-1] + ["--json", one[-1]]
    # b's move answers late, as on a slow machine (GitHub's, #5061), once the window has had its ⌘Z and e's move
    # after it (CALLS.go): the ⌘Z waits for b's and undoes it, not the change before nor e's
    if one[0] == "edit" and json.loads(os.environ["IDS"])["b"] in one:
        import time
        for _ in range(600):
            if os.path.exists(os.environ["CALLS"] + ".go"):
                break
            time.sleep(0.05)
    if one[0] in ("move", "edit", "restore"):
        with open(os.environ["CALLS"], "a") as f:
            f.write(" ".join(one) + "\n")
sys.exit(subprocess.run([sys.executable, os.environ["REAL_CLI"]] + args, input=given, text=True).returncode)
"""

DRIVER = r"""
    Timer { running: true; interval: 100; onTriggered: tc.go() }
    TestCase {
        id: tc; when: false; name: "marksdrag"; parent: keyRoot
        property var ids: JSON.parse(Quickshell.env("IDS"))
        property var out: ({})
        function until(f) { const end = Date.now() + 60000; while (!f() && Date.now() < end) wait(30); return !!f() }
        function names() { return win.shown.filter(t => !t.depth).map(t => t.title).join(" ") }
        function at(id) { return win.shown.findIndex(t => t.id === id) }
        function row(id) { return taskList.listView.itemAtIndex(at(id)) }
        function project(name) { return win.sources.findIndex(s => s.kind === "list" && s.name === name) }
        function show(name) { win.pickSource(project(name)); wait(300) }
        function mark(...titles) {
            markSet.clear()
            for (const t of win.shown) if (titles.indexOf(t.title) >= 0) markSet.set(t, true)
        }
        // Where i1 is: its project, and whether it is still inside d
        function i1() { const t = win.tasks.find(x => x.id === ids.i1); return t ? t.list + " " + (t.parent === ids.d) : "" }
        property point last
        function to(x, y) { last = Qt.point(x, y); mouseMove(keyRoot, x, y, 20, Qt.LeftButton) }
        function grab(item, dy) {
            const p = item.mapToItem(keyRoot, 90, item.height / 2)
            mousePress(keyRoot, p.x, p.y)
            for (let i = 1; i <= 6; i++) to(p.x, p.y + dy * i / 6)
        }
        function release() { mouseRelease(keyRoot, last.x, last.y) }
        // Dragged from the row onto the project in the sidebar, let go there
        function toProject(id, name) {
            grab(row(id), 30)
            const side0 = side.mapToItem(keyRoot, 60, 0)
            for (let y = 60; y < 700 && !(taskDrag.target && taskDrag.target.name === name); y += 8) to(side0.x, y)
            const over = taskDrag.target ? taskDrag.target.name : ""
            release()
            return over
        }

        function go() {
            try { steps() } catch (e) { out.error = String(e) + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        function steps() {
            until(() => win.opened)
            show("Main")
            out.start = names()

            // a c d marked, c dragged onto Other: all three go, d's i1 with it, the order kept
            mark("a", "c", "d")
            out.chip = (taskDrag.prepare(win.shown[at(ids.c)]), taskDrag.group(win.shown[at(ids.c)]).length)
            out.over = toProject(ids.c, "Other")
            out.moved = until(() => names() === "b e")
            out.marksAfter = markSet.count
            show("Other")
            out.other = names()
            out.i1 = i1()

            // One ⌘Z: all of them back in Main
            undoSteps.undo()
            show("Main")
            out.undone = until(() => names() === "a b c d e")
            out.i1Back = i1()

            // Marked ones elsewhere: b, not marked, goes alone. ⌘Z at once, before its move has answered
            mark("a", "c")
            toProject(ids.b, "Other")
            out.alone = until(() => names() === "a c d e")
            undoSteps.undo()
            // e dragged away after the ⌘Z, before b's move has answered: the ⌘Z is still b's, e stays in Other
            toProject(ids.e, "Other")
            Quickshell.execDetached(["touch", Quickshell.env("CALLS") + ".go"])
            out.aloneBack = until(() => names() === "a b c d")
            wait(300)
            undoSteps.undo()
            out.afterBack = until(() => names() === "a b c d e")
            wait(500)

            // In the list: a and c marked, c dragged below e: both go after it, a before c, one ⌘Z for both
            mark("a", "c")
            grab(row(ids.c), row(ids.e).y + row(ids.e).height * 0.9 - row(ids.c).y)
            out.reorderDragging = reorder.dragging
            release()
            out.reordered = names()
            wait(1500)
            out.reorderRead = names()
            undoSteps.undo()
            out.reorderBack = until(() => names() === "a b c d e")
            wait(500)
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class MarksDrag(unittest.TestCase):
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
            ids = {x: cli("add", "--list", "Main", x)["id"] for x in "abcde"}
            cli("add", "--list", "Other", "o")
            ids["i1"] = cli("add", "--parent", ids["d"], "i1")["id"]
            # Places of their own: those made within a second have none but their UIDs
            for first, then in zip("abcd", "bcde"):
                cli("move", "--after", ids[first], "--", ids[then])
            lists = {x["name"]: x["id"] for x in cli("list", "--view", "all")["lists"]}
            for name in ("Main", "Other"):
                cli("list-pin", "--", lists[name])
            env["IDS"] = json.dumps(ids)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=150)
            # Read here, not by the window: its FileView may give the file as it was a moment before
            calls = (tmp / "calls").read_text().split("\n")
        cls.ids, cls.lists, cls.log = ids, lists, run.stdout + run.stderr
        cls.calls = [" ".join(x.split()[:2]) if x.startswith("restore") else x for x in calls if x]
        found = re.search(r"RESULT (\{.*\})", cls.log)
        if not found:
            raise AssertionError("The window didn't run:\n" + cls.log[-4000:])
        cls.r = json.loads(found.group(1))

    def same(self, **want):
        self.assertEqual({k: self.r.get(k) for k in want}, want, (self.r, self.log[-1500:]))

    def test_the_marked_ones_go_to_the_project_in_their_order(self):
        self.same(start="a b c d e", chip=3, over="Other", moved=True, marksAfter=0, i1="Other true")
        # Among the project's own (o), each by its place in the order, which it takes along
        self.assertEqual(self.r.get("other").replace(" o", "").replace("o ", ""), "a c d", self.r)

    def test_one_undo_brings_them_all_back(self):
        self.same(undone=True, i1Back="Main true")

    def test_a_task_not_marked_goes_alone(self):
        self.same(alone=True, aloneBack=True, afterBack=True)

    def test_the_marked_ones_move_together_in_the_list(self):
        self.same(reorderDragging=True, reordered="b d e a c", reorderRead="b d e a c", reorderBack=True)

    def test_what_was_written(self):
        # Each ⌘Z restores every snapshot of its step: four, one, one, two
        ids, other = self.ids, f"edit --list={self.lists['Other']} --json "
        self.assertEqual(self.calls, [other + ids[x] for x in ("a", "c", "d", "i1")] + ["restore --json"] * 4
                         + [other + ids["b"], other + ids["e"], "restore --json", "restore --json",
                            f"move --json --after {ids['e']} -- {ids['a']}",
                            f"move --json --after {ids['a']} -- {ids['c']}"] + ["restore --json"] * 2, self.log[-1500:])


if __name__ == "__main__":
    unittest.main()
