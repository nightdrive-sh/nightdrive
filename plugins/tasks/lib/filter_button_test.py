#!/usr/bin/env python3
"""The type filter's button shows only while there is something to filter, and always in one place (#5052):
`.github/ci/check.py --test plugins/tasks/lib/filter_button_test.py`.

The whole window (app/shell.qml) runs in Quickshell offscreen on tasks of its own. The button was at the first heading's
right end, but in the page's header in a view without headings, an empty project too, where it had nothing to filter. Then
on an empty strip over the rows of a view without headings, a gap under its header (#5072)."""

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
        // The first row under the header, the list's own margin there, and what the button is clear of: over it the
        // header's buttons, at its left the count line, under it the first row
        function layout() {
            const b = buttons(taskList, [])[0], l = taskList.listView, head = header()
            const at = (item, x, y) => item.mapToItem(taskList, x, y)
            const row = l.itemAtIndex(0), add = newTask(head), sub = texts(head).find(t => / tasks?$/.test(t.text))
            return { gap: Math.round(at(row, 0, 0).y - head.y - head.height), margin: l.anchors.topMargin,
                     under: !add || at(b, 0, 0).y >= at(add, 0, add.height).y,
                     over: at(b, 0, b.height).y <= at(row, 0, 0).y,
                     beside: at(b, 0, 0).x > at(sub, sub.width, 0).x,
                     level: at(b, 0, 0).y < at(sub, 0, sub.height).y && at(b, 0, b.height).y > at(sub, 0, 0).y,
                     inside: at(b, b.width, 0).x <= taskList.width }
        }
        function header() { for (const x of taskList.children) if (x.subtitle !== undefined) return x }
        function texts(item) { let out = []; for (const x of item.children) { if (x.visible && x.text) out.push(x); out = out.concat(texts(x)) } return out }
        function newTask(item) {
            for (const x of item.children) { if (!x.visible) continue; if (x.glyph === "plus") return x; const y = newTask(x); if (y) return y }
            return null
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

            // Each view without headings at each width, a filter on (the widest button) and off
            out.layouts = {}
            const first = was[0]
            for (const w of [1400, 720, 560, 420]) {
                // Offscreen the window keeps its size: its content takes each width, and the look what it has there
                keyRoot.anchors.fill = undefined; keyRoot.width = w; keyRoot.height = 900; win.look.compact = w < 900
                win.sidebarChoice = w > 600        // a narrow window hides it by itself
                for (const k of ["needs", "today", "running", "done"]) for (const kind of ["", "feature"]) {
                    view(k)
                    if (k === "needs") win.tasks = was.map((t, i) => i ? t : Object.assign({}, t, { waiting: "a word", kind: kind || t.kind }))
                    else win.tasks = was.map(t => Object.assign({}, t, { kind: kind || t.kind }))
                    if (k === "running") taskRuns.hold(first.id, "do")
                    win.setKindFilter(kind); wait(100)
                    out.layouts[[w, k, kind].join(" ")] = win.shown.length ? layout() : "no rows"
                    taskRuns.drop(first.id); win.setKindFilter("")
                }
            }
            win.tasks = was
            keyRoot.anchors.fill = keyRoot.parent; win.look.compact = false; win.sidebarChoice = null; wait(100)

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

# From the list's right edge (the rows' highlight reaches 32 px past the buttons) and its top
AT = "32,5"         # level with the first heading
BY_COUNT = "32,-44"     # in the header, by the count line: a view without headings (#5072)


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
        with_tasks, by_count, without = [AT, AT], [BY_COUNT, BY_COUNT], ["", ""]
        self.same(loading="", places={"needs": without, "today": by_count, "upcoming": with_tasks, "running": without,
                                      "done": by_count, "quick": without, "full": with_tasks, "empty": without})

    def test_f_does_as_the_button(self):
        self.same(fEmpty=False, fFull=True)

    def test_the_search(self):
        self.same(blankSearch="", search=AT)

    def test_a_filter_that_leaves_nothing_can_be_taken_off(self):
        self.same(filtered=[[0, AT, True, True]] * 2 + [[0, BY_COUNT, True, True]], quickFiltered=["", False])

    def test_the_first_task_and_the_last_one(self):
        self.same(before="", first=[1, BY_COUNT, BY_COUNT], last=[0, ""])

    def test_the_first_row_is_right_under_the_header(self):
        layouts = self.r["layouts"]
        self.assertEqual(len(layouts), 32, layouts)
        for name, at in layouts.items():
            with self.subTest(name):
                self.assertEqual(at, {"gap": 14 if int(name.split()[0]) < 900 else 22, "margin": at["margin"], "under": True,
                                      "over": True, "beside": True, "level": True, "inside": True})
                self.assertEqual(at["gap"], at["margin"])

    def test_scrolled_away_and_back(self):
        self.same(rows=20, away=[True, True], back=AT, doneAway=True, doneBack=BY_COUNT, next=[BY_COUNT, BY_COUNT])


if __name__ == "__main__":
    unittest.main()
