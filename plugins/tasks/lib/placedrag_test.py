#!/usr/bin/env python3
"""Projects dragged and moved by the keys in the sidebar, those under More too (#4817):
`.github/ci/check.py --test plugins/tasks/lib/placedrag_test.py`. The whole window runs in Quickshell offscreen on tasks
of its own, with QtTest's mouse and keys (window_run.py, as drag_test.py); a second run is the window opened again."""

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
        id: tc; when: false; name: "place"; parent: keyRoot
        property var out: ({})
        // 60 s is for a hang: it ends as soon as f holds, and a command and the read after it take seconds on a busy
        // machine (#5839)
        function until(f) { const end = Date.now() + 60000; while (!f() && Date.now() < end) wait(30); return !!f() }
        function names() { return win.sources.filter(s => s.kind === "list" || s.kind === "more").map(s => s.name).join(" ") }
        // The rows once they are these, laid out and no longer sliding (a drag takes its places from them); without
        // them the steps after would only fail on other rows
        function comes(want) {
            if (!until(() => names() === want)) throw new Error("not " + want + " but " + names() + "\n")
            wait(200)
            until(() => !side.slide.sliding)
            return names()
        }
        function box(name) {
            const find = item => {
                if (item.modelData && item.modelData.name === name && item.box !== undefined) return item.box
                for (const x of item.children) { const f = find(x); if (f) return f }
                return null
            }
            return find(side)
        }
        // name's row dragged over another's upper or lower half
        function drag(name, over, lower) {
            const a = box(name).mapToItem(keyRoot, 90, box(name).height / 2)
            const b = box(over).mapToItem(keyRoot, 90, box(over).height * (lower ? 0.8 : 0.2))
            mousePress(keyRoot, a.x, a.y)
            for (let i = 1; i <= 8; i++) mouseMove(keyRoot, a.x, a.y + (b.y - a.y) * i / 8, 20, Qt.LeftButton)
            out.dragging = side.dragging
            mouseRelease(keyRoot, b.x, b.y)
        }
        function pick(name) { win.pickSource(win.sources.findIndex(s => s.name === name)); win.pane = "side"; wait(100) }
        function go() {
            try { steps() } catch (e) { out.error = String(e) + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        function steps() {
            until(() => win.opened); wait(300)
            if (Quickshell.env("AGAIN")) { out.again = names(); return }
            out.closed = names()
            projectPins.toggle(); wait(200)
            out.start = names()
            drag("F", "C", false);      out.under = comes("A B More F C D E")
            drag("F", "D", true);       out.down = comes("A B More C D F E")
            pick("E")
            projectPins.step(-1);       out.up = comes("A B More C D E F")
            out.view = win.view.name
            projectPins.step(1);        out.back = comes("A B More C D F E")
            drag("D", "B", false);      out.pinned = comes("A D B More C F E")
            drag("A", "F", false);      out.unpinned = comes("D B More C A F E")
            drag("C", "More", false);   out.overHeading = comes("D B C More A F E")
            pick("F")
            projectPins.toggle(); wait(200)
            out.kept = names()
            projectPins.step(-1); wait(600)
            drag("C", "More", true);    out.ontoClosed = comes("D B More F")
            projectPins.toggle(); wait(200)
            out.end = names()
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class PlaceDrag(unittest.TestCase):
    maxDiff = None

    def run_window(self, app, env):
        run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=150)
        found = re.search(r"RESULT (\{.*\})", run.stdout + run.stderr)
        self.assertTrue(found, (run.stdout + run.stderr)[-4000:])
        return json.loads(found.group(1))

    def test_drag_and_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            app = window(tmp, DRIVER, CLI, "import QtTest\n")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_TASKS_DIR=str(tmp / "tasks"),
                       XDG_STATE_HOME=str(tmp / "state"), REAL_CLI=str(HERE / "cli.py"))
            for args in [["list-new", x] for x in "ABCDEF"] + [["list-pin", "A"], ["list-pin", "B"]]:
                subprocess.run([sys.executable, str(HERE / "cli.py"), *args], env=env, check=True, capture_output=True)
            got = self.run_window(app, env)
            again = self.run_window(app, dict(env, AGAIN="1"))
        self.assertEqual(got, {
            "closed": "A B More", "start": "A B More C D E F", "dragging": True,
            "under": "A B More F C D E", "down": "A B More C D F E",
            "up": "A B More C D E F", "view": "E", "back": "A B More C D F E",
            "pinned": "A D B More C F E", "unpinned": "D B More C A F E", "overHeading": "D B C More A F E",
            # F, on show, stays under the closed More, where ⌥↑ moves nothing; C dropped over it goes before it
            "kept": "D B C More F", "ontoClosed": "D B More F", "end": "D B More A C F E"})
        self.assertEqual(again, {"again": "D B More A C F E"})


if __name__ == "__main__":
    unittest.main()
