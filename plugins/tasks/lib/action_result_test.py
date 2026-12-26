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

# In shell.qml's own scope: each step acts, then waits until ok() or LIMIT_MS. ended() is what lib/action_end.py's IPC calls
LIMIT_MS = 20000        # only ends a step whose event never comes: under the whole suite's load one took over 8 s
DRIVER = r'''
    Component { id: another; Actions { app: win; toast: toast } }
    Timer {
        id: driver
        property var out: ({})
        property int at: -1
        property real began: 0
        property string said: ""
        property var panel: null
        property var under: null
        running: true; repeat: true; interval: 30
        function menu() { return panels.parts.actions.made() }
        function settings() { return panels.parts.settings.made() }
        function action(name) { return actions.all.find(a => a.name === name) || ({}) }
        function run(name) { toast.hide(); actions.run(action(name), action(name).list_id, false, () => {}) }
        function ended(name) {
            const a = action(name)
            said = panels.action.ended({ id: a.id, title: name + " done", result: "ok", printed: a.printed, show: a.show_result })
        }
        function find(item) {
            if (item && item.actionId !== undefined) return item
            for (const k of (item && item.children) || []) { const f = find(k); if (f) return f }
            return null
        }
        property var steps: [
            { name: "read", act: () => {}, ok: () => win.whole && !!action("List").id && !!(panel = find(menu())) && win.inFront },
            { name: "inItsProject", act: () => { win.source = win.sources.findIndex(s => s.kind === "list") }, ok: () => win.view.kind === "list" },
            // Each run's end comes from its runner, over IPC (lib/action_end.py)
            { name: "opensItself", act: () => run("List"), ok: () => panel.visible && panel.row.output === "one\n  two" && panel.row.last.ok },
            { name: "takesTheKeys", act: () => {}, ok: () => panel.activeFocus && win.overlaid },
            { name: "closes", act: () => panel.close(), ok: () => !panel.visible && !win.overlaid },
            // Its end is known before any read of the actions says so (a busy machine, #5079): no read comes back here
            { name: "readsIt", act: () => {}, ok: () => !actions.loading && action("List").printed },
            { name: "endsBeforeRead", act: () => { actions.loading = true; run("List") }, ok: () => panel.visible && !panel.going },
            { name: "runsAgainAtOnce", act: () => { panel.close(); run("List") }, ok: () => panel.visible && !panel.going },
            { name: "readsAgain", act: () => { panel.close(); actions.loading = false; actions.load() }, ok: () => !actions.loading },
            // A read begun before the end says it runs still; the next one is asked for and believed
            { name: "oldReadIsOld", act: () => {
                const asked = [], a = another.createObject(win, { cli: { run: (args, then) => asked.push(then) } })
                const says = going => ({ actions: [{ id: "x", kind: "command", running: going ? { at: "" } : null }] })
                a.load(); a.ended("x"); asked[0](says(true), "", "old")
                out.oldIsNotRunning = a.all.length === 1 && !a.polling
                a.loading = false; a.load(); asked[asked.length - 1](says(true), "", "new")
                out.newIsRunning = a.polling
                a.destroy()
            }, ok: () => true },
            { name: "notRunHere", act: () => { toast.hide(); ended("List") }, ok: () => said === "seen" && toast.text === "List done" && toast.action === "Show" && !panel.visible },
            { name: "showOpens", act: () => toast.act(), ok: () => panel.visible && panel.actionId === action("List").id },
            { name: "deploySays", act: () => { panel.close(); run("Deploy") }, ok: () => toast.text === "Deploy done" && toast.action === "Show" && !panel.visible },
            { name: "failureSays", act: () => run("Bad"), ok: () => toast.text === "Bad failed (exit 3)" && toast.danger && toast.action === "Show" && !panel.visible },
            { name: "failureShows", act: () => toast.act(), ok: () => panel.visible && panel.row.output === "no route" && panel.row.last.code === 3 },
            { name: "notOverAnother", act: () => { panel.close(); run("List"); win.openSettings() }, ok: () => toast.text === "List done" && !panel.visible && settings().visible },
            // Show over a panel that is open: above it, and the keys go back to it
            { name: "showOverSettings", act: () => toast.act(), ok: () => panel.visible && panel.activeFocus },
            { name: "backToSettings", act: () => panel.close(), ok: () => !panel.visible && settings().activeFocus },
            { name: "newTask", act: () => { settings().close(); taskEdits.add() }, ok: () => panels.askNew.shown && keyRoot.Window.activeFocusItem.readOnly === false },
            { name: "showOverNewTask", act: () => { under = keyRoot.Window.activeFocusItem; panels.action.show(action("List").id) }, ok: () => panel.activeFocus && menu().z > 0 },
            { name: "backToNewTask", act: () => panel.close(), ok: () => under.activeFocus && panels.askNew.shown },
            { name: "emptyFieldIsFree", act: () => { panels.askNew.card.parent.answer(false); win.focusPm() }, ok: () => keyRoot.Window.activeFocusItem.readOnly === false && !win.occupied() },
            { name: "notOverWriting", act: () => { keyRoot.Window.activeFocusItem.text = "Hel"; run("List") }, ok: () => toast.text === "List done" && !panel.visible },
            // Begun in the moment the output is read: still not over it
            { name: "notOverWritingBegun", act: () => { const f = keyRoot.Window.activeFocusItem; f.text = ""; toast.hide(); actions.here[action("List").id] = true
                                                        ended("List"); out.waitsForIt = !toast.shown; f.text = "Hel" }, ok: () => toast.text === "List done" && !panel.visible },
            { name: "followsOne", act: () => { keyRoot.Window.activeFocusItem.text = ""; win.keysBack(); run("Slow"); panels.action.show(action("Slow").id) },
              ok: () => panel.visible && panel.going && /begun/.test((panel.row || {}).output || "") },
            // Closed, the window reads nothing; shown again, it reads at once
            { name: "hides", act: () => { win.visible = false }, ok: () => !panel.inSight && Date.now() - began > 1000 && !panel.reading },
            { name: "restsHidden", act: () => { panel.row = Object.assign({}, panel.row, { output: "old" }) }, ok: () => panel.visible && panel.going && Date.now() - began > 1500 && panel.row.output === "old" },
            { name: "toItsEnd", act: () => { win.visible = true }, ok: () => !panel.going && /begun\nended/.test(panel.row.output) && panel.row.last.ok },
            { name: "again", act: () => menu().runAgain(panel.row), ok: () => panel.visible && !!panel.row.running },
            { name: "againEnds", act: () => {}, ok: () => !panel.going && /ended/.test(panel.row.output) },
            { name: "hiddenIsLeft", act: () => { panel.close(); toast.hide(); win.visible = false; actions.here[action("List").id] = true; ended("List") }, ok: () => said === "" && !panel.visible && !toast.shown }
        ]
        onTriggered: {
            const s = steps[at]
            if (s) {
                const ok = s.ok()
                if (!ok && Date.now() - began < LIMIT_MS) return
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
            app = window(tmp, DRIVER.replace("LIMIT_MS", str(LIMIT_MS)), (HERE / "cli.py").read_text())
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_TASKS_DIR=str(tmp / "tasks"),
                       XDG_STATE_HOME=str(tmp / "state"), NIGHTDRIVE_BUILD_NO_UNIT="1", NIGHTDRIVE_TASKS_NO_SIGNALS="1")

            def cli(*argv):
                subprocess.run([sys.executable, str(HERE / "cli.py"), *argv], env=env, capture_output=True, text=True, check=True)
            cli("list-new", "Test")
            cli("add", "--list", "Test", "A task")
            cli("folder", "Test", str(tmp))
            for name, command, *more in (("List", "printf 'one\\n  two\\n'", "--show-result"), ("Deploy", "echo sent"), ("Bad", "echo no route; exit 3"),
                                         ("Slow", "echo begun; sleep 5; echo ended")):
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
