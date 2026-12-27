#!/usr/bin/env python3
"""A project's menu in the sidebar while the tasks change (#6122): `.github/ci/check.py --test plugins/tasks/lib/sidemenu_test.py`.

The whole window (app/shell.qml) offscreen, with made-up projects and a real right click. A change that shows in the
sidebar (a count, a name, the order) makes its rows anew, and the menu, its row gone, jumped to the middle of the window.
It stays where it opened and on its project, whatever changes, and closes when the project goes."""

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

CLI = r"""
import os, subprocess, sys
sys.exit(subprocess.run([sys.executable, os.environ["REAL_CLI"]] + sys.argv[1:]).returncode)
"""

DRIVER = r"""
    Timer { running: true; interval: 100; onTriggered: tc.go() }
    TestCase {
        id: tc; when: false; name: "sidemenu"; parent: keyRoot
        property var out: ({ moves: {} })
        function until(f) { const end = Date.now() + 20000; while (!f() && Date.now() < end) wait(30); return !!f() }
        function row(name) { return win.sources.findIndex(s => s.kind === "list" && s.name === name) }
        function box(name) { return findBox(keyRoot, name) }
        // The sidebar's row of that name, for the click
        function findBox(it, name) {
            if (it.label === name && it.glyph !== undefined && it.visible) return it
            for (const k of it.children) { const f = findBox(k, name); if (f) return f }
            return null
        }
        // The open project menu's card: its title and where it is, in the window
        function card() {
            function find(it, menu) {
                if (it.title === menu && it.cardX !== undefined && it.shown) return it
                for (const k of it.children) { const f = find(k, menu); if (f) return f }
                return null
            }
            const m = projectMenu.shown ? find(projectMenu, projectMenu.menuList.name) : null
            return m ? [m.title, Math.round(m.cardX), Math.round(m.cardY)] : null
        }
        function open(name) {
            mouseClick(box(name), 60, 10, Qt.RightButton)
            until(() => projectMenu.shown)
            wait(50)
            return card()
        }
        // A change through the real command, and the window's read of it
        function change(args) {
            const was = win.sources
            let done = false
            cli.run([args[0], "--json"].concat(args.slice(1)), (d, err) => { if (!d) out.error = args[0] + ": " + err; done = true; win.load() })
            until(() => done && win.sources !== was)
            wait(100)               // the rows given up are deleted
        }
        function go() {
            try { steps() } catch (e) { out.error = String(e) + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        function steps() {
            until(() => win.whole && row("Garden") >= 0)
            wait(300)
            out.opened = open("Garden")
            const t = win.tasks.find(x => x.title === "Boat 1"), garden = win.sources[row("Garden")].id
            const moves = { added: ["add", "--list", "Boat", "Came meanwhile"], done: ["done", t.id],
                            waiting: ["edit", "--waiting=A choice", win.tasks.find(x => x.title === "Boat 2").id],
                            order: ["list-pin", "--", win.sources[row("Studio")].id], list: ["add", "--list", "Attic", "A new list"] }
            for (const k in moves) { change(moves[k]); out.moves[k] = card() }
            win.implicitWidth = 1000
            wait(200)
            out.moves.size = card()

            // Its rows still act on Garden, which another row's place has now
            keyClick(Qt.Key_Return)
            until(() => win.lists.some(l => l.id === garden && l.pinned > 0))
            out.pinned = win.lists.filter(l => l.pinned > 0).map(l => l.name).sort()
            wait(200)

            // The rows made anew between the click and the menu's own read
            mouseClick(box("Kitchen"), 60, 10, Qt.RightButton)
            const at = box("Kitchen").mapToItem(null, 0, 0)
            const studio = win.tasks.find(x => x.title === "Studio 1")
            win.tasks = win.tasks.filter(x => x !== studio)         // a count: rows equal to the last are kept
            until(() => projectMenu.shown)
            wait(50)
            const c = card()
            out.late = c ? [c[0], c[1] - Math.round(at.x), Math.abs(c[2] - at.y) < 400 && c[1] < 100] : null

            // The project goes: so does the menu
            change(["list-remove", "--with-tasks", "--", win.sources[row("Kitchen")].id])
            out.gone = [row("Kitchen"), projectMenu.shown]
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class SideMenu(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_TASKS_DIR=str(tmp / "tasks"),
                       XDG_STATE_HOME=str(tmp / "state"), REAL_CLI=str(HERE / "cli.py"))
            for name in ("Boat", "Garden", "Kitchen", "Studio"):
                for n in "12":
                    subprocess.run([sys.executable, str(HERE / "cli.py"), "add", "--json", "--list", name, name + " " + n],
                                   env=env, capture_output=True, check=True)
            app = window(tmp, DRIVER, CLI, "import QtTest\n")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=200)
        cls.log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", cls.log)
        if not found:
            raise AssertionError("The window didn't run:\n" + cls.log[-4000:])
        cls.r = json.loads(found.group(1))
        if cls.r.get("error"):
            raise AssertionError(cls.r["error"] + "\n" + cls.log[-3000:])

    def test_it_stays_where_it_opened(self):
        self.assertEqual(self.r["opened"][0], "Garden")
        self.assertLess(self.r["opened"][1], 100)       # over the sidebar
        self.assertEqual(self.r["moves"], {k: self.r["opened"] for k in ("added", "done", "waiting", "order", "list", "size")})

    def test_its_rows_act_on_its_project(self):
        self.assertEqual(self.r["pinned"], ["Garden", "Studio"])

    def test_rows_made_anew_before_it_shows(self):
        self.assertEqual(self.r["late"], ["Kitchen", 24, True])

    def test_it_closes_with_its_project(self):
        self.assertEqual(self.r["gone"], [-1, False])


if __name__ == "__main__":
    unittest.main()
