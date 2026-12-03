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


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class SessionsSignals(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % ((HERE / "SessionsSignals.js").as_uri(), json.dumps(LOOKS)))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\[.*\])", log)
        if not found:
            raise AssertionError("SessionsSignals.js didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def topics(self, i):
        """A look's events (session.status aside, test_status)"""
        return [(t, k) for t, _, k, kind in self.out[i] if kind == "event"]

    def status(self, i):
        return [(k, d["status"]) for t, d, k, kind in self.out[i] if kind == "state"]

    def test_first_look_and_started(self):
        self.assertEqual(self.topics(0), [])
        self.assertEqual(self.topics(1), [("session.started", "sid-b")])
        self.assertEqual(self.out[1][0][1], {"id": "sid-b", "name": "plain", "task": 0, "dir": "/home/u/dotfiles",
                                             "window": "b"})
        self.assertEqual(self.topics(2), [])

    def test_waiting(self):
        self.assertEqual(self.topics(3), [("session.waiting", "sid-a")])
        self.assertEqual(self.out[3][0][1], {"id": "sid-a", "name": "#3757 Signals 4b", "task": 3757,
                                             "dir": "/home/u/dotfiles", "window": "a", "reason": "permission",
                                             "what": "Bash"})
        self.assertEqual(self.topics(4), [("session.waiting", "sid-b")])   # a still asks: once
        self.assertEqual(self.out[4][0][1]["reason"], "question")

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


if __name__ == "__main__":
    unittest.main()
