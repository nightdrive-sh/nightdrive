#!/usr/bin/env python3
"""A sort, its undo or a folder's delete killed midway (#5843): `.github/ci/check.py --test
plugins/mail/lib/sort_killed_test.py`. A timeout on a notmuch lock ended it between moving the files and tagging them:
mail back in INBOX without the inbox tag isn't shown there, and the second try found nothing left to move. Here the
process is killed at a chosen point, on the throwaway notmuch database of sorting_test.py. Reaches no server."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import sorting_test  # noqa: E402

HERE = Path(__file__).resolve().parent
SHOP = ("n1@shop.fi", "n2@shop.fi")
# Where it ends: with one of the files moved, with all moved and not indexed, and with all indexed
POINTS = {"one": "one = move.move_one\ndef first(*a):\n    one(*a)\n    die()\nmove.move_one = first",
          "moved": "move.index = die",
          "indexed": "index = move.index\ndef then():\n    index()\n    die()\nmove.index = then"}


@unittest.skipUnless(sorting_test.shutil.which("notmuch"), "needs notmuch")
class Killed(unittest.TestCase):
    S = sorting_test.Sorting
    deliver, notmuch, run_lib, folder_of, tags = S.deliver, S.notmuch, S.run_lib, S.folder_of, S.tags
    count = S.count
    del S

    def setUp(self):
        sorting_test.Sorting.setUp(self)
        self.run_lib("folders.py", "create", "acc", "Offers")

    def each_point(self):
        for point in POINTS:
            self.setUp()
            yield point

    def killed(self, point, call):
        """call (Python, with sorting and folder_delete imported) in a process that kills itself at the point."""
        code = (f"import os, signal, sys\nsys.path.insert(0, {str(HERE)!r})\nimport folder_delete, move, sorting\n"
                f"def die(*a):\n    os.kill(os.getpid(), signal.SIGKILL)\n{POINTS[point]}\n{call}\n")
        p = subprocess.run([sys.executable, "-c", code], env=self.env, capture_output=True, text=True)
        self.assertEqual(p.returncode, -9, p.stderr)

    def shown(self):
        """What the inbox shows of the shop's mail, once the folders have been read."""
        self.notmuch("new", "--quiet", "--no-hooks")
        return self.count("folder:acc/INBOX and tag:inbox and from:news@shop.fi")

    def test_undo(self):
        for point in self.each_point():
            step = self.run_lib("sorting.py", "learn", "acc", "Offers", SHOP[0])
            self.killed(point, f"sorting.undo({step!r})")
            # Before any second try: all that is in INBOX is shown there, and isn't new mail to announce or sort
            self.assertEqual(self.shown(), 1 if point == "one" else 2, point)
            self.assertEqual(self.count("tag:notified and from:news@shop.fi"), 2)
            self.assertEqual(self.run_lib("sorting.py", "undo", json.dumps(step)), {"undone": True})
            self.assertEqual(self.shown(), 2, point)

    def test_undo_again_at_once(self):
        for point in self.each_point():
            step = self.run_lib("sorting.py", "learn", "acc", "Offers", SHOP[0])
            self.killed(point, f"sorting.undo({step!r})")
            self.assertEqual(self.run_lib("sorting.py", "undo", json.dumps(step)), {"undone": True})
            self.assertEqual(self.shown(), 2, point)

    def test_learn_again(self):
        for synced in (False, True):
            for point in self.each_point():
                self.killed(point, f"sorting.learn('acc', 'Offers', ['{SHOP[0]}'], False)")
                if synced:
                    self.notmuch("new", "--quiet", "--no-hooks")
                out = self.run_lib("sorting.py", "learn", "acc", "Offers", SHOP[0])
                self.assertNotIn("failed", out)
                for mid in SHOP:
                    self.assertEqual(self.folder_of(mid), ["Offers"], point)
                    self.assertNotIn("inbox", self.tags(mid), point)
                self.assertIn("inbox", self.tags("a1@b.c"))

    def test_folder_delete(self):
        for point in self.each_point():
            self.run_lib("sorting.py", "learn", "acc", "Offers", SHOP[0])
            self.killed(point, "folder_delete.move_back('acc', 'Offers')")
            self.assertEqual(self.shown(), 1 if point == "one" else 2, point)


if __name__ == "__main__":
    unittest.main()
