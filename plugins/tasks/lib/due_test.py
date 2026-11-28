#!/usr/bin/env python3
"""How due.py starts a task's notification: python3 due_test.py. The timer's oneshot service ends as soon as `tasks due`
returns, and systemd stops what is left in its cgroup. A systemd-run left running as a child (Popen) was stopped with
it before it had made the notification's unit: 5 of 10 runs showed nothing (#3326, as unit-failed's in #3313). So
systemd-run is waited for, and only without one does the notification get a process of its own."""

import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

# CI runs the tests with python3 -I, which leaves the script's own folder off the path
sys.path.insert(0, str(Path(__file__).resolve().parent))

import due  # noqa: E402


class Spawn(unittest.TestCase):
    def spawn(self, which="/usr/bin/systemd-run", run=None, env=None):
        run = run or mock.Mock(return_value=subprocess.CompletedProcess([], 0))
        with mock.patch.object(due.shutil, "which", return_value=which), \
                mock.patch.object(due.subprocess, "run", run), \
                mock.patch.object(due.subprocess, "Popen") as popen, \
                mock.patch.dict(due.os.environ, env or {}, clear=True):
            due.spawn(["notice", "uid-1"])
        return run, popen

    def test_waits_for_systemd_run(self):
        run, popen = self.spawn()
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[:2], ["systemd-run", "--user"])
        self.assertEqual(cmd[-2:], ["notice", "uid-1"])
        self.assertIn("timeout", run.call_args.kwargs)
        popen.assert_not_called()

    def test_carries_the_store(self):
        # The unit starts from the user manager's environment: a store of its own (a test's, the sandbox's) goes along
        run, _ = self.spawn(env={"NIGHTDRIVE_TASKS_DIR": "/x/tasks", "XDG_STATE_HOME": "/x/state", "OTHER": "1"})
        cmd = run.call_args.args[0]
        self.assertIn("--setenv=NIGHTDRIVE_TASKS_DIR=/x/tasks", cmd)
        self.assertIn("--setenv=XDG_STATE_HOME=/x/state", cmd)
        self.assertFalse(any("OTHER" in c for c in cmd))
        self.assertLess(cmd.index("--setenv=XDG_STATE_HOME=/x/state"), cmd.index("--"))

    def test_without_a_user_manager(self):
        run, popen = self.spawn(run=mock.Mock(return_value=subprocess.CompletedProcess([], 1)))
        popen.assert_called_once()
        self.assertEqual(popen.call_args.args[0][-2:], ["notice", "uid-1"])
        self.assertTrue(popen.call_args.kwargs.get("start_new_session"))

    def test_without_systemd_run(self):
        run, popen = self.spawn(which=None)
        run.assert_not_called()
        self.assertEqual(popen.call_args.args[0][0], sys.executable)

    def test_slow_systemd_run_shows_it_once(self):
        _, popen = self.spawn(run=mock.Mock(side_effect=subprocess.TimeoutExpired("systemd-run", 20)))
        popen.assert_not_called()


class FakeTask:
    def __init__(self, uid):
        self.uid = uid

    def get(self, k):
        return {"UID": self.uid, "SUMMARY": "Task " + self.uid}.get(k, "")

    def time(self, k):
        return due.datetime(2026, 1, 1, 9, 0) if k == "DUE" else None


class OnTheBus(unittest.TestCase):
    """With the bus taking task.due, its default rule shows the notification (#3777): Tasks shows only many at once,
    and that not when the user muted default:task.due. With no bus, Tasks shows them itself, as before."""

    def check(self, n, bus=True, muted=False):
        tasks = [({"name": "L"}, None, FakeTask(f"u{i}")) for i in range(n)]
        row = lambda lst, t, now: {"id": t.uid, "title": t.get("SUMMARY"), "note": "Note\nmore", "list": "L",
                                   "due": "2026-01-01T09:00", "due_label": "Today 9:00"}
        with mock.patch.object(due.store, "load", return_value=tasks), mock.patch.object(due.store, "write"), \
                mock.patch.object(due, "read_seen", return_value={}), mock.patch.object(due.cli, "row", row), \
                mock.patch.object(due.cli, "is_done", return_value=False), \
                mock.patch.object(due.signal_emit, "send", return_value=bus) as send, \
                mock.patch.object(due.signal_emit, "muted", return_value=muted), \
                mock.patch.object(due, "spawn") as spawn:
            due.check()
        return send, [c.args[0][0] for c in spawn.call_args_list]

    def test_few_are_the_bus_own(self):
        send, spawned = self.check(2)
        self.assertEqual(spawned, [])
        data = send.call_args.args[1]
        self.assertEqual((data["text"], data["batch"]), ("Today 9:00\nNote", 2))

    def test_many_shown_here_unless_muted(self):
        self.assertEqual(self.check(4)[1], ["many"])
        self.assertEqual(self.check(4, muted=True)[1], [])

    def test_no_bus(self):
        self.assertEqual(self.check(2, bus=False)[1], ["notice", "notice"])
        self.assertEqual(self.check(4, bus=False, muted=True)[1], ["many"])


if __name__ == "__main__":
    unittest.main()
