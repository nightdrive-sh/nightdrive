#!/usr/bin/env python3
"""Saving a message's attachments (parts.py, #4307): to the downloads folder by default, into the folder Save to…
picked with --to, never over a file there. notmuch is stood in for: raw() gives each part's number as its bytes."""

import contextlib
import io
import json
import os
import sys
import tempfile
import time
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


class Prune(unittest.TestCase):
    """The attachments' cache is cleared of what is old (#4715): it kept every opened, dragged or forwarded file."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cache = Path(self.tmp.name) / "parts"
        for p in (mock.patch.object(parts, "PARTS", str(self.cache)),
                  mock.patch.object(parts, "OUTBOX", str(Path(self.tmp.name) / "no-outbox"))):
            p.start()
            self.addCleanup(p.stop)

    def folder(self, name, age, newer=None):
        d = self.cache / name
        d.mkdir(parents=True)
        f = d / "a.pdf"
        f.write_bytes(b"x")
        t = time.time() - age
        os.utime(f, (t, t))
        if newer is not None:
            g = d / "b.pdf"
            g.write_bytes(b"y")
            os.utime(g, (time.time() - newer,) * 2)
        os.utime(d, (t, t))
        return d

    def test_old_go_new_stay(self):
        old = self.folder("old", 2 * 86400)
        new = self.folder("new", 3600)
        touched = self.folder("touched", 2 * 86400, newer=60)
        self.assertEqual(run("prune"), {"removed": 1})
        self.assertFalse(old.exists())
        self.assertTrue(new.exists() and touched.exists())

    def test_what_a_message_still_attaches_stays(self):
        # A forward being written (its path given), and a send that failed, waiting in the outbox (#4715 review)
        writing = self.folder("writing", 3 * 86400)
        failed = self.folder("failed", 3 * 86400)
        old = self.folder("old", 3 * 86400)
        box = Path(self.tmp.name) / "outbox"
        box.mkdir()
        (box / "j1.json").write_text(json.dumps({"f": {"attachments": [str(failed / "a.pdf")]}}))
        (box / "broken.json").write_text("{")
        with mock.patch.object(parts, "OUTBOX", str(box)):
            self.assertEqual(run("prune", str(writing / "a.pdf")), {"removed": 1})
        self.assertTrue(writing.exists() and failed.exists())
        self.assertFalse(old.exists())

    def test_no_cache_yet(self):
        self.assertEqual(run("prune"), {"removed": 0})


if __name__ == "__main__":
    unittest.main()
