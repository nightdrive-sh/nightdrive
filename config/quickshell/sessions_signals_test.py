#!/usr/bin/env python3
"""The Claude Code sessions' signals (SessionsSignals.js, #3757): `python3 config/quickshell/sessions_signals_test.py`.
Nothing on the first look (the shell just started); then session.started for a new session, but not for an old one
first seen now; session.waiting once as it starts to ask, with question or permission; session.done once as it signs
off with ✅; session.ended only after it has stayed missing GONE_AFTER seconds, and not when it comes back sooner.

The .js is QML's JavaScript, so it runs in Quickshell (offscreen), as askclaude_cards_test.py does."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Runs the looks in order, each [seen, now], carrying the state; prints each look's signals
RUNNER = """
import QtQuick
import Quickshell
import "%s" as Sig
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            let state = null
            const out = []
            for (const [seen, now] of %s) {
                const r = Sig.step(state, seen, now)
                state = r.next
                out.push(r.out)
            }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
"""

T = 1_764_000_000


def s(addr, **kw):
    return {"address": addr, "id": "sid-" + addr, "name": "#3757 Signals 4b", "dir": "/home/u/dotfiles",
            "started": T - 1000, **kw}


LOOKS = [
    [[s("a")], T],                                                   # 0: first look: nothing
    [[s("a"), s("b", started=T - 5, name="plain")], T + 4],          # 1: b is new
    [[s("a"), s("b"), s("c", started=T - 4000, state="working")], T + 8],   # 2: c is old, first seen: no started
    [[s("a", asking=True, waitingFor="Bash"), s("b"), s("c")], T + 12],                            # 3: a asks permission
    [[s("a", asking=True, waitingFor="Bash"), s("b", asking=True, waitingFor="input needed"), s("c")], T + 16],  # 4
    [[s("a", done=True, last="✅ Valmis: #3757"), s("b"), s("c")], T + 20],                        # 5: a done
    [[s("a", done=True), s("c")], T + 24],                           # 6: b missing
    [[s("a", done=True), s("c")], T + 30],                           # 7: still under GONE_AFTER
    [[s("a", done=True)], T + 34],                                   # 8: b gone (10 s); c missing
    [[s("a", done=True), s("c")], T + 38],                           # 9: c back: nothing
]


# The id arrives a look after the window (claude-sessions gives "" until the record exists), then /clear gives the
# same window a new one, then it closes: every key it had ends "ended" (#4761)
KEY_LOOKS = [
    [[], T],
    [[s("w", id="", started=T - 2)], T + 4],                         # 1: its window, no id yet: keyed by address
    [[s("w", started=T - 2)], T + 8],                                # 2: the id comes, status unchanged
    [[s("w", id="sid-new", started=T - 2, state="working")], T + 12],   # 3: /clear: a new id
    [[], T + 16],                                                    # 4: missing
    [[], T + 30],                                                    # 5: gone
]


def run_looks(looks):
    with tempfile.TemporaryDirectory() as tmp:
        shell = Path(tmp) / "shell.qml"
        shell.write_text(RUNNER % ((HERE / "SessionsSignals.js").as_uri(), json.dumps(looks)))
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
        run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
    log = run.stdout + run.stderr
    found = re.search(r"RESULT (\[.*\])", log)
    if not found:
        raise AssertionError("SessionsSignals.js didn't run:\n" + log)
    return json.loads(found.group(1))


# Companion opens a session by its window (#5034): hyprctl's address, with the 0x the bar leaves out; none for a Tasks run
WINDOW_LOOKS = [
    [[s("aaaaf9d1cef0"), s("task-run1", task=5034)], T],
    [[s("aaaaf9d1cef0", asking=True, waitingFor="input needed"), s("task-run1", task=5034, done=True)], T + 4],
]


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class SessionsSignals(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run_looks(LOOKS)
        cls.keyed = run_looks(KEY_LOOKS)
        cls.windows = run_looks(WINDOW_LOOKS)

    def topics(self, i):
        """A look's events (session.status aside, test_status)"""
        return [(t, k) for t, _, k, kind in self.out[i] if kind == "event"]

    def status(self, i):
        return [(k, d["status"]) for t, d, k, kind in self.out[i] if kind == "state"]

    def test_first_look_and_started(self):
        self.assertEqual(self.topics(0), [])
        self.assertEqual(self.topics(1), [("session.started", "sid-b")])
        self.assertEqual(self.out[1][0][1], {"id": "sid-b", "name": "plain", "task": 0, "dir": "/home/u/dotfiles",
                                             "window": "0xb"})
        self.assertEqual(self.topics(2), [])

    def test_waiting(self):
        self.assertEqual(self.topics(3), [("session.waiting", "sid-a")])
        self.assertEqual(self.out[3][0][1], {"id": "sid-a", "name": "#3757 Signals 4b", "task": 3757,
                                             "dir": "/home/u/dotfiles", "window": "0xa", "reason": "permission",
                                             "what": "Bash"})
        self.assertEqual(self.topics(4), [("session.waiting", "sid-b")])   # a still asks: once
        self.assertEqual(self.out[4][0][1]["reason"], "question")

    def test_window(self):
        self.assertEqual([(t, d["window"]) for t, d, _, kind in self.windows[1] if kind == "event"],
                         [("session.waiting", "0xaaaaf9d1cef0"), ("session.done", "")])

    def test_done(self):
        self.assertEqual(self.topics(5), [("session.done", "sid-a")])
        self.assertEqual(self.out[5][0][1]["last"], "✅ Valmis: #3757")
        self.assertNotIn("session.done", [t for t, _ in self.topics(6) + self.topics(7)])

    def test_ended(self):
        self.assertEqual(self.out[6], [])
        self.assertEqual(self.out[7], [])
        self.assertEqual(self.topics(8), [("session.ended", "sid-b")])
        self.assertEqual(self.out[9], [])

    def test_status(self):
        # On the first look too, then only as it changes, and "ended" last
        self.assertEqual(self.status(0), [("sid-a", "waiting")])
        self.assertEqual(self.status(1), [("sid-b", "waiting")])
        self.assertEqual(self.status(2), [("sid-c", "working")])
        self.assertEqual(self.status(3), [("sid-a", "asking"), ("sid-c", "waiting")])   # c's turn ended
        self.assertEqual(self.status(5), [("sid-a", "done"), ("sid-b", "waiting")])
        self.assertEqual(self.status(8), [("sid-b", "ended")])
        self.assertEqual(self.out[3][0][1]["task"], 3757)

    def test_key_moves(self):
        # Each look's states, then the last status every key was left with: none stays "waiting" on the bus
        looks = [[(k, d["status"]) for t, d, k, kind in look if kind == "state"] for look in self.keyed]
        self.assertEqual(looks[1], [("w", "waiting")])
        self.assertEqual(looks[2], [("w", "ended"), ("sid-w", "waiting")])
        self.assertEqual(looks[3], [("sid-w", "ended"), ("sid-new", "working")])
        self.assertEqual(looks[4], [])
        self.assertEqual(looks[5], [("sid-new", "ended")])
        self.assertEqual([(t, k) for t, _, k, kind in self.keyed[5] if kind == "event"],
                         [("session.ended", "sid-new")])
        last = {}
        for look in looks:
            last.update(look)
        self.assertEqual(last, {"w": "ended", "sid-w": "ended", "sid-new": "ended"})
        # Its key moving isn't a new session
        self.assertEqual([t for look in self.keyed[2:4] for t, _, _, kind in look if kind == "event"], [])


if __name__ == "__main__":
    unittest.main()
