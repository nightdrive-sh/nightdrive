#!/usr/bin/env python3
"""Many tasks changed at once (#4940): `.github/ci/check.py --test plugins/tasks/lib/batch_test.py`.

The window's marked tasks ran a cli.py each, one after another, each reading every task: 30 tasks given a new due took
~11 s with nothing on screen. Now `cli.py batch` makes them all in one process (batch.py), the rows show the change at
once (TaskEdits.each's patch), a slow one shows a busy toast ("Moving 30 tasks…"), and its Undo puts all back in one go.
- batch itself: each change its own, with its own undo; a failure or a verb it doesn't take answers an error in its
  place and leaves the rest done; restore takes them back.
- The whole window offscreen on 30 tasks due today, its batch made slow: all marked and moved to tomorrow, Today is
  empty at once, the busy toast turns meanwhile, the toast then says it with Undo, and Undo brings all 30 back."""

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

SLOW = 1.5      # s the window's batch waits before it starts, so the busy toast has time to show


def env_for(tmp):
    return dict(os.environ, NO_COLOR="1", NIGHTDRIVE_TASKS_DIR=str(tmp / "tasks"), XDG_STATE_HOME=str(tmp / "state"))


def cli(env, *args, stdin=None, cli_py=HERE / "cli.py"):
    r = subprocess.run([sys.executable, str(cli_py), args[0], "--json", *args[1:]], env=env, input=stdin,
                       capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


class Batch(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.env = env_for(self.tmp)
        self.ids = [cli(self.env, "add", "--list", "Main", "--due", "2026-12-10", f"t{n}")["id"] for n in range(5)]

    def batch(self, items):
        return cli(self.env, "batch", stdin=json.dumps(items))["results"]

    def dues(self):
        rows = cli(self.env, "list", "--view", "all")["tasks"]
        return {r["id"]: r["due"] for r in rows}

    def test_each_its_own_change_and_undo(self):
        res = self.batch([["edit", "--due=2026-12-12", i] for i in self.ids])
        self.assertEqual([r["due"] for r in res], ["2026-12-12"] * 5)
        sids = [r["undo"] for r in res]
        self.assertEqual(len(set(sids)), 5, "one undo for each task")
        self.assertEqual(set(self.dues().values()), {"2026-12-12"})
        back = self.batch([["restore", s] for s in reversed(sids)])
        self.assertFalse([r for r in back if "error" in r], back)
        self.assertEqual(set(self.dues().values()), {"2026-12-10"})

    def test_a_failure_leaves_the_rest_done(self):
        res = self.batch([["edit", "--due=2026-12-12", self.ids[0]], ["edit", "--due=2026-12-12", "no-such-task"],
                          ["edit", "--bogus", self.ids[1]], ["done", self.ids[2]]])
        self.assertEqual(res[0]["due"], "2026-12-12")
        self.assertIn("No task", res[1]["error"])
        self.assertIn("--bogus", res[2]["error"])
        self.assertTrue(res[3]["done"])
        self.assertEqual(self.dues()[self.ids[1]], "2026-12-10", "the bad one changed nothing")

    def test_only_its_changes(self):
        res = self.batch([["run", self.ids[0]], ["edit", "--stdin"], ["edit", "--note-file=/etc/passwd", self.ids[0]],
                          "edit", [], ["batch"]])
        self.assertTrue(all("error" in r for r in res), res)
        self.assertEqual(len(res), 6)

    def test_not_a_list(self):
        r = subprocess.run([sys.executable, str(HERE / "cli.py"), "batch", "--json"], env=self.env, input="{}",
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("list of changes", r.stderr)

    def test_a_file_written_since_is_read_again(self):
        """store.parsed keeps a file's tasks by its text: a change in the same batch sees the one before it"""
        res = self.batch([["edit", "--title=one", self.ids[0]], ["edit", "--note=two", self.ids[0]]])
        self.assertEqual((res[1]["title"], res[1]["note"]), ("one", "two"))

    @unittest.skipIf(os.geteuid() == 0, "root writes in a folder that isn't writable")
    def test_an_unexpected_error_fails_only_its_own(self):
        """A folder that can't be written (an OSError, not a ValueError) failed the whole batch: no answer, so no
        undo for those done before it and the rest never tried (the review's, #4940)"""
        other = cli(self.env, "add", "--list", "Other", "--due", "2026-12-10", "o")
        folder = self.tmp / "tasks" / other["list_id"]
        folder.chmod(0o555)
        self.addCleanup(folder.chmod, 0o755)
        res = self.batch([["done", self.ids[0]], ["done", other["id"]], ["done", self.ids[1]]])
        self.assertTrue(res[0]["done"] and res[0]["undo"], res)
        self.assertIn("error", res[1])
        self.assertTrue(res[2]["done"], "the one after it still went")


DRIVER = r"""
    Timer { running: true; interval: 100; onTriggered: tc.go() }
    TestCase {
        id: tc; when: false; name: "batch"; parent: keyRoot
        property var out: ({})
        function until(f, n) { for (let i = 0; i < (n || 200) && !f(); i++) wait(20); return !!f() }
        function tomorrow() {
            const d = new Date(win.today + "T12:00"); d.setDate(d.getDate() + 1)
            return Qt.formatDate(d, "yyyy-MM-dd")
        }
        function shot(name) {
            const file = "SHOTDIR"
            if (!file) return
            let saved = false
            win.contentItem.grabToImage(r => { r.saveToFile(file + "/" + name + ".png"); saved = true })
            until(() => saved, 50)
        }
        function go() {
            try { steps() } catch (e) { out.error = String(e) + " " + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        function steps() {
            until(() => win.opened)
            win.source = win.sources.findIndex(s => s.kind === "today"); until(() => win.view.kind === "today")
            until(() => win.shown.length === 30)
            out.rows = win.shown.length
            win.marks.all(); wait(100)
            const ts = win.marks.tasks
            out.marked = ts.length
            shot("before")
            const t0 = Date.now()
            taskEdits.setDueAll(ts, { day: tomorrow(), time: "" })
            out.leftAt = until(() => win.shown.length === 0) ? Date.now() - t0 : -1
            until(() => toast.busy, 100)
            out.busy = { on: toast.busy, text: toast.text, at: Date.now() - t0 }
            wait(250)
            shot("busy")
            until(() => !toast.busy, 300)
            out.doneAt = Date.now() - t0
            out.said = { text: toast.text, action: toast.action }
            wait(500)
            out.moved = win.tasks.filter(t => t.due === tomorrow()).length
            shot("after")
            const t1 = Date.now()
            toast.act()
            until(() => win.shown.length === 30, 300)
            out.undone = { rows: win.shown.length, at: Date.now() - t1, toast: toast.text }
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Window(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        shots = os.environ.get("BATCH_SHOTS", "")       # a folder: the window's pictures before, busy and after
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            slow = (HERE / "cli.py").read_text().replace(
                "def main(argv):\n", f"def main(argv):\n    if argv[:1] == ['batch']:\n"
                                     f"        __import__('time').sleep({SLOW})\n", 1)
            app = window(tmp, DRIVER.replace("SHOTDIR", shots), slow, "import QtTest\n")
            env = dict(env_for(tmp), QT_QPA_PLATFORM="offscreen")
            for n in range(1, 31):
                cli(env, "add", "--list", "Main", "--due", "today", f"t{n:02}")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=150)
            cls.after = {r["due"] for r in cli(env, "list", "--view", "all")["tasks"]}
        cls.log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", cls.log)
        if not found:
            raise AssertionError("The window didn't run:\n" + cls.log[-4000:])
        cls.r = json.loads(found.group(1))

    def test_all_marked(self):
        self.assertEqual((self.r.get("rows"), self.r.get("marked")), (30, 30), (self.r, self.log[-1500:]))

    def test_the_rows_move_at_once(self):
        # Before the batch has even started (it waits SLOW s): the rows are the patch's
        self.assertGreaterEqual(self.r["leftAt"], 0, self.r)
        self.assertLess(self.r["leftAt"], 300, self.r)

    def test_a_slow_one_shows_the_busy_toast(self):
        busy = self.r["busy"]
        self.assertTrue(busy["on"], self.r)
        self.assertEqual(busy["text"], "Moving 30 tasks…")
        self.assertLess(busy["at"], SLOW * 1000, "it shows while the batch runs")

    def test_then_says_it_with_undo(self):
        self.assertEqual(self.r["said"], {"text": "30 tasks: due Tomorrow", "action": "Undo"}, self.r)
        self.assertEqual(self.r["moved"], 30)

    def test_undo_brings_all_back(self):
        self.assertEqual((self.r["undone"]["rows"], self.r["undone"]["toast"]), (30, "Undone"), self.r)
        self.assertEqual(len(self.after), 1, "all due today again in the files")


if __name__ == "__main__":
    unittest.main()
