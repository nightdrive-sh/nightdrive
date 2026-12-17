#!/usr/bin/env python3
"""One run per task (#4336, one_run.py): run with `.github/ci/check.py --test plugins/tasks/lib/one_run_test.py`.
#4335 got two sessions when the PM's tasks_run and a notification's Do task (`tasks do`, which is `tasks start`)
started it 120 ms apart. Two starts at the same moment, either way round, give one run, the other saying it is
already running; while it runs, Do task (`tasks start`, the window's), tasks_run, Ask and the terminal refuse with
that, a message goes to the live turn, and a turn launched a moment ago whose pid isn't written yet counts as alive.
Claude Code is work_test.py's fake."""

import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import handoff_test  # noqa: E402
import work_test  # noqa: E402

ALREADY = "is already running"      # TaskRuns.qml matches it to show the run instead of an error


class OneRun(unittest.TestCase):
    setUp, tearDown, tasks, fake_claude, calls, until, project = (getattr(work_test.Work, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until", "project"))
    fakes = handoff_test.Handoff.fakes

    def spawn(self, *argv):
        return subprocess.Popen([sys.executable, str(HERE / "cli.py"), *argv], env=self.env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def session(self):
        return self.tasks("show", "--json", "1").get("session")

    def both(self, first, second):
        """Two starts of #1 at the same moment: one run, the other refused with ALREADY"""
        a, b = self.spawn(*first), self.spawn(*second)
        outs = [(p.wait(30), *p.communicate()) for p in (a, b)]
        ok = [json.loads(o) for code, o, _ in outs if code == 0]
        refused = [e for code, _, e in outs if code != 0]
        self.assertEqual(len(ok), 1, outs)
        self.assertEqual(len(refused), 1, outs)
        self.assertIn(ALREADY, refused[0])
        return ok[0]

    def test_two_starts_at_once_give_one_run(self):
        for order in ((("run", "--json", "1"), ("start", "--json", "1")),
                      (("start", "--json", "1"), ("run", "--json", "1"))):
            with self.subTest(first=order[0][0]):
                self.tearDown()
                self.setUp()
                self.project()
                self.env["FAKE_SLEEP"] = "4"
                log = self.fakes()
                out = self.both(*order)
                self.assertEqual(self.session(), out["session"])    # the task names the run that runs
                self.calls(log, 1)
                time.sleep(1)
                self.assertEqual(len(self.calls(log, 1)), 1)        # Claude started once
                runs = self.tasks("runs", "--json")
                self.assertEqual([s for s, r in runs.items() if r["running"]], [out["session"]])

    def test_each_way_refuses_while_it_runs(self):
        self.project()
        self.env["FAKE_SLEEP"] = "6"
        log = self.fakes()
        sid = self.tasks("run", "--json", "1")["session"]
        for argv in (("start", "1"), ("start", "--plan", "1"), ("run", "1"), ("terminal", "1"), ("ask", "--text", "Why?", "1")):
            with self.subTest(argv=argv):
                p = self.tasks(*argv, ok=False)
                self.assertNotEqual(p.returncode, 0)
                self.assertTrue(any(w in p.stderr for w in (ALREADY, "is working", "has a turn running")), p.stderr)
        # A message goes to the live turn, not a second session
        said = self.tasks("say", "--json", "1", "And the docs.")
        self.assertTrue(said.get("sent") or said["queued"], said)
        self.assertEqual(self.session(), sid)
        time.sleep(0.5)
        self.assertEqual(len(self.calls(log, 1)), 1)
        self.assertFalse((self.home / "terminal.json").exists())

    def test_a_turn_still_starting_is_alive(self):
        """launch waits 1.5 s for the pid: a spec written a moment ago with no pid and no end is a turn starting"""
        code = ("import sys, json; sys.path.insert(0, sys.argv[1]); import runs, one_run\n"
                "runs.RUNS.mkdir(parents=True, exist_ok=True)\n"
                "runs.files('s1')['spec'].write_text('{}')\n"
                "print(json.dumps([one_run.alive('s1'), one_run.alive('s2'), one_run.alive('')]))")
        p = subprocess.run([sys.executable, "-I", "-c", code, str(HERE)], env=self.env, capture_output=True,
                           text=True, timeout=30)
        self.assertEqual(json.loads(p.stdout), [True, False, False], p.stderr)


if __name__ == "__main__":
    unittest.main()
