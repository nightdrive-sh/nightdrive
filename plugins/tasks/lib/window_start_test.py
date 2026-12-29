#!/usr/bin/env python3
"""What the Tasks window does at its start (#6050): `.github/ci/check.py --test plugins/tasks/lib/window_start_test.py`.
Its first rows are the open tasks, before every task has been read; what is asked for by then waits for them all; and the
page, the manager's pane and the panels are made when first used, with all they are given. The whole window (app/shell.qml)
runs in Quickshell offscreen on tasks of its own, its read of them all held back until the test lets it go."""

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
import os, subprocess, sys, time
args = sys.argv[1:]
if args[0] == "list" and args[-1] == "all":
    end = time.time() + 60
    while not os.path.exists(os.environ["GO"]) and time.time() < end:
        time.sleep(0.05)
if args[:3] == ["pm", "--json", "show"]:       # slow, so ⇧S comes before its answer
    time.sleep(0.4)
    print('{"session": "", "thread": []}')
    sys.exit()
if args[0] == "runs" and os.environ.get("ASKS"):
    print('{"%s": {"running": true, "at": 1, "ask": {"tool": "AskUserQuestion", "input": {}, "id": "q"}}}' % os.environ["ASKS"])
    sys.exit()
if args[:3] == ["pm", "--json", "--"] and args[3] == "start":
    open(os.environ["GO"] + ".started", "a").write(args[4])
    print("{}")
    sys.exit()
