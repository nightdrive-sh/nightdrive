#!/usr/bin/env python3
"""A new Ask Claude conversation's start (#4945): `.github/ci/check.py --test config/quickshell/askclaude_start_test.py`.
Try's suggestions (AskClaudeTry.js) are only what this desktop can do: one whose plugin isn't installed is left out,
About this window (a screenshot, send-capture --shot) is always there, and there are never more than MAX. The keys under the field
(AskClaudeKeys.js) list none of the conversation's ⌘ keys (the demo's card has no row of them, #5488), only stop while
Claude works and copy, and while the keys are in the start, how to choose and go back.

The .js files are QML's JavaScript, so they run in Quickshell (offscreen), as askclaude_unsure_test.py does."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

RUNNER = """
import QtQuick
import Quickshell
import "%s" as Try
import "%s" as Keys
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const out = { max: Try.MAX, all: Try.ALL.length, lists: {}, footers: {} }
            for (const [name, ids] of Object.entries(%s))
                out.lists[name] = Try.list(id => ids.indexOf(id) >= 0)
            for (const [name, p] of Object.entries(%s))
                out.footers[name] = Keys.footer(p)
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
"""

INSTALLED = {
    "none": [],
    "calendar": ["calendar"],
    "everything": ["calendar", "tasks", "mail", "deck", "disk-usage"],
}
BASE = {"listenOnly": False, "browsing": False, "windowed": False, "card": False, "busy": False, "needs": "",
        "copy": "", "picking": False}
FOOTERS = {
    "new": BASE,
    "busy": dict(BASE, busy=True),
    "busy_card": dict(BASE, busy=True, card=True),
    "selected": dict(BASE, copy="Cmd+C: copy"),
    "picking": dict(BASE, picking=True),
    "browsing_history": dict(BASE, browsing=True, picking=True),
}


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class AskClaudeStart(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % ((HERE / "AskClaudeTry.js").as_uri(), (HERE / "AskClaudeKeys.js").as_uri(),
                                       json.dumps(INSTALLED), json.dumps(FOOTERS)))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("AskClaudeTry.js or AskClaudeKeys.js didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def labels(self, name):
        return [s["label"] for s in self.out["lists"][name]]

    def test_about_this_window_is_on_every_desktop(self):
        self.assertEqual(self.labels("none"), ["About this window"])
        self.assertTrue(self.out["lists"]["none"][0]["capture"])

    def test_a_suggestion_needs_its_plugin(self):
        self.assertEqual(self.labels("calendar"), ["About this window", "What's on today?"])

    def test_never_more_than_max(self):
        self.assertGreater(self.out["all"], self.out["max"])
        self.assertEqual(len(self.labels("everything")), self.out["max"])

    def test_each_sent_suggestion_has_its_words(self):
        for s in self.out["lists"]["everything"]:
            self.assertTrue(s.get("capture") or s.get("ask"), s["label"])

    def test_the_conversation_lists_only_what_is_at_hand(self):
        f = self.out["footers"]
        self.assertEqual(f["new"], "")
        self.assertEqual(f["busy"], "Ctrl+C: stop")
        self.assertEqual(f["busy_card"], "")      # the card's own buttons answer it
        self.assertEqual(f["selected"], "Cmd+C: copy")
        for text in f.values():
            self.assertNotIn("Cmd+H", text)
            self.assertNotIn("Cmd+O", text)

    def test_picking_says_how_to_choose_and_go_back(self):
        footer = self.out["footers"]["picking"]
        self.assertIn("Enter: choose", footer)
        self.assertIn("Esc: back", footer)
        self.assertNotIn("Cmd+H", footer)

    def test_the_history_keeps_its_own_keys(self):
        self.assertIn("Enter: open", self.out["footers"]["browsing_history"])


if __name__ == "__main__":
    unittest.main()
