#!/usr/bin/env python3
"""Tests for drafts.py, AppDraft's drafts on the disk (#5048); what it shares with Text's kept.py is in kept_test.py.
`.github/ci/check.py --test config/quickshell/kit/drafts_test.py`"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "drafts.py")


class DraftsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = tmp.name
        self.env = {**os.environ, "XDG_STATE_HOME": tmp.name}

    def run_it(self, *args, value=None, ok=True):
        r = subprocess.run([sys.executable, "-I", SCRIPT, *args], input=json.dumps(value).encode(), capture_output=True, env=self.env)
        self.assertEqual(r.returncode == 0, ok, r.stderr)
        return json.loads(r.stdout) if r.stdout else None

    def window(self):
        p = subprocess.Popen(["sleep", "60"])
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        return p

    def test_put_together_from_the_last_windows(self):
        self.run_it("tasks", "keep", "a.json", value={"to": "one"})
        self.run_it("tasks", "keep", "b.json", value={"to": "two"})
        me = str(self.window().pid)
        self.assertEqual([(d["id"], d["mine"]) for d in self.run_it("tasks", "take", "--owner", me)], [("a.json", False), ("b.json", False)])
        self.run_it("tasks", "keep", "c.json", "--owner", me, "--over", "a.json", "b.json", "c.json", value=["one", "two"])
        self.assertEqual(self.run_it("tasks", "take", "--owner", me), [{"id": "c.json", "value": ["one", "two"], "mine": True}])

    def test_another_open_windows_is_left_alone(self):
        self.run_it("tasks", "keep", "a.json", "--owner", str(self.window().pid), value="hers")
        self.assertEqual(self.run_it("tasks", "take", "--owner", str(self.window().pid)), [])

    def test_each_app_has_its_own(self):
        self.run_it("tasks", "keep", "a.json", value="x")
        self.assertEqual(self.run_it("calendar", "list"), [])
        self.run_it("calendar", "drop", "a.json")
        self.assertEqual(len(self.run_it("tasks", "list")), 1)
        self.run_it("../tasks", "list", ok=False)

    def test_cut_short_it_takes_nothing_away(self):
        self.run_it("tasks", "keep", "a.json", value="whole")
        cut = subprocess.run([sys.executable, "-I", SCRIPT, "tasks", "keep", "b.json", "--over", "a.json"], input=b'"ha',
                             capture_output=True, env=self.env)
        self.assertNotEqual(cut.returncode, 0)
        self.assertEqual([d["value"] for d in self.run_it("tasks", "list")], ["whole"])


if __name__ == "__main__":
    unittest.main()