sys.exit(subprocess.run([sys.executable, os.environ["REAL_CLI"]] + args).returncode)
"""

DRIVER = r"""
    Process { id: letGo; command: ["touch", Quickshell.env("GO")] }
    Process {
        id: started
        property bool found: false
        command: ["sh", "-c", 'while [ ! -s "$GO.started" ]; do sleep 0.05; done']
        onExited: found = true
    }
    Timer { running: true; interval: 100; onTriggered: tc.go() }
    TestCase {
        id: tc; when: false; name: "start"; parent: keyRoot
        property var out: ({})
        function until(f) { const end = Date.now() + 20000; while (!f() && Date.now() < end) wait(30); return !!f() }
        function texts(item, to) {
            if (!item.visible) return to
            if (typeof item.text === "string" && item.text) to.push(item.text)
            for (const k of item.children) texts(k, to)
            return to
        }
        function has(words) { return until(() => texts(keyRoot.parent, []).some(t => t.indexOf(words) >= 0)) }
        function go() {
            try { steps() } catch (e) { out.error = String(e) + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        function steps() {
            const made = () => [taskPage, pmPane].concat([panels.askNew, panels.parts.settings, panels.parts.actions]).map(x => x.item !== null)
            until(() => win.opened)
            out.first = [win.whole, win.view.name, win.shown.map(t => t.title), win.tasks.length, taskList.loading]
            win.pickSource(win.sources.findIndex(s => s.kind === "done"))
            out.doneLoads = [taskList.loading, win.shown.length]
            win.pickSource(win.sources.findIndex(s => s.kind === "today"))
            win.whenRead(() => win.openNumber(DONE))
            wait(300)
            out.waits = [win.openId === "", toast.shown, made()]
            letGo.running = true
            until(() => win.whole && win.openTask)
            out.then = [win.tasks.length, win.openTask ? win.openTask.title : "", win.view.name]
            out.page = [taskPage.item !== null, has("Its own note"), pmPane.item !== null]
            win.pmChoice = false             // the list comes back without the manager: ⇧S below makes its pane
            taskPage.focusMessage()
            until(() => taskPage.messaging)
            out.field = taskPage.messaging
            win.keysBack()
            keyClick(Qt.Key_Escape)
            until(() => !win.openTask)
            out.back = win.openTask === null && !taskPage.visible
            win.startPm()
            started.running = true
            out.startKey = until(() => started.found)
            out.toast = toast.z > 1
            out.pm = [pmPane.visible, pmPane.item !== null, has("Project Manager")]
            win.openSettings()
            out.settings = [has("Choose what Ask offers"), win.panelled]
            keyClick(Qt.Key_Escape)
            until(() => !win.panelled)
            out.settingsShut = [win.panelled, keyRoot.activeFocus]
            win.editDueAll(win.shown[0])
            out.due = [has("Next week"), win.overlaid]
            keyClick(Qt.Key_Escape)
            until(() => !win.panelled)
            taskEdits.rename(win.shown[0])
            out.rename = has("Rename #")
            keyClick(Qt.Key_Escape)
            until(() => !win.panelled)
            taskEdits.add("", win.view.id, win.view.name)
            out.add = [has("Add and open"), panels.askNew.shown]
            for (const k of "abc") keyClick(k)
            out.typed = (taskEdits.unadded || [{}])[0].title
            keyClick(Qt.Key_Escape)
            until(() => !win.panelled)
            out.keysBack = keyRoot.activeFocus
            sheet.shown = true
            out.sheet = has("Previous, next task")
            sheet.shown = false
        }
    }
}
"""

# A done task whose session asks is in Needs you (#3904), but not among the first rows
ASKS = "5c1f0f0e-1111-4222-8333-444455556666"
ASKING = DRIVER[:DRIVER.index("        function steps()")] + r"""
        function steps() {
            until(() => win.opened && Object.keys(win.runs).length > 0)
            out.first = [win.whole, win.view.kind]
            if (Quickshell.env("MOVES")) win.pickSource(win.sources.findIndex(s => s.kind === "upcoming"))
            wait(50)
            letGo.running = true
            until(() => win.whole)
            wait(100)
            out.then = [win.view.kind, win.shown.map(t => t.title)]
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class WindowStart(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_TASKS_DIR=str(tmp / "tasks"),
                       XDG_STATE_HOME=str(tmp / "state"), REAL_CLI=str(HERE / "cli.py"), GO=str(tmp / "go"))

            def cli(*args):
                r = subprocess.run([sys.executable, str(HERE / "cli.py"), args[0], "--json", *args[1:]], env=env,
                                   capture_output=True, text=True, check=True)
                return json.loads(r.stdout)
            old = cli("add", "--list", "Plain", "--note", "Its own note", "Old one")
            cli("done", old["id"])
            cli("add", "--list", "Plain", "--due", "today", "New one")
            app = window(tmp, DRIVER.replace("DONE", str(old["number"])), CLI, "import QtTest\n")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=150)
        cls.log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", cls.log)
        if not found:
            raise AssertionError("The window didn't run:\n" + cls.log[-4000:])
        cls.r = json.loads(found.group(1))

    def same(self, **want):
        self.assertEqual({k: self.r.get(k) for k in want}, want, (self.r, self.log[-1500:]))

    def test_the_open_tasks_come_first(self):
        self.same(first=[False, "Today", ["New one"], 1, False])

    def test_done_tasks_show_as_loading_until_read(self):
        self.same(doneLoads=[True, 0])

    def test_what_is_asked_for_waits_for_every_task(self):
        self.same(waits=[True, False, [False] * 5], then=[2, "Old one", "Plain"])

    def test_the_parts_made_later_are_whole(self):
        self.same(page=[True, True, False], field=True, back=True, pm=[True, True, True], settings=[True, True],
                  settingsShut=[False, True], due=[True, True], rename=True, add=[True, True], typed="abc", keysBack=True, sheet=True)

    def test_the_first_start_key_starts_the_manager(self):
        self.same(startKey=True, toast=True)

    def test_no_errors(self):
        self.assertIsNone(self.r.get("error"))
        self.assertNotRegex(self.log, r"TypeError|ReferenceError|Binding loop|Unable to assign|is not a function|AppLater:")

    def asking(self, **more):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_TASKS_DIR=str(tmp / "tasks"),
                       XDG_STATE_HOME=str(tmp / "state"), REAL_CLI=str(HERE / "cli.py"), GO=str(tmp / "go"), ASKS=ASKS, **more)
            for args in (("add", "--", "Asks"), ("done", "1")):
                subprocess.run([sys.executable, str(HERE / "cli.py"), *args], env=env, capture_output=True, check=True)
            file = next((tmp / "tasks").glob("*/*.ics"))
            file.write_text(file.read_text().replace("END:VTODO", f"X-NIGHTDRIVE-SESSION:{ASKS}\nEND:VTODO"))
            app = window(tmp, ASKING, CLI, "import QtTest\n")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=90)
        return json.loads(re.search(r"RESULT (\{.*\})", run.stdout + run.stderr).group(1))

    def test_a_done_task_that_asks_opens_needs_you(self):
        self.assertEqual(self.asking(), {"first": [False, "today"], "then": ["needs", ["Asks"]]})

    def test_but_not_once_the_user_has_moved(self):
        self.assertEqual(self.asking(MOVES="1")["then"], ["upcoming", []])


if __name__ == "__main__":
    unittest.main()
