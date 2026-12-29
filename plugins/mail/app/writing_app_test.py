#!/usr/bin/env python3
"""The harness's reading of a Maildir while notmuch renames in it (writing_app.py's read, #6277): a message moved from new/
to cur/ meanwhile is counted, once, wherever the move falls. Without Mail or notmuch: the test makes the move itself.
`.github/ci/check.py --test plugins/mail/app/writing_app_test.py`"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from writing_app import Mail  # noqa: E402


class Reading(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="nm-")
        self.addCleanup(tmp.cleanup)
        self.m = Mail.__new__(Mail)         # only its folders: no app, server or database
        self.m.root = Path(tmp.name)
        for acc in ("one", "two"):
            for sub in ("cur", "new"):
                (self.m.root / acc / "Drafts" / sub).mkdir(parents=True)
        self.new = self.m.root / "two/Drafts/new/1.M1P1.host"
        self.new.write_text("Subject: boat\n\nHello\n")

    def move(self):
        """As notmuch insert ends: in cur/, with its flags"""
        if self.new.exists():
            self.new.rename(self.new.parent.parent / "cur" / f"{self.new.name}:2,DS")

    def moved_before(self, method, where):
        """Path's method, with the move made just before its first call on such a path"""
        real = getattr(Path, method)

        def call(path, *args, **kw):
            if where in str(path):
                self.move()
            return real(path, *args, **kw)
        return mock.patch.object(Path, method, call)

    def subjects(self):
        return [(acc, m["Subject"]) for acc, m in self.m.mail("Drafts")]

    def test_moved_between_the_list_and_the_read(self):
        with self.moved_before("read_bytes", "two/Drafts/new"):
            self.assertEqual(self.subjects(), [("two", "boat")])
        self.assertFalse(self.new.exists())

    def test_moved_between_the_lists_of_cur_and_new(self):
        with self.moved_before("iterdir", "two/Drafts/new"):
            self.assertEqual(self.subjects(), [("two", "boat")])
        self.assertFalse(self.new.exists())

    def test_none_and_no_such_folder(self):
        self.new.unlink()
        self.assertEqual((self.m.mail("Drafts"), self.m.read("two/Archive")), ([], []))


if __name__ == "__main__":
    unittest.main()
