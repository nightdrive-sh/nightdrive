"""A scan for the sessions that didn't answer isn't "no sessions" (#5954): the look keeps those it knew, and an empty list
counts as none only once a scan has answered. The real `cached` runs a stand-in claude-sessions.

    .github/ci/check.py --test config/companion/lib/sessionscan_test.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sessions  # noqa: E402
import sessionscan  # noqa: E402

CACHED = os.path.join(HERE, "../../topbar/scripts/cached")
RUN = {"address": "", "id": "0123abcd-0000-4000-8000-00000000cafe", "dir": "/w", "status": "busy", "task": 7,
       "title": "A run", "list": "Nightdrive"}
WINDOW = {"address": "0xa1", "id": "4567abcd-0000-4000-8000-00000000cafe", "dir": "/p"}
CLIENTS = [{"address": "0xa1", "title": "✳ x"}]


class ScanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        shutil.copy(CACHED, self.tmp)
        self.script = os.path.join(self.tmp, "claude-sessions")
        self.clients = CLIENTS
        # A live process named claude, for the window's session
        claude = os.path.join(self.tmp, "claude")
        shutil.copy(shutil.which("sleep"), claude)
        self.claude = subprocess.Popen([claude, "60"])
        self.addCleanup(self.end)
        self.window = {**WINDOW, "pid": self.claude.pid}
        for p in (mock.patch.object(sessions, "SESSIONS", self.script),
                  mock.patch.object(sessions, "_run_json",
                                    lambda argv, d: self.clients if argv[-1] == "clients" else d),
                  mock.patch.object(sessions, "STATE", self.tmp),
                  mock.patch.object(sessions.transcript, "last", return_value=""),
                  # nothing kept between scans (cached), so each look is this test's own
                  mock.patch.dict(os.environ)):
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop("XDG_RUNTIME_DIR", None)
        self.sessions = sessions.Sessions()

    def end(self):
        self.claude.kill()
        self.claude.wait()

    def look(self, rows, code=0, before=""):
        with open(self.script, "w") as f:
            f.write(f"#!/bin/bash\n{before}\ncat <<'END'\n{'' if rows is None else json.dumps(rows)}\nEND\nexit {code}\n")
        os.chmod(self.script, 0o755)
        return sorted(s["id"] for s in self.sessions.look())

    BOTH = ["0xa1", "run-" + RUN["id"]]

    def test_a_scan_too_slow_keeps_them(self):
        self.assertEqual(self.look([self.window, RUN]), self.BOTH)
        self.assertFalse(self.sessions.blind)
        with mock.patch.object(sessionscan, "TIMEOUT", 0.2):
            self.assertEqual(self.look([], before="sleep 1"), self.BOTH)
        self.assertTrue(self.sessions.blind)          # nor are they written to the Hub as they were
        self.assertEqual(self.sessions.look(), [])    # the same scan's answer, late: they ended
        self.assertTrue(self.sessions.known)

    def test_a_scan_that_never_ends_is_stopped(self):
        with mock.patch.object(sessionscan, "TIMEOUT", 0.2), mock.patch.object(sessionscan, "GIVE_UP", 0):
            began = time.monotonic()
            self.look([], before="sleep 30")
            self.assertLess(time.monotonic() - began, 10)
        self.assertIsNone(self.sessions.scan.running)
        self.assertEqual(self.look([RUN]), self.BOTH[1:])

    def test_tasks_or_hyprland_without_an_answer(self):
        self.look([self.window, RUN])
        self.assertEqual(self.look([self.window], code=1), self.BOTH)
        self.assertEqual(self.look(None, code=1), self.BOTH)
        self.clients = None
        self.assertEqual(self.look([self.window, RUN]), self.BOTH)
        self.assertTrue(self.sessions.blind)
        self.clients = []                             # the window closed, whatever the scan says
        self.assertEqual(self.look(None, code=1), self.BOTH[1:])

    def test_an_ended_session_isnt_typed_into(self):
        """Its terminal is still open, with a shell in it"""
        self.look([self.window, RUN])
        self.assertEqual(self.look([], code=1), self.BOTH[1:])      # the windows were read: it isn't among them
        self.look([self.window, RUN])
        self.end()
        self.assertEqual(self.look(None, code=1), self.BOTH[1:])
        with self.assertRaises(ValueError):
            self.sessions.window("0xa1")

    def test_a_run_now_in_a_terminal_is_there_once(self):
        self.look([RUN])
        self.assertEqual(self.look([{**self.window, "id": RUN["id"]}], code=1), ["0xa1"])

    def test_not_known_before_hyprland_answered(self):
        self.clients = None
        with mock.patch.object(sessions.shutil, "which", return_value="/usr/bin/hyprctl"):
            self.assertEqual(self.look([self.window]), [])
            self.assertFalse(self.sessions.known)
            self.clients = CLIENTS
            self.assertEqual(self.look([self.window]), ["0xa1"])
            self.assertTrue(self.sessions.known)

    def test_not_known_before_the_first_answer(self):
        self.assertEqual(self.look(None, code=1), [])
        self.assertFalse(self.sessions.known)
        self.assertEqual(self.look([]), [])
        self.assertTrue(self.sessions.known)


if __name__ == "__main__":
    unittest.main()
