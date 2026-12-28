#!/usr/bin/env python3
"""downloads.py knows every pinned download, and tells a missing one from a server's bad moment. Asks the net nothing."""
import io
import os
import re
import subprocess
import sys
import unittest
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import downloads  # noqa: E402

# Files with a sha256 that isn't a download's of ours: cargo fetches these itself
OTHER = {"plugins/studio/engine/Cargo.lock"}


class Pins(unittest.TestCase):
    def test_every_file_with_a_sum_is_known(self):
        r = subprocess.run(["git", "-c", "safe.directory=*", "grep", "-lE", r"\b[0-9a-f]{64}\b|https://\S+/releases/download/v?[0-9]",
                            "--", ":!*_test.py", ":!*.md"], cwd=downloads.ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(set(r.stdout.split()) - OTHER, set(downloads.SOURCES))

    def test_each_gives_whole_addresses(self):
        for path, urls in downloads.SOURCES.items():
            got = urls(path)
            sums = len(set(re.findall(r"\b[0-9a-f]{64}\b", downloads.read(path))))
            self.assertGreaterEqual(len(got), max(1, sums), path)
            for u in got:
                self.assertRegex(u, r"^https://[^\s{}$]+[^/\s{}$]$", path)

    def test_lan_mouse_is_a_release(self):
        """Upstream deletes its builds of main (#6181)"""
        self.assertRegex(downloads.conf("plugins/lan-mouse/release.conf")["tag"], r"^v\d+(\.\d+)+$")


class Answer(io.BytesIO):
    status = 200


class Ask(unittest.TestCase):
    def ask(self, *answers):
        self.asked = 0

        def opener(req, timeout):
            a = answers[self.asked]
            self.asked += 1
            if isinstance(a, int):
                raise urllib.error.HTTPError(req.full_url, a, "", {}, None)
            if isinstance(a, Exception):
                raise a
            return a
        return downloads.ask("https://example.invalid/x", opener, pause=0)

    def test_there(self):
        self.assertIsNone(self.ask(Answer()))

    def test_gone_is_final(self):
        self.assertEqual((self.ask(404), self.asked), ("404", 1))

    def test_a_bad_moment_is_asked_again(self):
        self.assertIsNone(self.ask(503, urllib.error.URLError("timed out"), Answer()))
        self.assertEqual(self.ask(503, 503, 503), "503")


if __name__ == "__main__":
    unittest.main()
