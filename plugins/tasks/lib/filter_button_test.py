#!/usr/bin/env python3
"""The type filter's button shows only while there is something to filter, and always in one place (#5052):
`.github/ci/check.py --test plugins/tasks/lib/filter_button_test.py`.

The whole window (app/shell.qml) runs in Quickshell offscreen on tasks of its own. The button was at the first heading's
right end, but in the page's header in a view without headings, an empty project too, where it had nothing to filter."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from window_run import window  # noqa: E402

DRIVER = r"""
    Timer { running: true; interval: 100; onTriggered: tc.go() }
    TestCase {
        id: tc; when: false; name: "filter"; parent: keyRoot
        property var out: ({})
        function until(f) { for (let i = 0; i < 200 && !f(); i++) wait(30); return !!f() }
        // Every button of the filter's in sight: by its glyph or its label
        function buttons(item, found) {
            for (const x of item.children) {
                if (!x.visible) continue
                if (x.glyph !== undefined && x.quiet !== undefined && (x.glyph === "list-filter" || /^Only /.test(x.label || ""))) found.push(x)
                buttons(x, found)
            }
            return found
        }
        // Its right top corner in the list, "" without one
        function place() {
            return buttons(taskList, []).map(b => { const p = b.mapToItem(taskList, b.width, 0)
                return Math.round(taskList.listView.width + taskList.listView.x - p.x) + "," + Math.round(p.y - taskList.listView.y) }).join(" ")
        }
        function view(kind, name) { win.pickSource(win.sources.findIndex(s => s.kind === kind && (!name || s.name === name))) }
        // At once, before a frame is drawn, and once settled
        function seen(kind, name) { view(kind, name); const now = place(); wait(150); return [now, place()] }
        function f() { keyClick("f"); wait(50); const on = kindMenu.shown; if (on) { keyClick(Qt.Key_Escape); wait(50) } return on }

        function go() {
            try { steps() } catch (e) { out.error = String(e) + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        function steps() {
            out.loading = taskList.loading ? place() : ""
            until(() => win.opened)
            const all = {}
            for (const k of ["needs", "today", "upcoming", "running", "done", "quick"]) all[k] = seen(k)
            all.full = seen("list", "Full")
            all.empty = seen("list", "Empty")
            out.places = all
            out.fEmpty = f()
            view("list", "Full"); wait(100)
            out.fFull = f()

            // The search: nothing asked, then found
            win.searching = true; win.query = ""; wait(100)
            out.blankSearch = place()
            win.query = "bug"; wait(100)
            out.search = place()
            win.closeSearch(); wait(100)

            // A filter that leaves nothing: it shows and comes off, in a view with headings and one without
            out.filtered = []
            for (const v of [["list", "Full"], ["list", "Empty"], ["today", ""]]) {
                view(v[0], v[1])
                win.setKindFilter("idea"); wait(100)
                out.filtered.push([win.shown.length, place(), f(), taskList.filterItem.visible])
                win.setKindFilter("")
            }
            view("quick"); win.setKindFilter("idea"); wait(100)
            out.quickFiltered = [place(), f()]
            win.setKindFilter("")

            // The first task comes and goes, in a view without headings: the list stays at its top
            view("needs"); wait(100)
            const was = win.tasks
            out.before = place()
            win.tasks = was.map((t, i) => i ? t : Object.assign({}, t, { waiting: "a word" }))
            out.first = [win.shown.length, place()]; wait(100); out.first.push(place())
            win.tasks = was
            out.last = [win.shown.length, place()]

            // Scrolled away: the menu opens at the list's top; ↑ to the first row brings the button back
            view("list", "Long"); wait(150)
            out.rows = win.shown.length
            win.moveTo(win.shown.length - 1); wait(100)
            const p = taskList.filterItem.mapToItem(taskList, 0, 0)
            out.away = [taskList.listView.contentY > 100, p.y >= taskList.listView.y && p.y < taskList.listView.y + 10]
            win.moveTo(0); wait(100)
            out.back = place()
            view("done"); wait(150)
            win.moveTo(win.shown.length - 1); wait(100)
            out.doneAway = taskList.listView.contentY > 100
            win.moveTo(0); wait(100)
            out.doneBack = place()
            win.moveTo(win.shown.length - 1); wait(100)
            out.next = seen("today")        // from a scrolled view: the next one starts at its top
        }
    }
}
"""

AT = "32,5"     # from the list's right edge (the rows' highlight reaches 32 px past the buttons) and its top


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class FilterButton(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            app = window(tmp, DRIVER, (HERE / "cli.py").read_text(), "import QtTest\n")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_TASKS_DIR=str(tmp / "tasks"),
                       XDG_STATE_HOME=str(tmp / "state"), REAL_CLI=str(HERE / "cli.py"))

            def cli(*args):
                r = subprocess.run([sys.executable, str(HERE / "cli.py"), args[0], "--json", *args[1:]], env=env,
                                   capture_output=True, text=True, check=True)
                return json.loads(r.stdout)
            cli("add", "--list", "Full", "--kind", "bug", "--due", date.today().isoformat(), "bug one")
            cli("add", "--list", "Full", "--kind", "bug", "bug two")
            for i in range(20):
                cli("add", "--list", "Long", f"long {i}")
            for i in range(20):
                cli("done", cli("add", "--list", "Long", f"done {i}")["id"])
            cli("list-new", "Empty")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=150)
        cls.log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", cls.log)
        if not found:
            raise AssertionError("The window didn't run:\n" + cls.log[-4000:])
        cls.r = json.loads(found.group(1))

    def same(self, **want):
        self.assertEqual({k: self.r.get(k) for k in want}, want, (self.r, self.log[-1500:]))

    def test_one_place_where_there_are_tasks_and_none_where_not(self):
        with_tasks, without = [AT, AT], ["", ""]
        self.same(loading="", places={"needs": without, "today": with_tasks, "upcoming": with_tasks, "running": without,
                                      "done": with_tasks, "quick": without, "full": with_tasks, "empty": without})

    def test_f_does_as_the_button(self):
        self.same(fEmpty=False, fFull=True)

    def test_the_search(self):
        self.same(blankSearch="", search=AT)

    def test_a_filter_that_leaves_nothing_can_be_taken_off(self):
        self.same(filtered=[[0, AT, True, True]] * 3, quickFiltered=["", False])

    def test_the_first_task_and_the_last_one(self):
        self.same(before="", first=[1, AT, AT], last=[0, ""])

    def test_scrolled_away_and_back(self):
        self.same(rows=20, away=[True, True], back=AT, doneAway=True, doneBack=AT, next=[AT, AT])


if __name__ == "__main__":
    unittest.main()
