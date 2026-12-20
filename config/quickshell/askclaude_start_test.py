#!/usr/bin/env python3
"""A new Ask Claude conversation's start (#4945): `.github/ci/check.py --test config/quickshell/askclaude_start_test.py`.
Since #5508 the start (↑ in the empty field) is your last requests alone (AskClaudeStartRows.js): never the one open
nor one in a window of its own, at most MAX at first and MORE more each time older ones are asked for (#5569), the
newest at the foot, and ↑↓ / k j, Tab, Enter and Esc do there what they did; a letter goes on
in the field. The keys under the field (AskClaudeKeys.js) list none of the conversation's ⌘ keys (the demo's card has no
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
            const out = { max: Rows.MAX, more: Rows.MORE, rows: {}, actions: {}, steps: {}, footers: {}, shown: {}, grow: {} }
            const c = %s
            for (const [name, k] of Object.entries(c.rows))
                out.rows[name] = Rows.rows(c.convs, k.open, id => k.kept.indexOf(id) >= 0, k.max).map(r => r.id)
            for (const [name, k] of Object.entries(c.keys))
                out.actions[name] = Rows.action(k[0], k[1], k[2])
            for (const [name, k] of Object.entries(c.steps))
                out.steps[name] = Rows.step(k[0], k[1], k[2])
            for (const [name, k] of Object.entries(c.shown))
                out.shown[name] = Rows.shown(c.convs.slice(0, 6), k).map(r => r.id)
            for (const [name, k] of Object.entries(c.grow))
                out.grow[name] = Rows.grow(k[0], k[1])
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
        "fresh": {"open": "", "kept": []},
        "open_one": {"open": "c0", "kept": []},
        "in_window": {"open": "", "kept": ["c1", "c2"]},
        "five": {"open": "", "kept": [], "max": 5},
    },
    # [Qt key's name, its text, Ctrl or ⌘ held]
    "keys": {
        "up": ["Up", "", False], "k": ["K", "k", False], "down": ["Down", "", False], "j": ["J", "j", False],
        "tab": ["Tab", "\t", False], "return": ["Return", "\r", False], "enter": ["Enter", "\r", False],
        "esc": ["Escape", "\u001b", False], "letter": ["", "w", False], "ctrl_j": ["J", "\n", True],
        "ctrl_letter": ["", "w", True],
    },
    # [current, by, rows]
    # how many listed
    "shown": {"three": 3, "all": 10},
    # [listed, all there are]
    "grow": {"first": [3, 20], "near_end": [8, 10], "at_end": [10, 10], "few": [2, 2]},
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

    def test_the_last_requests_newest_first_at_most_max(self):
        self.assertEqual(self.out["rows"]["fresh"], [f"c{i}" for i in range(self.out["max"])])
        self.assertEqual(len(self.out["rows"]["five"]), 5)

    def test_the_newest_at_the_foot(self):
        self.assertEqual(self.out["shown"]["three"], ["c2", "c1", "c0"])
        self.assertEqual(self.out["shown"]["all"], ["c5", "c4", "c3", "c2", "c1", "c0"])

    def test_older_ones_come_more_at_a_time_until_there_are_none(self):
        g = self.out["grow"]
        self.assertEqual(self.out["more"], 5)
        self.assertEqual(g["first"], 3 + self.out["more"])
        self.assertEqual(g["near_end"], 10)
        self.assertEqual(g["at_end"], 10)
        self.assertEqual(g["few"], 2)

    def test_not_the_open_one_nor_one_in_a_window(self):
        self.assertNotIn("c0", self.out["rows"]["open_one"])
        self.assertEqual(self.out["rows"]["in_window"], ["c0", "c3", "c4"])

    def test_keys_move_choose_and_go_back(self):
        a = self.out["actions"]
        self.assertEqual([a["up"], a["k"]], ["up", "up"])
        self.assertEqual([a["down"], a["j"], a["tab"]], ["down", "down", "down"])
        self.assertEqual([a["return"], a["enter"]], ["choose", "choose"])
        self.assertEqual(a["esc"], "back")

    def test_a_letter_goes_on_in_the_field(self):
        a = self.out["actions"]
        self.assertEqual(a["letter"], "type")
        self.assertEqual(a["ctrl_j"], "")         # ⌘J / Ctrl+J isn't j
        self.assertEqual(a["ctrl_letter"], "")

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

    def test_the_history_keeps_its_own_keys(self):
        self.assertIn("Enter: open", self.out["footers"]["browsing_history"])


if __name__ == "__main__":
    unittest.main()
