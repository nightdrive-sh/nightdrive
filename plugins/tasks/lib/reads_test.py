#!/usr/bin/env python3
"""No change stops the Tasks window's reads (#4642): `.github/ci/check.py --test plugins/tasks/lib/reads_test.py`.

A Done that closed a task's own window destroyed its command with it: the Done was lost, and the main window, waiting for
its return, let every later read go, so "Land in dev" stayed on a task long landed. Here the whole window (app/shell.qml)
runs in Quickshell offscreen on tasks of its own, with cli.py slowed down, failing or never returning, and after each
change a task renamed behind the window's back must show in it."""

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

# In cli.py's place: the real one, but a change takes a moment, FAIL's done fails and HANG's never returns. Land is only
# a file here, and LAND's branch waits until it is there: landing itself is landing_test.py's
CLI = r'''
import json, os, subprocess, sys, time
REAL, FLAG = os.environ["REAL_CLI"], os.environ["LANDED"]
args = sys.argv[1:]
ids = json.loads(os.environ.get("IDS", "{}"))
if args[0] in ("done", "land", "move"):
    time.sleep(0.5)
    if args[0] == "done" and ids["FAIL"] in args:
        sys.exit("no room on the disk")
    if args[0] == "done" and ids["HANG"] in args:
        time.sleep(600)
if args[0] == "land":
    open(FLAG, "w").close()
    print(json.dumps({"landed": True, "number": 1, "base": "dev", "commits": ["x"], "repo": "r"}))
    sys.exit()
r = subprocess.run([sys.executable, REAL] + args, stdout=subprocess.PIPE, text=True)
out = r.stdout
if args[0] == "list" and r.returncode == 0 and not os.path.exists(FLAG):
    d = json.loads(out)
    for t in d["tasks"]:
        if t["id"] == ids["LAND"]:
            t.update(to_land=1, land_word="Land in dev")
    if os.path.exists(FLAG + ".now"):       # another minute of the same day
        d["now"] = d["now"][:11] + open(FLAG + ".now").read()
    out = json.dumps(d)
sys.stdout.write(out)
sys.exit(r.returncode)
'''

