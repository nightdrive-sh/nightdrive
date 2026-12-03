#!/usr/bin/env python3
"""Tests for kept.py: the unsaved text a closed window keeps, files' and untitled docs' (⌘N, #4310) alike."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kept.py")


class KeptTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {**os.environ, "XDG_STATE_HOME": self.tmp.name}

    def tearDown(self):
        self.tmp.cleanup()

    def kept(self, cmd, entries=None):
        r = subprocess.run([sys.executable, "-I", SCRIPT, cmd], input=json.dumps(entries or []).encode(),
                           capture_output=True, env=self.env, check=True)
        return json.loads(r.stdout) if cmd == "take" else None

    def test_files_and_untitled_come_back_once(self):
        self.kept("keep", [{"path": "/tmp/a.txt", "text": "a", "base": "x"},
                           {"untitled": "Untitled", "dir": "/tmp", "text": "one", "base": "y"},
                           {"untitled": "Untitled 2", "dir": "/tmp", "text": "two", "base": "y"}])
        got = self.kept("take")
        self.assertEqual(sorted(k.get("path") or k["untitled"] for k in got), ["/tmp/a.txt", "Untitled", "Untitled 2"])
        self.assertEqual({k["untitled"]: k["text"] for k in got if "untitled" in k}, {"Untitled": "one", "Untitled 2": "two"})
        self.assertEqual(self.kept("take"), [])

    def test_the_same_untitled_kept_again_replaces_it(self):
        self.kept("keep", [{"untitled": "Untitled", "dir": "/tmp", "text": "old", "base": "y"}])
        self.kept("keep", [{"untitled": "Untitled", "dir": "/tmp", "text": "new", "base": "y"}])
        self.assertEqual([k["text"] for k in self.kept("take")], ["new"])


if __name__ == "__main__":
    unittest.main()
