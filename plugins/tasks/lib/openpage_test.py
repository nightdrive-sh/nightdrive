#!/usr/bin/env python3
"""The open task's page in both windows, and what the project manager's pane reads (#5776):
`.github/ci/check.py --test plugins/tasks/lib/openpage_test.py`.

The main window and a task's own have one page (app/OpenPage.qml) wired to each its own helpers: here the own window's
priority menu and a step's Run, which only the main window's page had wired. The pane read `pm show` every 3 s
whenever the project had a session; now while its turn runs, and once as the turn starts and ends."""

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

# In cli.py's place: the real one, but every call is written down, the project has a manager whose turn is as RUNS
# says, and no step's command is run
CLI = r'''
import json, os, subprocess, sys
args = sys.argv[1:]
with open(os.environ["CALLS"], "a") as f:
    f.write(json.dumps(args) + "\n")
if args[:3] == ["pm", "--json", "show"]:
    print(json.dumps({"session": "pm-1", "name": "Test PM", "last": "Hello", "account": "", "accounts": [],
                      "earlier": 0, "thread": [{"role": "assistant", "kind": "text", "text": "Hello"}]}))
elif args[0] == "runs":
    try:
        print(open(os.environ["RUNS"]).read())
    except OSError:
        print("{}")
elif args[:2] == ["quick", "run"]:
    print("{}")
else:
    sys.exit(subprocess.run([sys.executable, os.environ["REAL_CLI"]] + args).returncode)
'''

DRIVER = r'''
    Timer {
        id: driver
        property var out: ({})
        property int at: -1
        property real began: 0
        property var own: null
        property var page: null
        running: true; repeat: true; interval: 50
        function task() { return win.tasks.find(t => t.number === 1) || ({}) }
        function find(i) {
            if (i.pickPriority !== undefined && i.priorityMenu !== undefined) return i
            for (const k of i.children) { const f = find(k); if (f) return f }
            return null
        }
        function runs(kind, at) {
            const st = { running: kind === "on", queued: 0, status: kind === "on" ? "" : "done", message: "", at: at, ask: null, started: 1, background: [] }
            Quickshell.execDetached(["sh", "-c", 'printf %s "$1" > "$2"', "sh", JSON.stringify({ "pm-1": st, other: { running: false, at: at * 2, status: "done" } }), Quickshell.env("RUNS")])
        }
        function mark(name) { Quickshell.execDetached(["sh", "-c", 'printf "[\\"%s\\"]\\n" "$1" >> "$2"', "sh", name, Quickshell.env("CALLS")]) }
        function after(ms) { return Date.now() - began > ms }
        readonly property var steps: [
            { name: "read", act: () => {}, ok: () => win.whole },
            { name: "shows", act: () => { win.pmChoice = true; win.pickSource(win.sources.findIndex(s => s.kind === "list")) }, ok: () => pmPane.made().info.session === "pm-1" && after(1500) },
            { name: "idle", act: () => mark("idle"), ok: () => after(5000) },
            { name: "works", act: () => { mark("works"); runs("on", 5) }, ok: () => pmPane.made().live && after(5500) },
            { name: "ended", act: () => { mark("ended"); runs("off", 9) }, ok: () => !pmPane.made().live && after(3500) },
            { name: "opens", act: () => { mark("own"); taskWindows.open(task()); own = taskWindows.windows[0] }, ok: () => after(500) && !!(page = find(own.contentItem)) },
            { name: "menu", act: () => page.pickPriority(page), ok: () => page.priorityMenu.shown },
            { name: "saves", act: () => { out.items = page.priorityMenu.items.map(i => i.text + (i.detail ? " " + i.detail : "")); page.priorityMenu.pick(0, 0) },
              ok: () => task().priority === "high" },
            { name: "runs", act: () => page.runStep(0), ok: () => after(800) }
        ]
        onTriggered: {
            const s = steps[at]
            if (s) {
                const ok = s.ok()
                if (!ok && !after(8000)) return
                out[s.name] = !!ok
            }
            if (++at < steps.length) { began = Date.now(); steps[at].act(); return }
            running = false
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class OpenPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            app = window(tmp, DRIVER, CLI)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_TASKS_DIR=str(tmp / "tasks"),
                       XDG_STATE_HOME=str(tmp / "state"), REAL_CLI=str(HERE / "cli.py"), RUNS=str(tmp / "runs"),
                       CALLS=str(tmp / "calls"))
            for args in (["add", "--json", "--list", "Test", "One"], ["edit", "--json", "--step", "Update it", "--cmd", "true", "1"]):
                subprocess.run([sys.executable, str(HERE / "cli.py")] + args, env=env, capture_output=True, text=True, check=True)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=90)
            calls = [json.loads(line) for line in (tmp / "calls").read_text().splitlines()]
        cls.log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", cls.log)
        if not found:
            raise AssertionError("The window didn't run:\n" + cls.log[-4000:])
        cls.r = json.loads(found.group(1))
        cls.calls, name = {"": []}, ""
        for c in calls:
            if len(c) == 1 and c[0] in ("idle", "works", "ended", "own"):
                name = c[0]
                cls.calls[name] = []
            else:
                cls.calls[name].append(c)

    def came(self, *names):
        self.assertEqual({n: self.r.get(n) for n in names}, {n: True for n in names}, self.log[-2000:])

    def shows(self, name):
        return len([c for c in self.calls[name] if c[:3] == ["pm", "--json", "show"]])

    def test_the_manager_is_read_while_its_turn_runs(self):
        self.came("read", "shows", "idle", "works", "ended")
        self.assertEqual(self.shows("idle"), 0, "read with nothing new")
        self.assertGreaterEqual(self.shows("works"), 2, "as it began, and every 3 s")
        self.assertIn(self.shows("ended"), (1, 2), "its end, and the tasks' read it brings")

    def test_the_own_windows_page_has_its_menu_and_steps(self):
        self.came("opens", "menu", "saves", "runs")
        self.assertEqual(self.r["items"], ["High", "Normal now", "Low"])
        ran = [c for c in self.calls["own"] if c[:2] == ["quick", "run"]]
        self.assertEqual(len(ran), 1)
        self.assertRegex(ran[0][-1], r"^step:.+:.+$")


if __name__ == "__main__":
    unittest.main()