# In shell.qml's own scope, so its ids are at hand: each step acts, then waits until ok() or 6 s, and says which it was
DRIVER = r'''
    Timer {
        id: driver
        property var ids: JSON.parse(Quickshell.env("IDS"))
        property var out: ({})
        property int at: -1
        property real began: 0
        property int renames: 0
        property var own: null
        running: true; repeat: true; interval: 30
        function task(k) { return win.tasks.find(t => t.id === ids[k]) || ({}) }
        function landWaits() { return (win.states[ids.LAND] || {}).kind === "land" }
        function rename() {
            renames++
            Quickshell.execDetached(["python3", Quickshell.env("REAL_CLI"), "edit", "--json", "--title=Other " + renames, ids.OTHER])
        }
        function renamed() { return task("OTHER").title === "Other " + renames }
        property var was: null
        property string wasNow: ""
        function minute(hm) {
            was = win.tasks; wasNow = win.now
            const f = Quickshell.env("LANDED") + ".now"
            Quickshell.execDetached(hm ? ["sh", "-c", 'printf %s "$1" > "$2"', "sh", hm, f] : ["rm", "-f", f])
            later.start()
        }
        // Read since, nothing set: the late task's due is ahead of both minutes
        function quiet() { return Date.now() - began > 1200 && !later.running && !reads.listing && win.tasks === was && win.now === wasNow }
        function open(k) { taskWindows.open(task(k)); own = taskWindows.windows[taskWindows.windows.length - 1] }
        readonly property var steps: [
            { name: "read", act: () => {}, ok: () => win.opened && landWaits() },
            // A read in which only the minute is another sets nothing, until something came due by it (#5776)
            { name: "quietMinute", act: () => minute("00:00"), ok: quiet },
            { name: "quietNext", act: () => minute("00:01"), ok: quiet },
            { name: "dueMinute", act: () => minute("23:59"), ok: () => win.now.slice(11) === "23:59" && win.tasks === was },
            { name: "ownMinute", act: () => minute(""), ok: () => Date.now() - began > 500 && !reads.listing },
            // Ctrl+D in the task's own window closes it at once
            { name: "opens", act: () => open("OWN"), ok: () => Date.now() - began > 500 && own.backingWindowVisible },
            { name: "doneInOwnWindow", act: () => { own.pressing.pressed({ key: Qt.Key_D, text: "", modifiers: Qt.ControlModifier, isAutoRepeat: false }) },
              ok: () => task("OWN").done && taskWindows.count === 0 },
            { name: "readAfterOwnWindow", act: rename, ok: renamed },
            { name: "ownWindowGone", act: () => {}, ok: () => { try { return !own || own.openId === undefined } catch (e) { return true } } },
            // Land in its own window, closed before it has landed
            { name: "opensLand", act: () => open("LAND"), ok: () => Date.now() - began > 500 && own.backingWindowVisible },
            { name: "landInOwnWindow", act: () => { own.work.land(own.openTask); own.visible = false }, ok: () => !landWaits() && taskWindows.count === 0 },
            { name: "failedShows", act: () => taskEdits.toggleDone(task("FAIL")), ok: () => task("FAIL").done },
            { name: "failedGoesBack", act: () => {}, ok: () => !task("FAIL").done },
            { name: "readAfterFailed", act: rename, ok: renamed },
            // An error in one command's then() leaves the next ones running
            { name: "afterAnError", act: () => { out.next = false; cli.run(["list", "--json"], () => { throw new Error("on purpose") })
                                                 cli.run(["list", "--json"], () => { out.next = true }) }, ok: () => out.next },
            // Never returns: it shows as done at first, the reads go on, and in the end it shows as it is
            { name: "hungShows", act: () => { reads.patience = 2500; reorder.patience = 1500; taskEdits.toggleDone(task("HANG")) }, ok: () => task("HANG").done },
            { name: "readWhileHung", act: rename, ok: () => renamed() && task("HANG").done },
            // A move behind it in the queue
            { name: "readAfterHungMove", act: () => { win.source = win.sources.findIndex(s => s.kind === "list"); win.current = 0; reorder.step(1)
                                                     out.moving = reorder.busy; rename() }, ok: renamed },
            { name: "hungGoesBack", act: () => { late.start() }, ok: () => !task("HANG").done }
        ]
        onTriggered: {
            const s = steps[at]
            if (s) {
                const ok = s.ok()
                if (!ok && Date.now() - began < 6000) return
                out[s.name] = !!ok
            }
            if (++at < steps.length) { began = Date.now(); steps[at].act(); return }
            running = false
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
    Timer { id: later; interval: 300; onTriggered: win.load() }
    Timer { id: late; interval: 2500; onTriggered: win.load() }     // the minute's read, sooner
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Reads(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            app = window(tmp, DRIVER, CLI)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_TASKS_DIR=str(tmp / "tasks"),
                       XDG_STATE_HOME=str(tmp / "state"), REAL_CLI=str(HERE / "cli.py"), LANDED=str(tmp / "landed"))
            ids = {}
            for name in ("OWN", "LAND", "FAIL", "HANG", "OTHER"):
                r = subprocess.run([sys.executable, str(HERE / "cli.py"), "add", "--json", "--list", "Test", name], env=env,
                                   capture_output=True, text=True, check=True)
                ids[name] = json.loads(r.stdout)["id"]
            # In a list of its own: the first one's rows are moved below
            subprocess.run([sys.executable, str(HERE / "cli.py"), "add", "--json", "--list", "Zzz", "--due", "today 23:58", "LATE"],
                           env=env, capture_output=True, text=True, check=True)
            env["IDS"] = json.dumps(ids)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=100)
            rows = subprocess.run([sys.executable, str(HERE / "cli.py"), "list", "--json", "--view", "all"], env=env,
                                  capture_output=True, text=True, check=True)
            cls.done = {t["title"]: t["done"] for t in json.loads(rows.stdout)["tasks"]}
        cls.log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", cls.log)
        if not found:
            raise AssertionError("The window didn't run:\n" + cls.log[-4000:])
        cls.r = json.loads(found.group(1))

    def came(self, *names):
        self.assertEqual({n: self.r.get(n) for n in names}, {n: True for n in names}, self.log[-2000:])

    def test_done_in_a_tasks_own_window_is_written_and_read(self):
        self.came("read", "opens", "doneInOwnWindow", "readAfterOwnWindow")
        self.assertTrue(self.done["OWN"], "the Done that closed its window was never written")
        self.came("ownWindowGone")

    def test_a_minute_passing_sets_nothing_until_something_is_due(self):
        self.came("quietMinute", "quietNext", "dueMinute", "ownMinute")

    def test_land_goes_on_when_its_window_closes(self):
        self.came("opensLand", "landInOwnWindow")

    def test_a_failed_change_goes_back(self):
        self.came("failedShows", "failedGoesBack", "readAfterFailed")

    def test_an_error_after_a_command_leaves_the_queue_running(self):
        self.came("afterAnError")

    def test_a_command_that_never_returns_holds_no_read(self):
        self.came("hungShows", "readWhileHung", "moving", "readAfterHungMove", "hungGoesBack")


if __name__ == "__main__":
    unittest.main()
