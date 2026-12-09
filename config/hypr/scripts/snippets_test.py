#!/usr/bin/env python3
"""snippets set/remove never write over a snippets.json that doesn't parse, and a file of the wrong shape doesn't
crash `list` (the daemon reads the same way) (#4749). Runs the script in a home of its own: `.github/ci/check.py --test
config/hypr/scripts/snippets_test.py`."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "snippets"


class Snippets(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.file = self.home / ".config/nightdrive/snippets.json"
        self.file.parent.mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def run_script(self, *args, stdin=""):
        env = {k: v for k, v in os.environ.items() if not k.startswith("XDG_")}
        env["HOME"] = str(self.home)
        return subprocess.run([sys.executable, "-I", str(SCRIPT), *args], env=env, input=stdin,
                              capture_output=True, text=True, timeout=30)

    def test_set_and_remove(self):
        self.assertEqual(self.run_script("set", "@@", "me@example.com").returncode, 0)
        self.assertEqual(self.run_script("set", "sig", "-", stdin="Best,\nMe\n").returncode, 0)
        rows = json.loads(self.run_script("list").stdout)
        self.assertEqual(rows, [{"trigger": "@@", "text": "me@example.com"}, {"trigger": "sig", "text": "Best,\nMe"}])
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.run_script("remove", "@@").returncode, 0)
        self.assertEqual(json.loads(self.run_script("list").stdout), [{"trigger": "sig", "text": "Best,\nMe"}])

    def test_broken_file_is_kept(self):
        broken = '[{"trigger": "@@", "text": "me@example.com"},\n'   # cut short, as by a hand edit
        self.file.write_text(broken)
        for args in (("set", "x", "y"), ("remove", "@@")):
            p = self.run_script(*args)
            self.assertNotEqual(p.returncode, 0, args)
            self.assertIn("nothing was changed", p.stderr)
            self.assertEqual(self.file.read_text(), broken)
        self.assertEqual(json.loads(self.run_script("list").stdout), [])

    def test_object_at_the_top_is_kept_and_list_doesnt_crash(self):
        data = '{"@@": "me@example.com"}\n'
        self.file.write_text(data)
        p = self.run_script("list")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout), [])
        self.assertNotEqual(self.run_script("set", "x", "y").returncode, 0)
        self.assertEqual(self.file.read_text(), data)

    def test_odd_rows_are_passed_over(self):
        data = json.dumps(["x", {"trigger": 3, "text": "a"}, {"trigger": "ok", "text": "fine"}])
        self.file.write_text(data)
        self.assertEqual(json.loads(self.run_script("list").stdout), [{"trigger": "ok", "text": "fine"}])
        # ... but set doesn't write back only the good ones
        self.assertNotEqual(self.run_script("set", "x", "y").returncode, 0)
        self.assertEqual(self.file.read_text(), data)


if __name__ == "__main__":
    unittest.main()
