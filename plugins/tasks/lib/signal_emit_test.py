#!/usr/bin/env python3
"""Tasks' signals (signal_emit.py, #3770): python3 signal_emit_test.py. Runs the real command against a throwaway
store, with a socket of its own standing in for the bus's emit socket, so no bus of the user's is touched."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


class Signals(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "run/nightdrive").mkdir(parents=True)
        self.bus = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.bus.bind(str(root / "run/nightdrive/emit.sock"))
        self.bus.settimeout(2)
        self.env = {"PATH": os.environ["PATH"], "HOME": str(root), "XDG_RUNTIME_DIR": str(root / "run"),
                    "NIGHTDRIVE_TASKS_DIR": str(root / "tasks"), "XDG_STATE_HOME": str(root / "state"),
                    "XDG_DATA_HOME": str(root / "data")}

    def tearDown(self):
        self.bus.close()
        self.tmp.cleanup()

    def tasks(self, *args, env=None):
        out = subprocess.run([sys.executable, str(HERE / "cli.py"), *args, "--json"], env={**self.env, **(env or {})},
                             capture_output=True, text=True, check=True).stdout
        return json.loads(out)

    def signal(self):
        return json.loads(self.bus.recv(65536))

    def test_add_done_snooze_trash(self):
        t = self.tasks("add", "--list", "Home", "--due", "2030-01-02 10:00", "Buy milk")
        s = self.signal()
        self.assertEqual((s["t"], s["kind"], s["src"], s["key"]), ("task.added", "event", "tasks", t["id"]))
        self.assertEqual(s["data"], {"id": t["id"], "number": t["number"], "title": "Buy milk", "list": "Home",
                                     "due": "2030-01-02T10:00", "by": "user", "undo": t["undo"]})
        self.tasks("snooze", "--until", "2030-01-03 9:00", t["id"])
        self.assertEqual((self.signal()["t"]), "task.snoozed")
        # Claude's done only says it is ready (#4054); the user's ticks it off
        self.tasks("done", t["id"], env={"NIGHTDRIVE_MCP": "1"})
        s = self.signal()
        self.assertEqual((s["t"], s["data"]["by"]), ("task.ready", "claude"))
        self.tasks("done", t["id"])
        s = self.signal()
        self.assertEqual((s["t"], s["data"]["by"]), ("task.done", "user"))
        self.tasks("trash", t["id"])
        self.assertEqual(self.signal()["t"], "task.trashed")

    def test_who_added_it(self):
        # A Claude Code session's own `tasks add` is Claude's (#3889); the window says user itself, even when it was
        # started from such a session's shell and has its CLAUDECODE
        for env, who in (({"CLAUDECODE": "1"}, "claude"), ({"NIGHTDRIVE_MCP": "1"}, "claude"),
                         ({"CLAUDECODE": "1", "NIGHTDRIVE_TASKS_BY": "user"}, "user"), ({}, "user")):
            self.tasks("add", "T", env=env)
            self.assertEqual(self.signal()["data"]["by"], who, env)

    def test_the_window_says_is_not_inherited(self):
        # A Claude session the window's Do task starts must not take the window's "user" along
        env = {**self.env, "NIGHTDRIVE_TASKS_BY": "user"}
        out = subprocess.run([sys.executable, "-c", "import os, signal_emit; print(os.environ.get('NIGHTDRIVE_TASKS_BY'))"],
                             cwd=str(HERE), env=env, capture_output=True, text=True, check=True).stdout
        self.assertEqual(out.strip(), "None")

    def test_moving_in_the_list_sends_nothing(self):
        t = self.tasks("add", "A")
        self.signal()
        self.tasks("move", "--to", "top", t["id"])
        self.bus.settimeout(0.2)
        with self.assertRaises(socket.timeout):
            self.bus.recv(65536)

    def test_due(self):
        t = self.tasks("add", "--due", "2000-01-01 9:00", "Old one")
        self.signal()
        subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, sys.argv[1]); import due; "
                        "due.spawn = lambda args: None; due.check()", str(HERE)], env=self.env, check=True)
        s = self.signal()
        self.assertEqual((s["t"], s["data"]["id"], s["data"]["title"]), ("task.due", t["id"], "Old one"))
        self.assertNotIn("by", s["data"])

    def test_a_run_asking(self):
        # permit.py's card, for Companion's push (#4361): a permission names the tool only, never its input
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import signal_emit; "
                "signal_emit.asking(7, '#7 Bins', 'sid1', 'Bash', {'command': 'curl -u me:hunter2 x'}); "
                "signal_emit.asking(0, '', 'sid2', 'AskUserQuestion', {'questions': [{'question': 'Which?'}]})")
        subprocess.run([sys.executable, "-I", "-c", code, str(HERE)], env=self.env, check=True)
        s = self.signal()
        self.assertEqual((s["t"], s["key"]), ("task.asking", "sid1"))
        self.assertEqual(s["data"], {"number": 7, "name": "#7 Bins", "sid": "sid1", "reason": "permission",
                                     "tool": "Bash", "what": ""})
        self.assertNotIn("hunter2", json.dumps(s))
        s = self.signal()
        self.assertEqual(s["data"], {"number": 0, "name": "", "sid": "sid2", "reason": "question",
                                     "tool": "AskUserQuestion", "what": "Which?"})

    def test_a_test_window_sends_nothing(self):
        # Tasks' test window on a tasks dir of its own has the desktop's XDG_RUNTIME_DIR, but its tasks aren't real
        self.tasks("add", "Imported", env={"NIGHTDRIVE_TASKS_NO_SIGNALS": "1"})
        self.bus.settimeout(0.2)
        with self.assertRaises(socket.timeout):
            self.bus.recv(65536)

    def test_no_bus_no_failure(self):
        self.bus.close()
        os.unlink(Path(self.env["XDG_RUNTIME_DIR"]) / "nightdrive/emit.sock")
        self.assertEqual(self.tasks("add", "Still works")["title"], "Still works")


if __name__ == "__main__":
    unittest.main()
