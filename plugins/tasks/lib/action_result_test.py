#!/usr/bin/env python3
"""How an action's end shows in Tasks (#5050): `.github/ci/check.py --test plugins/tasks/lib/action_result_test.py`.
The whole window offscreen on actions of its own: a result opens by itself, never over another panel or something being
written, others say so in a line; the panel follows one that runs and starts it again."""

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

# In shell.qml's own scope: each step acts, then waits until ok() or 8 s. ended() is what lib/action_end.py's IPC calls
DRIVER = r'''
    Timer {
        id: driver
        property var out: ({})
        property int at: -1
        property real began: 0
        property string said: ""
        property var panel: null
        running: true; repeat: true; interval: 30
        function action(name) { return actions.all.find(a => a.name === name) || ({}) }
        function idle(name) { const a = action(name); return !!a.id && !a.running && !!a.last && !actions.starting[a.id] }
        function run(name) { toast.hide(); actions.run(action(name), action(name).list_id, false, () => {}) }
        function ended(name) {
            const a = action(name)
            said = actionsMenu.ended({ id: a.id, title: name + " done", result: "ok", printed: a.printed, show: a.show_result })
        }
        function find(item) {
            if (item && item.actionId !== undefined) return item
            for (const k of (item && item.children) || []) { const f = find(k); if (f) return f }
            return null
        }
        property var steps: [
            { name: "read", act: () => {}, ok: () => win.opened && !!action("List").id && !!(panel = find(actionsMenu)) && win.inFront },
            { name: "inItsProject", act: () => { win.source = win.sources.findIndex(s => s.kind === "list") }, ok: () => win.view.kind === "list" },
            { name: "runs", act: () => run("List"), ok: () => idle("List") },
            { name: "opensItself", act: () => ended("List"), ok: () => panel.visible && panel.row.output === "one\n  two" && said === "seen" },
            { name: "takesTheKeys", act: () => {}, ok: () => panel.activeFocus && win.overlaid },
            { name: "closes", act: () => panel.close(), ok: () => !panel.visible && !win.overlaid },
            { name: "notRunHere", act: () => { toast.hide(); ended("List") }, ok: () => toast.text === "List done" && toast.action === "Show" && !panel.visible },
            { name: "showOpens", act: () => toast.act(), ok: () => panel.visible && panel.actionId === action("List").id },
            { name: "deployRuns", act: () => { panel.close(); run("Deploy") }, ok: () => idle("Deploy") },
            { name: "deploySays", act: () => ended("Deploy"), ok: () => toast.text === "Deploy done" && toast.action === "Show" && !panel.visible },
            { name: "runsUnderSettings", act: () => { run("List"); settingsPanel.open() }, ok: () => idle("List") },
            { name: "notOverAnother", act: () => ended("List"), ok: () => toast.text === "List done" && !panel.visible && settingsPanel.visible },
            { name: "runsWhileWriting", act: () => { settingsPanel.close(); run("List"); win.focusPm() }, ok: () => idle("List") && keyRoot.Window.activeFocusItem.readOnly === false },
            { name: "emptyFieldIsFree", act: () => {}, ok: () => !win.occupied() },
            { name: "notOverWriting", act: () => { keyRoot.Window.activeFocusItem.text = "Hel"; ended("List") }, ok: () => toast.text === "List done" && !panel.visible },
            // Begun in the moment the output is read: still not over it
            { name: "runsAgain", act: () => { keyRoot.Window.activeFocusItem.text = ""; run("List") }, ok: () => idle("List") },
            { name: "notOverWritingBegun", act: () => { ended("List"); out.waitsForIt = toast.text !== "List done"; keyRoot.Window.activeFocusItem.text = "Hel" }, ok: () => toast.text === "List done" && !panel.visible },
            { name: "followsOne", act: () => { keyRoot.Window.activeFocusItem.text = ""; win.keysBack(); run("Slow"); actionsMenu.show(action("Slow").id) },
              ok: () => panel.visible && panel.going && /begun/.test((panel.row || {}).output || "") },
            { name: "toItsEnd", act: () => {}, ok: () => !panel.going && /begun\nended/.test(panel.row.output) && panel.row.last.ok },
            { name: "again", act: () => actionsMenu.runAgain(panel.row), ok: () => panel.visible && !!panel.row.running },
            { name: "againEnds", act: () => {}, ok: () => !panel.going && /ended/.test(panel.row.output) },
            { name: "hiddenIsLeft", act: () => { panel.close(); toast.hide(); win.visible = false; ended("List") }, ok: () => said === "" && !panel.visible && !toast.shown }
        ]
        onTriggered: {
            const s = steps[at]
            if (s) {
                const ok = s.ok()
                if (!ok && Date.now() - began < 8000) return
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
class Result(unittest.TestCase):
    def test_the_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            app = window(tmp, DRIVER, (HERE / "cli.py").read_text())
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_TASKS_DIR=str(tmp / "tasks"),
                       XDG_STATE_HOME=str(tmp / "state"), NIGHTDRIVE_BUILD_NO_UNIT="1", NIGHTDRIVE_TASKS_NO_SIGNALS="1")

            def cli(*argv):
                subprocess.run([sys.executable, str(HERE / "cli.py"), *argv], env=env, capture_output=True, text=True, check=True)
            cli("list-new", "Test")
            cli("add", "--list", "Test", "A task")
            cli("folder", "Test", str(tmp))
            for name, command, *more in (("List", "printf 'one\\n  two\\n'", "--show-result"), ("Deploy", "echo sent"),
                                         ("Slow", "echo begun; sleep 2.5; echo ended")):
                cli("action", "Test", "--add", name, "--cmd", command, *more)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=200)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        self.assertTrue(found, "The window didn't run:\n" + log[-4000:])
        got = json.loads(found.group(1))
        self.assertEqual([k for k, ok in got.items() if not ok], [], log[-3000:])
        self.assertGreater(len(got), 20)


if __name__ == "__main__":
    unittest.main()
