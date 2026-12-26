#!/usr/bin/env python3
"""A task's steps scroll with its note (#4944): `.github/ci/check.py --test plugins/tasks/lib/page_steps_test.py`.

Yours to do (UserSteps) was a part of the page's heading that never scrolled; now it is the first part of the note's
column (NoteView), so one scroll moves the steps, the note and the tasks inside together. The whole window
(app/shell.qml) runs in Quickshell offscreen, wide and narrow, on a task with a long note opened whole and two steps:
scrolled, the steps and the note move by the same amount (the steps stood still before), a click on a step's box still
ticks it, and Space still opens and folds the note. A box ticks and opens again on an open task and on a done one, in the
main window and in a task's own (#5851: a done task's boxes were locked, so a step left open there couldn't be ticked). PAGE_STEPS_SHOTS=DIR saves the page's pictures, top and scrolled."""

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
        function until(f, ms) { const end = Date.now() + (ms || 60000); while (!f() && Date.now() < end) wait(30); return !!f() }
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
                         can: flick.contentHeight > flick.height + 200, wide: taskPage.made().wide, narrow: taskPage.made().narrow }
            flick.contentY = 0; wait(200)
        }
        function stepsOf(n) { return (win.tasks.find(t => t.number === n) || {}).steps || [] }
        // Its first step's box clicked, and clicked again: ticked, then open, each once its command has returned
        function clicks(page, n) {
            const steps = find(page, i => typeof i.tick === "function" && i.steps !== undefined)
            const box = () => find(steps, i => i.on !== undefined && i.radius === 4)
            const got = []
            for (const on of [true, false]) {
                mouseClick(box())
                got.push(until(() => !!stepsOf(n)[0].done === on && box().on === on, 5000))
                wait(1500)      // written and read again: it stays
                got.push(!!stepsOf(n)[0].done === on)
            }
            return got
        }
        function go() {
            try { run() } catch (e) { out.error = String(e) + " " + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        function run() {
            until(() => win.whole && win.tasks.length > 0)
            size(1400)
            win.openNumber(1)
            until(() => taskPage.made().task.number === 1)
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
            size(1400)
            for (const n of [1, 3]) {
                const t = win.tasks.find(x => x.number === n)
                win.openNumber(n)
                until(() => taskPage.made().task.number === n)
                wait(500)
                if (stepsOf(n)[0].done) { taskEdits.tickStep(t, 0, false); until(() => !stepsOf(n)[0].done, 5000); wait(1000) }
                out["main" + n] = clicks(taskPage, n)
                win.openId = ""
                taskWindows.open(t)
                const own = taskWindows.windows[taskWindows.windows.length - 1]
                const pageOf = () => find(own.contentItem, i => i.pickPriority !== undefined && i.priorityMenu !== undefined)
                until(() => !!pageOf() && pageOf().task.number === n)
                wait(500)
                out["top" + n] = find(pageOf(), i => i.innerList !== undefined && i.contentY !== undefined).contentY
                out["own" + n] = clicks(pageOf(), n)
                own.visible = false
            }
            out.isDone = win.tasks.find(t => t.number === 3).done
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
            late = cli("add", "--list", "Main", "Done, a step left")["id"]
            cli("done", late)
            cli("edit", late, "--step", "Install it", "--cmd", "true")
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

    def test_a_box_ticks_and_opens_in_both_windows(self):
        for name in ("main1", "own1"):
            self.assertEqual(self.r.get(name), [True] * 4, (name, self.r))

    def test_an_own_window_opens_at_the_steps(self):
        self.assertEqual((self.r.get("top1"), self.r.get("top3")), (0, 0), self.r)

    def test_a_done_tasks_box_does_too(self):
        self.assertTrue(self.r.get("isDone"), self.r)
        for name in ("main3", "own3"):
            self.assertEqual(self.r.get(name), [True] * 4, (name, self.r))

    def test_space_still_folds_the_note(self):
        self.assertEqual(self.r.get("space"), [False, True], self.r)


if __name__ == "__main__":
    unittest.main()
