#!/usr/bin/env python3
"""Archived in the sidebar and its page (#5910): `.github/ci/check.py --test plugins/tasks/lib/archived_view_test.py`.

The whole window (app/shell.qml) runs in Quickshell offscreen on projects of its own: the row is there only while a project
is archived, its page opens one and brings it back by the keys, and the last one back leaves for Today."""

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
        id: tc; when: false; name: "archived"; parent: keyRoot
        property var out: ({})
        function until(f) { const end = Date.now() + 20000; while (!f() && Date.now() < end) wait(30); return !!f() }
        function kinds() { return win.sources.filter(s => ["list", "archived", "done"].indexOf(s.kind) >= 0).map(s => s.kind === "list" ? s.name : s.kind) }
        function page() { win.pickSource(win.sources.findIndex(s => s.kind === "archived")); wait(100) }
        function button(item) { for (const x of item.children) { if (x.label === "Unarchive") return x; const b = button(x); if (b) return b } return null }
        function here() { return [win.view.kind, win.view.name, win.archive.visible, win.archive.count, win.archive.current] }
        function go() {
            try { steps() } catch (e) { out.error = String(e) + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        function steps() {
            until(() => win.opened)
            out.sidebar = kinds()
            page()
            out.page = here()
            keyClick("j"); keyClick("j"); keyClick("k")
            out.picked = win.archive.picked().name
            // Opened as any project: on show, under the others while it is
            keyClick(Qt.Key_Return); wait(100)
            out.opened = [win.view.kind, win.view.name, win.shown.map(t => t.title), kinds()]
            page()
            out.back = [here(), kinds()]
            // Brought back by its button, which isn't the row's click too: the page stays, without it
            keyClick("j")
            const b = button(win.archive.itemAtIndex(0))
            mouseClick(b, b.width / 2, b.height / 2)
            until(() => win.archive.count === 1); wait(100)
            out.one = [here(), kinds()]
            keyClick("a")
            until(() => win.view.kind !== "archived"); wait(100)
            out.none = [win.view.kind, kinds()]
            keyClick("z", Qt.ControlModifier)
            until(() => kinds().indexOf("archived") >= 0)
            out.undone = kinds()
            page()
            const row = win.archive.itemAtIndex(0)
            mouseClick(row, 100, row.height / 2); wait(100)
            out.clicked = win.view.name
            // With a More: under it, and closed over its page it stays while on show; back in the history finds it again
            const more = [1, 2, 3, 4, 5, 6].map(i => ({ id: "x" + i, name: "X" + i, pinned: i === 1 ? 1 : 0, open: 0 }))
            win.lists = win.lists.concat(more)
            const has = () => win.sources.some(s => s.kind === "archived")
            const today = () => { win.pickSource(win.sources.findIndex(s => s.kind === "today")); wait(50) }
            today(); out.closed = has()
            projectPins.toggle(); out.open = has()
            page(); projectPins.toggle(); wait(50)
            out.over = [win.view.kind, has()]
            today(); out.left = has()
            win.stepHistory(-1); wait(50)
            out.history = [win.view.kind, has()]
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Archived(unittest.TestCase):
    def test_the_row_and_its_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            app = window(tmp, DRIVER, (HERE / "cli.py").read_text(), "import QtTest\n")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_TASKS_DIR=str(tmp / "tasks"),
                       XDG_STATE_HOME=str(tmp / "state"), REAL_CLI=str(HERE / "cli.py"))

            def cli(*args):
                subprocess.run([sys.executable, str(HERE / "cli.py"), args[0], "--json", *args[1:]], env=env,
                               capture_output=True, text=True, check=True)
            for name in ("Kept", "Older", "Newer"):
                cli("add", "--list", name, name + "'s task")
            cli("list-archive", "Older")
            cli("list-archive", "Newer")
            (tmp / "tasks/older/archived").write_text("2026-11-03\n")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=150)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        self.assertTrue(found, "The window didn't run:\n" + log[-4000:])
        r = json.loads(found.group(1))
        self.assertEqual(r, {
            "sidebar": ["Kept", "archived", "done"],
            "page": ["archived", "Archived", True, 2, -1],
            "picked": "Newer",
            "opened": ["list", "Newer", ["Newer's task"], ["Kept", "Newer", "archived", "done"]],
            "back": [["archived", "Archived", True, 2, -1], ["Kept", "archived", "done"]],
            "one": [["archived", "Archived", True, 1, 0], ["Kept", "Newer", "archived", "done"]],
            "none": ["today", ["Kept", "Newer", "Older", "done"]],
            "undone": ["Kept", "Newer", "archived", "done"],
            "clicked": "Older", "closed": False, "open": True, "over": ["archived", True], "left": False,
            "history": ["archived", True]}, log[-1500:])


if __name__ == "__main__":
    unittest.main()
