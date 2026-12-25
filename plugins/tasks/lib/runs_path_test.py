#!/usr/bin/env python3
"""A run finds the user's own commands whatever PATH it was started with (#5984): run with `.github/ci/check.py --test
plugins/tasks/lib/runs_path_test.py`. The Tasks window started from the launcher has no ~/.local/bin in its PATH, and
its runs didn't find `nightdrive`; one that has it gets it once."""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import handoff_test  # noqa: E402
import work_test  # noqa: E402


class RunsPath(unittest.TestCase):
    setUp, tearDown, tasks, fake_claude, calls, until, project = (getattr(work_test.Work, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until", "project"))
    fakes, ended, events = (getattr(handoff_test.Handoff, n) for n in ("fakes", "ended", "events"))

    def path_of_run(self, path):
        self.project()
        self.fakes()
        self.env["PATH"] = path
        sid = self.tasks("start", "--json", "1")["session"]
        self.ended(sid, 1)
        spec = next(self.home.rglob(f"runs/{sid}.json"))
        return json.loads(spec.read_text(encoding="utf-8"))["env"]["PATH"].split(":")

    def test_added_when_missing(self):
        self.assertNotIn(f"{self.home}/.local/bin", self.env["PATH"].split(":"))
        given = self.env["PATH"]
        self.assertEqual(self.path_of_run(given), given.split(":") + [f"{self.home}/.local/bin"])

    def test_not_twice(self):
        given = f"{self.home}/.local/bin:{self.env['PATH']}"
        self.assertEqual(self.path_of_run(given), given.split(":"))


if __name__ == "__main__":
    unittest.main()
