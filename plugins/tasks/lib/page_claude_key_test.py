#!/usr/bin/env python3
"""⌘J on a task's page shows Claude where the note and Claude take turns (#5591): `.github/ci/check.py --test
plugins/tasks/lib/page_claude_key_test.py`.

In a window narrower than a wide page (980 px), a task's page shows Note / Claude as a switch, and ⌘J did nothing
there: it only showed or hid a project's manager, and returned on a page. Now it switches to Claude with the keys in
its message field, and again back to the note with the keys on the page. A wide page, both showing, is as before. The
whole window (app/shell.qml) runs in Quickshell offscreen over the real lib/cli.py; ⌘J comes as Ctrl+J and Meta+J."""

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
        id: tc; when: false; name: "pageclaudekey"; parent: keyRoot
        property var out: ({})
        function until(f) { const end = Date.now() + 60000; while (!f() && Date.now() < end) wait(30); return !!f() }
        function state() {
            return { pane: taskPage.made().pane, wide: taskPage.made().wide, typing: taskPage.messaging,
                     keysOnPage: keyRoot.activeFocus }
        }
        function press(meta) {
            keyClick(Qt.Key_J, meta ? Qt.MetaModifier : Qt.ControlModifier)
            wait(200)
            return state()
        }
        function go() {
            try { run() } catch (e) { out.error = String(e) + " " + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        function run() {
            until(() => win.whole && win.tasks.length > 0)
            keyRoot.anchors.fill = undefined
            keyRoot.width = 720; keyRoot.height = 900
            win.openNumber(1)
            until(() => taskPage.made().task.number === 1)
            wait(500)
            keyRoot.forceActiveFocus()
            out.narrowBefore = state()
            out.narrowFirst = press(false)
            out.narrowSecond = press(false)
            out.narrowMeta = press(true)
            press(true)
            keyRoot.width = 1400
            wait(300)
            keyRoot.forceActiveFocus()
            out.wideBefore = state()
            out.wideAfter = press(false)
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class PageClaudeKey(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            app = window(tmp, DRIVER, (HERE / "cli.py").read_text(), "import QtTest\n")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_TASKS_DIR=str(tmp / "tasks"),
                       XDG_STATE_HOME=str(tmp / "state"))
            r = subprocess.run([sys.executable, str(HERE / "cli.py"), "add", "--json", "--list", "Main",
                                "A task to talk about"], env=env, capture_output=True, text=True, check=True)
            assert json.loads(r.stdout)["id"]
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=150)
        cls.log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", cls.log)
        if not found:
            raise AssertionError("The window didn't run:\n" + cls.log[-4000:])
        cls.r = json.loads(found.group(1))
        assert "error" not in cls.r, (cls.r, cls.log[-2000:])

    def test_the_narrow_page_starts_on_the_note(self):
        got = self.r["narrowBefore"]
        self.assertFalse(got["wide"], got)
        self.assertEqual(got["pane"], 0, got)

    def test_cmd_j_shows_claude_with_the_keys_in_its_field(self):
        got = self.r["narrowFirst"]
        self.assertEqual(got["pane"], 1, self.r)
        self.assertTrue(got["typing"], self.r)

    def test_cmd_j_again_goes_back_to_the_note(self):
        got = self.r["narrowSecond"]
        self.assertEqual(got["pane"], 0, self.r)
        self.assertFalse(got["typing"], self.r)
        self.assertTrue(got["keysOnPage"], self.r)

    def test_meta_j_does_the_same(self):
        self.assertEqual(self.r["narrowMeta"]["pane"], 1, self.r)

    def test_a_wide_page_is_as_before(self):
        before, after = self.r["wideBefore"], self.r["wideAfter"]
        self.assertTrue(before["wide"], self.r)
        self.assertEqual(after, before, self.r)


if __name__ == "__main__":
    unittest.main()
