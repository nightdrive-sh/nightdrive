#!/usr/bin/env python3
"""A move that fails for some of its messages (#5840): `.github/ci/check.py --test plugins/mail/lib/move_partial_test.py`.
The rest still move, are tagged and named for their undo, and the error is told with them. The throwaway notmuch
database of sorting_test.py; what can't be moved is in a second account whose folders are read-only, or a file that
stands where a folder should. Reaches no server."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import move  # noqa: E402
import sorting_test  # noqa: E402

HERE = Path(__file__).resolve().parent


@unittest.skipUnless(sorting_test.shutil.which("notmuch"), "needs notmuch")
@unittest.skipIf(os.geteuid() == 0, "root writes in a read-only folder too")
class Partial(unittest.TestCase):
    S = sorting_test.Sorting
    deliver, notmuch, run_lib, folder_of, tags = S.deliver, S.notmuch, S.run_lib, S.folder_of, S.tags
    count = S.count
    del S

    def setUp(self):
        sorting_test.Sorting.setUp(self)
        for folder in ("INBOX", "Trash", "Archive"):
            for sub in ("cur", "new", "tmp"):
                (self.root / "b" / folder / sub).mkdir(parents=True)
        (self.root / "b/INBOX/cur/1:2,S").write_text(sorting_test.mail("b1@b.c", "Bo <bo@b.c>", "Stuck"))
        self.notmuch("new", "--quiet")

    def locked(self, folder):
        path = self.root / folder
        path.chmod(0o500)
        self.addCleanup(path.chmod, 0o700)
        return path

    def script(self, name, *args, stdin=""):
        return subprocess.run([sys.executable, str(HERE / name), *args], env=self.env, capture_output=True, text=True,
                              input=stdin)

    def test_the_rest_move_and_are_named(self):
        self.locked("b/Trash/cur")
        mids = ["n1@shop.fi", "b1@b.c", "n2@shop.fi", "a1@b.c"]
        out = json.loads(self.script("move.py", "--ids", "Trash", "INBOX", stdin=json.dumps(mids)).stdout)
        self.assertEqual((out["moved"], sorted(out["ids"])), (3, ["a1@b.c", "n1@shop.fi", "n2@shop.fi"]))
        self.assertIn("Permission denied", out["error"])
        self.assertEqual([self.folder_of(i) for i in out["ids"]], [["Trash"]] * 3)      # indexed where they are now
        self.assertEqual(self.folder_of("b1@b.c"), ["INBOX"])

    def test_none_moved_is_only_an_error(self):
        self.locked("b/Trash/cur")
        self.assertEqual(list(self.run_lib("move.py", "Trash", "id:b1@b.c", "INBOX")), ["error"])

    def test_half_a_copy_is_none(self):
        # Gmail's Archive is copied from: a disk that fills up halfway leaves no half message behind
        src, to = self.root / "b/INBOX/cur/1:2,S", self.root / "b/Trash/cur/1:2,S"

        def full(_, dest):
            Path(dest).write_text("From: Bo")
            raise OSError(28, "No space left on device")
        with mock.patch.object(move.shutil, "copy2", full), self.assertRaises(OSError):
            move.copy(str(src), str(to))
        self.assertFalse(to.exists())

    def test_archive_and_its_undo(self):
        box = self.locked("b/Archive/cur")
        p = self.script("inbox.py", "archive", "a1@b.c", "b1@b.c")
        out = json.loads(p.stdout)
        self.assertEqual((p.returncode, out["ids"], out["subjects"]), (0, ["a1@b.c"], "“Lunch?”"))
        self.assertIn("Permission denied", out["failed"])
        self.assertIn("Permission denied", p.stderr)
        self.assertNotIn("inbox", self.tags("a1@b.c"))
        self.assertIn("inbox", self.tags("b1@b.c"))
        # An undo that isn't whole is an error, but what came back has its tag
        box.chmod(0o700)
        self.script("inbox.py", "archive", "b1@b.c")
        self.locked("b/INBOX/cur")
        p = self.script("inbox.py", "unarchive", "a1@b.c", "b1@b.c")
        self.assertEqual(p.returncode, 1)
        self.assertIn("Only 1 moved back", p.stderr)
        self.assertIn("inbox", self.tags("a1@b.c"))
        self.assertNotIn("inbox", self.tags("b1@b.c"))

    def stub(self, code):
        """notmuch with code run first: $1 is the command, $real the real one."""
        fake = self.dir / "fakebin"
        fake.mkdir(exist_ok=True)
        (fake / "notmuch").write_text(f"#!/bin/bash\nreal={sorting_test.shutil.which('notmuch')}\n{code}\nexec $real \"$@\"\n")
        (fake / "notmuch").chmod(0o755)
        path = self.env["PATH"]
        self.env["PATH"] = f"{fake}:{path}"
        return lambda: self.env.update(PATH=path)

    def test_the_index_fails(self):
        # Moved, but notmuch still has them in INBOX: they lose the tag all the same, and come back at once
        self.run_lib("folders.py", "create", "acc", "Offers")
        self.run_lib("rules.py", "add", "acc", "Offers", "sender", "news@shop.fi")
        self.notmuch("tag", "-notified", "--", "from:news@shop.fi")
        well = self.stub("[[ $1 == new ]] && exit 1")
        self.assertIn("failed", json.loads(self.script("inbox.py", "archive", "a1@b.c").stdout))
        self.assertEqual(json.loads(self.script("classify.py").stdout)["sorted"], 2)
        well()
        back = json.loads(self.script("move.py", "--ids", "INBOX", "acc/Archive", stdin='["a1@b.c"]').stdout)
        self.assertEqual(back, {"moved": 1, "ids": ["a1@b.c"]})
        for mid in ("a1@b.c", "n1@shop.fi", "n2@shop.fi"):
            self.assertNotIn("inbox", self.tags(mid))
        self.assertEqual(self.folder_of("n1@shop.fi"), ["Offers"])

    def test_renamed_after_the_rescan(self):
        # mbsync renames n1 before the run and n2 once the folders have been read again: n2 stays, and it is said
        box = self.root / "acc/INBOX"
        (box / "new/1.test,U=1").rename(box / "cur/1.test,U=1:2,S")
        self.stub(f"if [[ $1 == new && ! -e {self.dir}/once ]]; then touch {self.dir}/once; $real \"$@\"\n"
                  f"mv {box}/new/2.test,U=2 {box}/cur/2.test,U=2:2,S; exit 0; fi")
        out = json.loads(self.script("move.py", "--ids", "Trash", "INBOX",
                                     stdin='["n1@shop.fi", "n2@shop.fi", "a1@b.c"]').stdout)
        self.assertEqual(sorted(out["ids"]), ["a1@b.c", "n1@shop.fi"])
        self.assertIn("renamed by a sync", out["error"])

    def offers(self):
        """The folder Offers, and one of the shop's two messages in new/, which is read-only: that one is stuck."""
        self.run_lib("folders.py", "create", "acc", "Offers")
        old = next((self.root / "acc/INBOX/new").glob("1.test*"))
        old.rename(self.root / "acc/INBOX/cur" / (old.name + ":2,"))
        self.notmuch("new", "--quiet")
        return self.locked("acc/INBOX/new")

    def test_sorting(self):
        new = self.offers()
        out = self.run_lib("sorting.py", "learn", "acc", "Offers", "n1@shop.fi")
        self.assertEqual((out["moved"], len(out["added"])), (["n1@shop.fi"], 1))
        self.assertIn("Permission denied", out["failed"])
        self.assertIn("(1 from the inbox too), but not all of it moved", out["line"])
        self.assertNotIn("inbox", self.tags("n1@shop.fi"))
        self.assertIn("inbox", self.tags("n2@shop.fi"))
        new.chmod(0o700)
        self.assertEqual(json.loads(self.script("sorting.py", "undo", out["step"]).stdout), {"undone": True})
        self.assertEqual((self.folder_of("n1@shop.fi"), self.run_lib("rules.py", "list")["rules"]), (["INBOX"], []))

    def test_sorting_undone_again(self):
        # The first undo brought the file back, but its tagging failed: the second finds nothing to move, and tags it
        self.run_lib("folders.py", "create", "acc", "Offers")
        out = self.run_lib("sorting.py", "learn", "acc", "Offers", "a1@b.c")
        self.run_lib("move.py", "--unread", "INBOX", "id:a1@b.c", "acc/Offers")
        self.assertNotIn("inbox", self.tags("a1@b.c"))
        self.assertEqual(json.loads(self.script("sorting.py", "undo", out["step"]).stdout), {"undone": True})
        self.assertIn("inbox", self.tags("a1@b.c"))

    def test_new_mail(self):
        self.offers()
        self.run_lib("rules.py", "add", "acc", "Offers", "sender", "news@shop.fi")
        self.notmuch("tag", "-notified", "--", "from:news@shop.fi")
        p = self.script("classify.py")
        self.assertEqual(json.loads(p.stdout)["sorted"], 1)
        self.assertIn("Permission denied", p.stderr)
        self.assertNotIn("inbox", self.tags("n1@shop.fi"))
        self.assertIn("inbox", self.tags("n2@shop.fi"))         # to be announced there
        self.assertNotIn("notified", self.tags("n2@shop.fi"))

    def test_folder_delete(self):
        self.run_lib("folders.py", "create", "acc", "Offers")
        for sub, mid in (("cur", "o1@b.c"), ("new", "o2@b.c")):
            (self.root / "acc/Offers" / sub / f"9{sub}").write_text(sorting_test.mail(mid, "Bo <bo@b.c>", "Offer"))
        self.notmuch("new", "--quiet")
        self.notmuch("tag", "-inbox", "--", "folder:acc/Offers")
        self.locked("acc/Offers/new")
        # In a process of its own, as compose.py reads where the accounts are when it is imported; no server, no mbsync
        code = (f"import sys; sys.path.insert(0, {str(HERE)!r}); import folder_delete as d; d.sync = lambda *a: None; "
                f"d.isync.far_box = lambda *a, **k: (None, None); d.folders.FETCH_LOCK = {str(self.dir / 'lock')!r}; "
                f"d.delete('acc', 'Offers', {str(self.root)!r})")
        p = subprocess.run([sys.executable, "-c", code], env=self.env, capture_output=True, text=True)
        self.assertRegex(p.stderr, r"RuntimeError: 1 message in Offers couldn't be moved .*Permission denied")
        self.assertIn("inbox", self.tags("o1@b.c"))
        self.assertNotIn("inbox", self.tags("o2@b.c"))
        self.assertTrue((self.root / "acc/Offers/new/9new").exists())


if __name__ == "__main__":
    unittest.main()
