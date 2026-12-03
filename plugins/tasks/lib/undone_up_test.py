#!/usr/bin/env python3
"""Undone of a task inside done ones reopens them up the chain (#4403, inner_done.reopen_up): `.github/ci/check.py
--test plugins/tasks/lib/undone_up_test.py`. #4396, inside #4364 inside #3185, was undone after both were done: #3185's
page said 3/3 while its Done named #4396 as open. Its Undo puts them all back as they were."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLAUDE = {"NIGHTDRIVE_MCP": "1"}


class UndoneUp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("XDG_", "NIGHTDRIVE_")) and k != "CLAUDECODE"}
        self.env.update(HOME=str(self.home), NIGHTDRIVE_TASKS_DIR=str(self.home / "tasks"),
                        XDG_STATE_HOME=str(self.home / "state"), XDG_CONFIG_HOME=str(self.home / "config"),
                        NIGHTDRIVE_TASKS_NO_SIGNALS="1")

    def tearDown(self):
        self.tmp.cleanup()

    def ok(self, *argv, **env):
        p = subprocess.run([sys.executable, str(HERE / "cli.py"), argv[0], "--json", *argv[1:]], capture_output=True,
                           text=True, env={**self.env, **env}, timeout=30, stdin=subprocess.DEVNULL)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def state(self, t):
        s = self.ok("show", str(t["number"]))
        return s["done"], s["ready"]

    def three(self):
        """top > mid > leaf, with a done sibling at each level, all done"""
        top = self.ok("add", "Top")
        mid = self.ok("add", "--parent", str(top["number"]), "Mid")
        side = self.ok("add", "--parent", str(top["number"]), "Side")
        leaf = self.ok("add", "--parent", str(mid["number"]), "Leaf")
        other = self.ok("add", "--parent", str(mid["number"]), "Other")
        for t in (leaf, other, side, mid, top):
            self.ok("done", str(t["number"]))
        return top, mid, side, leaf, other

    def test_undone_reopens_the_done_chain(self):
        top, mid, side, leaf, other = self.three()
        r = self.ok("undone", str(leaf["number"]))
        self.assertEqual(r["reopened"], [mid["number"], top["number"]])
        for t in (leaf, mid, top):
            self.assertEqual(self.state(t), (False, False), t["title"])
        for t in (side, other):
            self.assertEqual(self.state(t), (True, False), "its siblings stay done")

    def test_undo_puts_them_back(self):
        top, mid, _, leaf, _ = self.three()
        r = self.ok("undone", str(leaf["number"]))
        self.ok("restore", r["undo"])
        for t in (leaf, mid, top):
            self.assertEqual(self.state(t), (True, False), t["title"])

    def test_claudes_undone_too(self):
        top, mid, _, leaf, _ = self.three()
        self.ok("undone", str(leaf["number"]), **CLAUDE)
        self.assertEqual(self.state(top), (False, False))

    def test_review_above_leaves_review(self):
        """mid done, top in Review (its last piece done): undone of mid takes top out of Review"""
        top = self.ok("add", "Top")
        mid = self.ok("add", "--parent", str(top["number"]), "Mid")
        self.ok("done", str(mid["number"]))
        self.ok("done", str(top["number"]), **CLAUDE)
        self.assertEqual(self.state(top), (False, True))
        r = self.ok("undone", str(mid["number"]))
        self.assertEqual(r["reopened"], [top["number"]])
        self.assertEqual(self.state(top), (False, False))

    def test_open_parent_stays_as_it_is(self):
        top = self.ok("add", "Top")
        mid = self.ok("add", "--parent", str(top["number"]), "Mid")
        self.ok("add", "--parent", str(top["number"]), "Still open")     # so mid's done leaves top out of Review
        self.ok("done", str(mid["number"]))
        self.assertEqual(self.ok("undone", str(mid["number"]))["reopened"], [])


if __name__ == "__main__":
    unittest.main()
