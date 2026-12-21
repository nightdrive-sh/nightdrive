#!/usr/bin/env python3
"""A new Ask Claude conversation's start (#4945): `.github/ci/check.py --test config/quickshell/askclaude_start_test.py`.
Since #5508 the start (↑ in the empty field) is your last requests alone (AskClaudeStartRows.js): never the one open,
MAX in view at first and VIEW once older ones are asked for, then it scrolls (#5611), the newest at the foot, and ↑↓ /
k j, Tab, PgUp PgDn Home End, Enter and Esc or ⌘H do there what they did; a letter goes on in the field. ⌘H opens the
same list (the card's separate history went in #5611), so one in a window of its own is listed too. The keys under the field (AskClaudeKeys.js) list none of the conversation's ⌘ keys (the demo's card has no
row of them, #5488), only stop while Claude works and copy, and the start has none (no Try, heading or key hints).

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
import "%s" as Rows
import "%s" as Keys
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const out = { max: Rows.MAX, view: Rows.VIEW, rows: {}, actions: {}, steps: {}, footers: {}, shown: {}, inView: {} }
            const c = %s
            for (const [name, k] of Object.entries(c.rows))
                out.rows[name] = Rows.rows(c.convs, k.open).map(r => r.id)
            for (const [name, k] of Object.entries(c.keys))
                out.actions[name] = Rows.action(k[0], k[1], k[2])
            for (const [name, k] of Object.entries(c.steps))
                out.steps[name] = Rows.step(k[0], k[1], k[2])
            for (const [name, k] of Object.entries(c.shown))
                out.shown[name] = Rows.shown(c.convs.slice(0, 6), k).map(r => r.id)
            for (const [name, k] of Object.entries(c.inView))
                out.inView[name] = Rows.inView(k[0], k[1])
            for (const [name, p] of Object.entries(%s))
                out.footers[name] = Keys.footer(p)
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
"""

CONVS = [{"id": f"c{i}", "title": f"Request {i}", "last": 1000 - i, "status": "ok"} for i in range(6)]
CASES = {
    "convs": CONVS + [None, {"title": "no id"}],
    "rows": {
        "fresh": {"open": ""},
        "open_one": {"open": "c0"},
    },
    # [Qt key's name, its text, Ctrl or ⌘ held]
    "keys": {
        "up": ["Up", "", False], "k": ["K", "k", False], "down": ["Down", "", False], "j": ["J", "j", False],
        "tab": ["Tab", "\t", False], "return": ["Return", "\r", False], "enter": ["Enter", "\r", False],
        "esc": ["Escape", "\u001b", False], "letter": ["", "w", False], "ctrl_j": ["J", "\n", True],
        "ctrl_letter": ["", "w", True], "cmd_h": ["H", "h", True], "h": ["H", "h", False],
        "pgup": ["PageUp", "", False], "pgdn": ["PageDown", "", False], "home": ["Home", "", False], "end": ["End", "", False],
    },
    # [current, by, rows]
    # how many listed
    "shown": {"three": 3, "all": 10},
    # [rows listed, grown]
    "inView": {"first": [20, False], "grown": [20, True], "few": [2, True], "few_first": [2, False]},
    "steps": {"up_from_last": [2, -1, 3], "up_at_top": [0, -1, 3], "down_past_last": [2, 1, 3], "down": [0, 1, 3]},
}
BASE = {"listenOnly": False, "browsing": False, "windowed": False, "card": False, "busy": False, "needs": "",
        "copy": "", "picking": False}
FOOTERS = {
    "new": BASE,
    "busy": dict(BASE, busy=True),
    "busy_card": dict(BASE, busy=True, card=True),
    "selected": dict(BASE, copy="Cmd+C: copy"),
    "browsing_history": dict(BASE, browsing=True),
}


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class AskClaudeStart(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % ((HERE / "AskClaudeStartRows.js").as_uri(), (HERE / "AskClaudeKeys.js").as_uri(),
                                       json.dumps(CASES), json.dumps(FOOTERS)))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("AskClaudeStartRows.js or AskClaudeKeys.js didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def test_every_request_newest_first(self):
        self.assertEqual(self.out["rows"]["fresh"], [f"c{i}" for i in range(6)])

    def test_the_newest_at_the_foot(self):
        self.assertEqual(self.out["shown"]["three"], ["c2", "c1", "c0"])
        self.assertEqual(self.out["shown"]["all"], ["c5", "c4", "c3", "c2", "c1", "c0"])

    def test_three_then_a_few_more_then_it_scrolls(self):
        v = self.out["inView"]
        self.assertEqual(v["first"], 3)
        self.assertEqual(v["grown"], self.out["view"])
        self.assertGreater(self.out["view"], 3)
        self.assertEqual([v["few"], v["few_first"]], [2, 2])

    def test_not_the_open_one(self):
        self.assertEqual(self.out["rows"]["open_one"], ["c1", "c2", "c3", "c4", "c5"])

    def test_keys_move_choose_and_go_back(self):
        a = self.out["actions"]
        self.assertEqual([a["up"], a["k"]], ["up", "up"])
        self.assertEqual([a["down"], a["j"], a["tab"]], ["down", "down", "down"])
        self.assertEqual([a["return"], a["enter"]], ["choose", "choose"])
        self.assertEqual([a["esc"], a["cmd_h"]], ["back", "back"])
        self.assertEqual([a["pgup"], a["pgdn"], a["home"], a["end"]], ["pageup", "pagedown", "first", "last"])

    def test_a_letter_goes_on_in_the_field(self):
        a = self.out["actions"]
        self.assertEqual(a["letter"], "type")
        self.assertEqual(a["ctrl_j"], "")         # ⌘J / Ctrl+J isn't j
        self.assertEqual(a["ctrl_letter"], "")
        self.assertEqual(a["h"], "type")          # h is a letter; ⌘H closes

    def test_down_past_the_last_gives_the_keys_back(self):
        st = self.out["steps"]
        self.assertEqual(st["up_from_last"], 1)
        self.assertEqual(st["up_at_top"], 0)
        self.assertEqual(st["down"], 1)
        self.assertEqual(st["down_past_last"], -1)

    def test_the_conversation_lists_only_what_is_at_hand(self):
        f = self.out["footers"]
        self.assertEqual(f["new"], "")
        self.assertEqual(f["busy"], "Ctrl+C: stop")
        self.assertEqual(f["busy_card"], "")      # the card's own buttons answer it
        self.assertEqual(f["selected"], "Cmd+C: copy")
        for text in f.values():
            self.assertNotIn("Cmd+H", text)
            self.assertNotIn("Cmd+O", text)

    def test_the_start_has_no_key_hints(self):
        self.assertEqual(self.out["footers"]["new"], "")

    def test_the_history_is_the_same_list_without_key_hints(self):
        self.assertEqual(self.out["footers"]["browsing_history"], "")


if __name__ == "__main__":
    unittest.main()
