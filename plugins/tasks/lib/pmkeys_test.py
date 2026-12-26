#!/usr/bin/env python3
"""A project's Project Manager by the keys alone (#5397): `.github/ci/check.py --test plugins/tasks/lib/pmkeys_test.py`.

The whole window (app/shell.qml) runs in Quickshell offscreen on projects of its own, with QtTest's keys sent to the
window as the user's are:
- ↓ past the list's last task goes to the PM's field (a held ↓ stays on the last task), ↑ in its empty field back.
- m from the sidebar, where the keys stay after a project is picked there, goes to the PM's field too: it did nothing.
- While the PM asks, m frames its question's first option, and the card takes the task page's keys (ClaudePermit,
  #5392): ↓ ↑ j k from option to option, ↓ past the last to the field (Other), ↑ back, ⏎ answers.
`pm show` and `runs` are stand-ins (the Asks project's session runs and asks), and an answer is only written down."""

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

# In cli.py's place: the real one, but each project's PM has a session, the Asks one's asking; an answer is written down
CLI = r"""
import json, os, subprocess, sys
args = sys.argv[1:]
asks = os.environ["ASKS"]
if args[:3] == ["pm", "--json", "show"]:
    print(json.dumps({"session": "s-" + args[-1], "name": "PM", "thread": []}))
    sys.exit(0)
if args[:2] == ["runs", "--json"]:
    ask = {"id": "q1", "tool": "AskUserQuestion", "at": 0,
           "input": {"questions": [{"question": "Which first?", "options": [{"label": "A"}, {"label": "B"}]}]}}
    print(json.dumps({"s-" + asks: {"running": True, "queued": 0, "status": "", "message": "", "at": 1, "ask": ask,
                                    "started": 1, "background": []}}))
    sys.exit(0)
if args[:2] == ["pm", "--json"] and "permit" in args:
    with open(os.environ["CALLS"], "a") as f:
        f.write(" ".join(args[2:]) + "\n")
    print("{}")
    sys.exit(0)
sys.exit(subprocess.run([sys.executable, os.environ["REAL_CLI"]] + args).returncode)
"""

DRIVER = r"""
    Timer { running: true; interval: 100; onTriggered: tc.go() }
    TestCase {
        id: tc; when: false; name: "pmkeys"; parent: keyRoot
        property var out: ({})
        function until(f) { const end = Date.now() + 60000; while (!f() && Date.now() < end) wait(30); return !!f() }
        function find(item, test) {
            if (test(item)) return item
            for (const ch of item.children) { const f = find(ch, test); if (f) return f }
            return null
        }
        function card() { return find(pmPane, i => typeof i.takeKeys === "function" && i.keyButtons !== undefined) }
        function open(name) {
            win.pickSource(win.sources.findIndex(s => s.kind === "list" && s.name === name))
            until(() => pmPane.made().readFor === pmPane.listId && pmPane.listId !== "")
            wait(300)
            win.pane = "list"
            win.keysBack()
        }
        function go() {
            try { steps() } catch (e) { out.error = String(e) + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        function steps() {
            until(() => win.whole)
            open("Plain")
            out.beside = win.pmBeside
            // ↓ through the list: a held one stops at the last task, a fresh one goes on to the field
            win.moveTo(0)
            keyClick(Qt.Key_Down)
            out.second = [win.current, pmPane.typing]
            keyClick(Qt.Key_J)
            // QtTest has no held key: its repeat straight to the window's keys
            taskKeys.pressed({ key: Qt.Key_Down, text: "", modifiers: 0, isAutoRepeat: true })
            out.held = [win.current, pmPane.typing]
            keyClick(Qt.Key_Down)
            out.pastLast = [win.current, pmPane.typing]
            // ↑ in the empty field: back to the list, its last task still picked; j there isn't typed
            keyClick(Qt.Key_Up)
            out.back = [pmPane.typing, keyRoot.activeFocus, win.current]
            keyClick(Qt.Key_K)
            out.afterK = win.current
            // With words in the field ↑ stays in it
            keyClick(Qt.Key_M)
            keyClick(Qt.Key_X)
            keyClick(Qt.Key_Up)
            out.upWithText = [pmPane.typing, pmPane.made().draft]
            keyClick(Qt.Key_Escape)

            // The sidebar has the keys (a project picked there): m to the PM's field
            win.pane = "side"
            win.keysBack()
            keyClick(Qt.Key_M)
            out.fromSide = pmPane.typing
            keyClick(Qt.Key_Escape)

            // The PM asks: m frames its first option; the card's keys as a task's
            open("Asks")
            until(() => !!card() && card().visible)
            keyClick(Qt.Key_M)
            const c = card()
            out.m = [c.keyAt, pmPane.typing]
            keyClick(Qt.Key_J); out.j = c.keyAt
            keyClick(Qt.Key_K); out.k = c.keyAt
            keyClick(Qt.Key_Down)
            keyClick(Qt.Key_Down)
            out.other = [c.keyAt, pmPane.typing]
            keyClick(Qt.Key_Up)
            out.upToCard = [c.keyAt, pmPane.typing]
            keyClick(Qt.Key_Up); keyClick(Qt.Key_Up)
            out.leftCard = [c.keyAt, keyRoot.activeFocus]
            // ↓ past the last task goes to the card too
            win.moveTo(win.shown.length - 1)
            keyClick(Qt.Key_Down)
            wait(50)                // focusPm hands over a moment later (Qt.callLater)
            out.downToCard = c.keyAt
            keyClick(Qt.Key_J)
            keyClick(Qt.Key_Return)
            until(() => !cli.busy)
            wait(300)
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class PmKeys(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            app = window(tmp, DRIVER, CLI, "import QtTest\n")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_TASKS_DIR=str(tmp / "tasks"),
                       XDG_STATE_HOME=str(tmp / "state"), REAL_CLI=str(HERE / "cli.py"), CALLS=str(tmp / "calls"))
            (tmp / "calls").write_text("")

            def cli(*args):
                r = subprocess.run([sys.executable, str(HERE / "cli.py"), args[0], "--json", *args[1:]], env=env,
                                   capture_output=True, text=True, check=True)
                return json.loads(r.stdout)
            for name in ("Plain", "Asks"):
                for x in "abc":
                    cli("add", "--list", name, name + x)
            lists = {x["name"]: x["id"] for x in cli("list", "--view", "all")["lists"]}
            for name in ("Plain", "Asks"):
                cli("list-pin", "--", lists[name])
            env["ASKS"] = lists["Asks"]
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=150)
            cls.calls = (tmp / "calls").read_text().splitlines()
            cls.asks = lists["Asks"]
        cls.log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", cls.log)
        if not found:
            raise AssertionError("The window didn't run:\n" + cls.log[-4000:])
        cls.r = json.loads(found.group(1))

    def same(self, **want):
        self.assertEqual({k: self.r.get(k) for k in want}, want, (self.r, self.log[-1500:]))

    def test_down_past_the_last_task_goes_to_the_field_and_up_back(self):
        self.same(error=None, beside=True, second=[1, False], held=[2, False], pastLast=[2, True],
                  back=[False, True, 2], afterK=1, upWithText=[True, "x"])

    def test_m_from_the_sidebar(self):
        self.same(fromSide=True)

    def test_the_question_card_by_the_keys(self):
        self.same(m=[0, False], j=1, k=0, other=[-1, True], upToCard=[1, False], leftCard=[-1, True], downToCard=0)
        self.assertEqual(self.calls, ["--answer=B --request=q1 -- permit " + self.asks + " allow"], self.log[-1500:])


if __name__ == "__main__":
    unittest.main()
