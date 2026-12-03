#!/usr/bin/env python3
"""Saving a message's attachments (parts.py, #4307): to the downloads folder by default, into the folder Save to…
picked with --to, never over a file there. notmuch is stood in for: raw() gives each part's number as its bytes."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import parts  # noqa: E402


def run(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        parts.main(["parts.py", *args])
    return json.loads(out.getvalue())


class Save(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.downloads = self.root / "Downloads"
        patches = [mock.patch.object(parts, "raw", lambda msgid, part=None: f"part {part}".encode()),
                   mock.patch.object(parts, "downloads", lambda: str(self.downloads))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_downloads_by_default(self):
        r = run("save", "id@x", "2", "page.html")
        self.assertEqual(r["path"], str(self.downloads / "page.html"))
        self.assertEqual((self.downloads / "page.html").read_bytes(), b"part 2")

    def test_to_a_folder(self):
        to = self.root / "picked"
        r = run("save", "--to", str(to), "id@x", "3", "report.pdf")
        self.assertEqual(r["path"], str(to / "report.pdf"))
        self.assertEqual((to / "report.pdf").read_bytes(), b"part 3")
        self.assertFalse(self.downloads.exists())

    def test_not_over_a_file(self):
        to = self.root / "picked"
        to.mkdir()
        (to / "report.pdf").write_bytes(b"mine")
        r = run("save", "--to", str(to), "id@x", "3", "report.pdf")
        self.assertEqual(Path(r["path"]).name, "report (2).pdf")
        self.assertEqual((to / "report.pdf").read_bytes(), b"mine")

    def test_all_to_a_folder(self):
        to = self.root / "picked"
        r = run("save-all", "--to", str(to), "id@x", "2", "a.txt", "3", "b.txt")
        self.assertEqual(r["paths"], [str(to / "a.txt"), str(to / "b.txt")])
        self.assertEqual((to / "b.txt").read_bytes(), b"part 3")

    def test_unsafe_name_stays_inside(self):
        to = self.root / "picked"
        r = run("save", "--to", str(to), "id@x", "2", "../../evil.sh")
        self.assertEqual(Path(r["path"]).parent, to)


if __name__ == "__main__":
    unittest.main()
