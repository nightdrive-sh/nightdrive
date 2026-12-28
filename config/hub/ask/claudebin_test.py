"""Which Claude Code the Ask service runs (claudebin.py, #6180): the newest version, also after an update.

    .github/ci/check.py --test config/hub/ask/claudebin_test.py
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import claudebin  # noqa: E402


class ClaudeBinTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "home"
        self.home.mkdir()
        self.versions = Path(tmp.name) / "versions"
        self.versions.mkdir()

    def add(self, name, text="#!/bin/sh\n", mode=0o755):
        path = self.versions / name
        path.write_text(text)
        path.chmod(mode)
        return path

    def test_the_newest_also_after_an_update(self):
        self.add("2.1.99")
        old = self.add("2.1.100")
        link = claudebin.current(self.versions, self.home)
        self.assertEqual(link, str(self.home / ".local/bin/claude"))
        self.assertEqual(os.readlink(link), str(old), "by number, not by letters")
        new = self.add("2.2.0")
        old.unlink()        # Claude Code removes the old ones in time
        self.assertEqual(os.readlink(claudebin.current(self.versions, self.home)), str(new))
        self.assertEqual(os.listdir(str(self.home / ".local/bin")), ["claude"])

    def test_not_one_that_cannot_run(self):
        good = self.add("2.1.5")
        self.add("2.1.6", text="")
        self.add("2.1.7", mode=0o644)
        self.add("2.1.8.tmp.123")
        self.add("2.1.5-beta.1")
        (self.versions / "2.1.9").mkdir()
        self.assertEqual(claudebin.newest(self.versions), good)

    def test_none_or_a_program(self):
        with self.assertRaises(OSError):
            claudebin.current(self.versions, self.home)
        self.assertEqual(claudebin.current("/usr/bin/claude", self.home), "/usr/bin/claude")


if __name__ == "__main__":
    unittest.main()
