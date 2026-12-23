#!/usr/bin/env python3
"""A task's steps scroll with its note (#4944): `.github/ci/check.py --test plugins/tasks/lib/page_steps_test.py`.

Yours to do (UserSteps) was a part of the page's heading that never scrolled; now it is the first part of the note's
column (NoteView), so one scroll moves the steps, the note and the tasks inside together. The whole window
(app/shell.qml) runs in Quickshell offscreen, wide and narrow, on a task with a long note opened whole and two steps:
scrolled, the steps and the note move by the same amount (the steps stood still before), a click on a step's box still
ticks it, and Space still opens and folds the note. PAGE_STEPS_SHOTS=DIR saves the page's pictures, top and scrolled."""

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
        id: tc; when: false; name: "pagesteps"; parent: keyRoot
        property var out: ({})
        readonly property string shots: Quickshell.env("PAGE_STEPS_SHOTS") || ""
        function until(f) { const end = Date.now() + 60000; while (!f() && Date.now() < end) wait(30); return !!f() }
        // The page's parts by what they have, as TaskPage keeps its ids to itself
        function find(item, test) {
            if (test(item)) return item
            for (const ch of item.children) { const f = find(ch, test); if (f) return f }
            return null
        }
        function shot(name) {
            if (!shots) return
            let saved = false
            keyRoot.grabToImage(r => { r.saveToFile(shots + "/" + name + ".png"); saved = true })
            until(() => saved)
        }
        function sceneY(item) { return Math.round(item.mapToItem(null, 0, 0).y) }
        // An offscreen window keeps its first size: the window's content is sized instead, as the page reads its own
        function size(w) {
            keyRoot.anchors.fill = undefined
            keyRoot.width = w; keyRoot.height = 900
            wait(500)
        }
        function measure(tag) {
            const steps = find(taskPage, i => typeof i.tick === "function" && i.steps !== undefined)
            const flick = find(taskPage, i => i.innerList !== undefined && i.contentY !== undefined)
            const note = find(flick, i => i.text === "Note")
            if (!steps || !flick || !note) { out[tag] = { found: [!!steps, !!flick, !!note] }; return }
            if (flick.folded) flick.toggleMore()
            wait(300)
            flick.contentY = 0; wait(200)
            shot(tag + "-top")
            const s0 = sceneY(steps), n0 = sceneY(note)
            flick.contentY = 200; wait(300)
            shot(tag + "-scrolled")
            out[tag] = { found: [true, true, true], steps: s0 - sceneY(steps), note: n0 - sceneY(note),
                         can: flick.contentHeight > flick.height + 200, wide: taskPage.wide, narrow: taskPage.narrow }
            flick.contentY = 0; wait(200)
        }
        function go() {
            try { run() } catch (e) { out.error = String(e) + " " + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        function run() {
            until(() => win.opened && win.tasks.length > 0)
            size(1400)
            win.openNumber(1)
            until(() => taskPage.task.number === 1)
            wait(500)
            measure("wide")
            // A click on the first step's box ticks it, as before
            const steps = find(taskPage, i => typeof i.tick === "function" && i.steps !== undefined)
            const box = find(steps, i => i.on !== undefined && i.radius === 4)
            mouseClick(box)
            out.ticked = until(() => !!((win.tasks.find(t => t.number === 1) || {}).steps || [])[0].done)
            // Space folds the note, and opens it again
            const flick = find(taskPage, i => i.innerList !== undefined && i.contentY !== undefined)
            win.keys = true
            const was = flick.folded
            taskPage.toggleNote(); wait(200)
            out.space = [was, flick.folded]
            taskPage.toggleNote(); wait(200)
            size(720)
            measure("narrow")
        }
    }
}
"""

NOTE = "Background of the change, long so that the note runs past its fold.\n\n" + "\n".join(
    f"- Point {n}: a line of the plan that explains one more detail of the work at some length." for n in range(1, 31))


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class PageSteps(unittest.TestCase):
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
            tid = cli("add", "--list", "Main", "Long note with two steps")["id"]
            cli("edit", tid, "--note", NOTE)
            cli("edit", tid, "--step", "Restart the bar to load the new menu", "--cmd", "nightdrive restart")
            cli("edit", tid, "--step", "Check the menu opens with the new row")
            cli("add", "--list", "Main", "--parent", tid, "A task inside")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=150)
        cls.log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", cls.log)
        if not found:
            raise AssertionError("The window didn't run:\n" + cls.log[-4000:])
        cls.r = json.loads(found.group(1))
        assert "error" not in cls.r, (cls.r, cls.log[-2000:])

    def scrolls_together(self, tag, wide, narrow):
        got = self.r.get(tag) or {}
        self.assertEqual(got.get("found"), [True, True, True], (tag, self.r))
        self.assertEqual((got["wide"], got["narrow"]), (wide, narrow), (tag, got))
        self.assertTrue(got["can"], (tag, got))
        self.assertEqual(got["note"], 200, (tag, got))
        self.assertEqual(got["steps"], got["note"], (tag, got))

    def test_wide_page_scrolls_the_steps_with_the_note(self):
        self.scrolls_together("wide", True, False)

    def test_narrow_page_scrolls_the_steps_with_the_note(self):
        self.scrolls_together("narrow", False, True)

    def test_a_step_still_ticks(self):
        self.assertTrue(self.r.get("ticked"), self.r)

    def test_space_still_folds_the_note(self):
        self.assertEqual(self.r.get("space"), [False, True], self.r)


if __name__ == "__main__":
    unittest.main()
