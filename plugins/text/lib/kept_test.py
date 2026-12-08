#!/usr/bin/env python3
"""Tests for kept.py: the unsaved text a closed window keeps, files' and untitled docs' (⌘N, #4310) alike."""
import json
import os
import stat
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

    def kept(self, cmd, entries=None, ids=()):
        r = subprocess.run([sys.executable, "-I", SCRIPT, cmd, *ids], input=json.dumps(entries or []).encode(),
                           capture_output=True, env=self.env, check=True)
        return json.loads(r.stdout) if cmd == "list" else None

    def test_files_and_untitled_stay_until_dropped(self):
        self.kept("keep", [{"path": "/tmp/a.txt", "text": "a", "base": "x"},
                           {"untitled": "Untitled", "dir": "/tmp", "text": "one", "base": "y"},
                           {"untitled": "Untitled 2", "dir": "/tmp", "text": "two", "base": "y"}])
        got = self.kept("list")
        self.assertEqual(sorted(k.get("path") or k["untitled"] for k in got), ["/tmp/a.txt", "Untitled", "Untitled 2"])
        self.assertEqual({k["untitled"]: k["text"] for k in got if "untitled" in k}, {"Untitled": "one", "Untitled 2": "two"})
        # Listed isn't opened: each stays until the window says it has it
        self.assertEqual(self.kept("list"), got)
        self.kept("drop", ids=[got[0]["id"]])
        self.assertEqual(self.kept("list"), got[1:])
        self.kept("drop", ids=[k["id"] for k in got])
        self.assertEqual(self.kept("list"), [])

    def test_the_same_untitled_kept_again_replaces_it(self):
        self.kept("keep", [{"untitled": "Untitled", "dir": "/tmp", "text": "old", "base": "y"}])
        self.kept("keep", [{"untitled": "Untitled", "dir": "/tmp", "text": "new", "base": "y"}])
        self.assertEqual([k["text"] for k in self.kept("list")], ["new"])

    def test_only_the_user_can_read_them(self):
        folder = os.path.join(self.tmp.name, "nightdrive", "text", "unsaved")
        old = os.umask(0o022)
        self.addCleanup(os.umask, old)
        os.makedirs(folder)                              # as the first version left it, 0755
        entry = {"path": "/tmp/.env", "text": "KEY", "base": "x"}
        self.kept("keep", [entry])
        self.assertEqual(stat.S_IMODE(os.stat(folder).st_mode), 0o700)
        name = os.path.join(folder, self.kept("list")[0]["id"])
        self.assertEqual(stat.S_IMODE(os.stat(name).st_mode), 0o600)
        with open(name + ".tmp", "w"):                   # left by a crash, 0644
            pass
        self.kept("keep", [entry])
        self.assertEqual(stat.S_IMODE(os.stat(name).st_mode), 0o600)

    def test_drop_stays_in_its_folder(self):
        other = os.path.join(self.tmp.name, "nightdrive", "text", "other.json")
        self.kept("keep", [{"path": "/tmp/a", "text": "a", "base": "x"}])
        with open(other, "w"):
            pass
        self.kept("drop", ids=["../other.json"])
        self.assertTrue(os.path.exists(other))


if __name__ == "__main__":
    unittest.main()
