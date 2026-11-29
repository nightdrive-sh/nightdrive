#!/usr/bin/env python3
"""Renaming one of your own folders (#3791): `.github/ci/check.py --test plugins/mail/lib/rename_test.py`. The
throwaway notmuch database and account of sorting_test.py: an unreachable server renames nothing; without one the
folder, its mail (tags kept), its sync state and its rules take the new name. Reaches no server."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import sorting_test  # noqa: E402


@unittest.skipUnless(sorting_test.shutil.which("notmuch"), "needs notmuch")
class Rename(unittest.TestCase):
    # sorting_test's setup and helpers, without its tests (a Sorting in this module's names would run them again)
    S = sorting_test.Sorting
    setUp, deliver, notmuch, run_lib, folder_of, tags = S.setUp, S.deliver, S.notmuch, S.run_lib, S.folder_of, S.tags
    del S

    def test_rename(self):
        self.run_lib("folders.py", "create", "acc", "Offers")
        self.run_lib("sorting.py", "learn", "acc", "Offers", "n1@shop.fi")
        self.notmuch("tag", "+flagged", "--", "id:n2@shop.fi")
        (self.root / "acc" / "Offers" / ".mbsyncstate").write_text("FarUidValidity 1\n")

        # The server can't be reached (a closed port): nothing renamed
        failed = self.run_lib("folders.py", "rename", "acc", "Offers", "Deals", ok=False)
        self.assertIn("Nothing was renamed", failed["error"])
        self.assertEqual(self.folder_of("n2@shop.fi"), ["Offers"])

        for bad in ("Inbox", "a/b", "", "Nothing"):
            self.assertIn("error", self.run_lib("folders.py", "rename", "acc", "Offers", bad, ok=False), bad)
        self.assertIn("error", self.run_lib("folders.py", "rename", "acc", "Gone", "X", ok=False))

        # Without a server account in isyncrc, the folder here: its mail, tags, sync state and rules
        (self.dir / "config" / "isyncrc").unlink()
        out = self.run_lib("folders.py", "rename", "acc", "Offers", " Deals ")
        self.assertEqual(out, {"folder": "Deals", "was": "Offers", "rules": 1, "server": False, "channel": None})
        self.assertEqual(self.run_lib("folders.py", "list"), {"folders": {"acc": ["Deals"]}})
        self.assertEqual(self.folder_of("n2@shop.fi"), ["Deals"])
        self.assertIn("flagged", self.tags("n2@shop.fi"))
        self.assertTrue((self.root / "acc" / "Deals" / ".mbsyncstate").exists())
        self.assertEqual([r["folder"] for r in self.run_lib("rules.py", "list")["rules"]], ["Deals"])
        # The same name is nothing to do; another case of it is a rename
        self.assertEqual(self.run_lib("folders.py", "rename", "acc", "Deals", "Deals")["folder"], "Deals")
        self.assertEqual(self.run_lib("folders.py", "rename", "acc", "Deals", "deals")["folder"], "deals")
        self.assertEqual(json.dumps(self.run_lib("folders.py", "list")), '{"folders": {"acc": ["deals"]}}')


if __name__ == "__main__":
    unittest.main()
