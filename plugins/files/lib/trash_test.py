#!/usr/bin/env python3
"""Files' trash: `python3 plugins/files/lib/trash_test.py`. A trashed file is where the freedesktop.org spec puts it
(Trash/files and an info file with its path and date), two of one name don't collide, restore puts each back (beside
a newcomer in its place, as " (2)"), the listing says where each came from, and emptying removes it for good. A name that isn't UTF-8 is written in the info as its bytes, listed and
restored (#4721)."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import trash  # noqa: E402


class Trash(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        os.environ["XDG_DATA_HOME"] = str(self.home / "data")
        self.docs = self.home / "Documents"
        self.docs.mkdir()

    def tearDown(self):
        del os.environ["XDG_DATA_HOME"]
        for root, dirs, _ in os.walk(self.home):     # a read-only folder a test left must not stop the cleanup
            for d in dirs:
                p = os.path.join(root, d)
                if not os.path.islink(p):
                    os.chmod(p, 0o700)
        self.tmp.cleanup()

    def test_home_and_the_trash_are_kept(self):
        old = os.environ.get("HOME")
        os.environ["HOME"] = str(self.docs)
        try:
            for p in (self.docs, self.home, Path("/"), self.home / "data", self.home / "data/Trash"):
                with self.assertRaises(trash.Refused, msg=str(p)):
                    trash.trash_one(p)
            (self.docs / "keep me").mkdir()
            trash.trash_one(self.docs / "keep me")            # a folder in home still goes
        finally:
            os.environ["HOME"] = old

    def test_spec_layout_and_restore(self):
        f = self.docs / "plan b.txt"
        f.write_text("x")
        d = trash.trash([f])
        info = Path(d["trashed"][0])
        self.assertEqual(info, self.home / "data/Trash/info/plan b.txt.trashinfo")
        text = info.read_text()
        self.assertIn(f"Path={self.docs}/plan%20b.txt", text)
        self.assertIn("DeletionDate=", text)
        self.assertTrue((self.home / "data/Trash/files/plan b.txt").exists())
        self.assertFalse(f.exists())
        r = trash.restore(d["trashed"])
        self.assertEqual(r["restored"], [str(f)])
        self.assertTrue(f.exists())
        self.assertFalse(info.exists())

    def test_same_name_twice(self):
        ids = []
        for text in ("one", "two"):
            f = self.docs / "a.txt"
            f.write_text(text)
            ids += trash.trash([f])["trashed"]
        self.assertEqual([Path(i).name for i in ids], ["a.txt.trashinfo", "a (2).txt.trashinfo"])
        rows = trash.listing()
        self.assertEqual(sorted(r["name"] for r in rows), ["a.txt", "a.txt"])
        self.assertEqual({r["origin"] for r in rows}, {str(self.docs / "a.txt")})

    def test_restore_beside_a_newcomer(self):
        f = self.docs / "a.txt"
        f.write_text("old")
        d = trash.trash([f])
        f.write_text("new")
        r = trash.restore(d["trashed"])
        self.assertEqual(r["restored"], [str(self.docs / "a (2).txt")])
        self.assertEqual(f.read_text(), "new")

    def test_folder_and_delete_and_empty(self):
        (self.docs / "sub").mkdir()
        (self.docs / "sub" / "x").write_text("x")
        (self.docs / "b").write_text("b")
        d = trash.trash([self.docs / "sub", self.docs / "b"])
        self.assertEqual(trash.count(), 2)
        self.assertTrue(next(r for r in trash.listing() if r["name"] == "sub")["dir"])
        trash.delete(d["trashed"][:1])
        self.assertEqual(trash.count(), 1)
        trash.empty()
        self.assertEqual(trash.count(), 0)
        self.assertEqual(list((self.home / "data/Trash/files").iterdir()), [])

    def test_relative_path_of_a_disks_trash(self):
        top = self.home / "stick"
        (top / ".Trash-1000/info").mkdir(parents=True)
        info = top / ".Trash-1000/info/x.trashinfo"
        info.write_text("[Trash Info]\nPath=photos/x\nDeletionDate=2026-11-20T10:00:00\n")
        self.assertEqual(trash.read_info(info), (str(top / "photos/x"), "2026-11-20T10:00:00"))

    def test_read_only_folder_doesnt_stop_emptying(self):
        # A Go module cache: a read-only folder inside the trashed one (#4720). It goes, and so does the rest
        (self.docs / "m/ro").mkdir(parents=True)
        (self.docs / "m/ro/f").write_text("f")
        (self.docs / "older").write_text("o")
        trash.trash([self.docs / "older", self.docs / "m"])
        os.chmod(self.trash_files() / "m/ro", 0o555)
        self.assertEqual(trash.empty(), {"deleted": 2})
        self.assertEqual(trash.count(), 0)

    def test_one_that_cant_go_doesnt_stop_the_rest(self):
        (self.docs / "a").write_text("a")
        (self.docs / "b").write_text("b")
        d = trash.trash([self.docs / "a", self.docs / "b"])
        bogus = str(self.home / "data/Trash/nope.txt")         # not an info file: refused
        out = trash.delete([bogus] + d["trashed"])
        self.assertEqual(out["deleted"], 2)
        self.assertEqual(out["left"], ["nope.txt"])
        self.assertIn("nope.txt", out["error"])
        self.assertEqual(trash.count(), 0)

    def test_disk_mounted_in_home_is_listed(self):
        # trash_for puts a file on a network drive under home into the drive's own .Trash-UID: the listing and Empty
        # must see it there (#4720). A folder stands in for the mount point
        home, uid = os.environ.get("HOME"), os.getuid()
        os.environ["HOME"] = str(self.home)
        try:
            drive = self.home / "Work"
            (drive / f".Trash-{uid}/info").mkdir(parents=True)
            (drive / f".Trash-{uid}/files").mkdir()
            (drive / f".Trash-{uid}/files/x").write_text("x")
            (drive / f".Trash-{uid}/info/x.trashinfo").write_text("[Trash Info]\nPath=x\nDeletionDate=2026-12-01T10:00:00\n")
            found = trash.trashes(["/", "/proc", str(drive)])
            self.assertIn(drive / f".Trash-{uid}", found)
            self.assertNotIn(Path("/proc") / f".Trash-{uid}", found)
            orig = trash.trashes
            trash.trashes = lambda: orig(["/", str(drive)])
            try:
                self.assertEqual([r["origin"] for r in trash.listing()], [str(drive / "x")])
                self.assertEqual(trash.empty(), {"deleted": 1})
            finally:
                trash.trashes = orig
            self.assertFalse((drive / f".Trash-{uid}/files/x").exists())
        finally:
            os.environ["HOME"] = home

    def test_a_throwaway_home_has_no_other_disks_trash(self):
        # A test's Empty emptied the trash of the user's network drive, mounted meanwhile (#6176)
        with tempfile.TemporaryDirectory() as disk, tempfile.TemporaryDirectory() as home, \
                mock.patch.dict(os.environ, HOME=home):
            there = Path(disk) / f".Trash-{os.getuid()}"
            there.mkdir()
            self.assertEqual(trash.trashes([disk]), [self.home / "data/Trash"])
            with mock.patch.object(trash, "_own_home", return_value=True):
                self.assertEqual(trash.trashes([disk]), [self.home / "data/Trash", there])

    def test_long_name(self):
        # 250 bytes: NAME.trashinfo wouldn't fit a file name. The trash's name is cut, the info keeps the whole one
        long = "a" * 246 + ".txt"
        (self.docs / long).write_text("l")
        (self.docs / "first").write_text("f")
        d = trash.trash([self.docs / "first", self.docs / long])
        self.assertNotIn("error", d)
        self.assertEqual(sorted(r["name"] for r in trash.listing()), sorted(["first", long]))
        self.assertTrue(all(len(Path(i).name.encode()) <= 255 for i in d["trashed"]))
        (self.docs / long).write_text("again")                # a second of the same name gets its " (2)"
        trash.trash([self.docs / long])
        self.assertEqual(trash.count(), 3)
        self.assertEqual(trash.restore(d["trashed"])["left"], [])
        self.assertEqual((self.docs / long).name, long)

    def test_a_name_not_in_utf8(self):
        """A Latin-1 name: quote() failed after the info was made, leaving it empty, and one such info (another app's)
        made the whole listing fail, so the trash looked empty and d, u and Empty did nothing (#4721)"""
        raw = b"k\xe4yr\xe4.txt"
        odd = os.fsdecode(raw)
        (self.docs / odd).write_text("x")
        d = trash.trash([self.docs / odd])
        info = Path(d["trashed"][0])
        self.assertIn(f"Path={self.docs}/k%E4yr%E4.txt\n".encode(), info.read_bytes())    # the spec's: bytes escaped
        self.assertEqual(os.listdir(self.home / "data/Trash/info"), [os.fsdecode(raw + b".trashinfo")])
        (self.docs / "plain.txt").write_text("p")
        trash.trash([self.docs / "plain.txt"])
        rows = {r["name"]: r for r in trash.listing()}
        self.assertEqual(set(rows), {odd, "plain.txt"})
        self.assertEqual(rows[odd]["origin"], str(self.docs / odd))
        self.assertEqual(trash.restore(d["trashed"]), {"restored": [str(self.docs / odd)], "left": []})
        self.assertIn(raw, os.listdir(os.fsencode(self.docs)))
        # A long one is cut by its bytes, not its characters
        long = os.fsdecode(b"\xe4" * 246 + b".txt")
        (self.docs / long).write_text("l")
        d = trash.trash([self.docs / long])
        self.assertNotIn("error", d)
        self.assertLessEqual(len(os.fsencode(Path(d["trashed"][0]).name)), 255)
        # A long UTF-8 one stays UTF-8: a character cut in half is left out, not kept as a stray byte
        self.assertEqual(trash._fit("ä" * 200 + ".txt", False), "ä" * 117 + ".txt")
        self.assertEqual(trash.empty()["deleted"], 2)                # plain.txt and the long one

    def test_error_after_one_went_keeps_its_undo(self):
        # An OSError that isn't a Refused (here a name the trash can't take) after one went: that one's id comes back
        (self.docs / "first").write_text("f")
        (self.docs / "second").write_text("s")
        real = trash.trash_one
        calls = []

        def flaky(p):
            calls.append(p)
            if len(calls) == 2:
                raise OSError(36, "File name too long")
            return real(p)
        trash.trash_one = flaky
        try:
            d = trash.trash([self.docs / "first", self.docs / "second"])
        finally:
            trash.trash_one = real
        self.assertEqual(len(d["trashed"]), 1)
        self.assertIn("File name too long", d["error"])

    def trash_files(self):
        return self.home / "data/Trash/files"

if __name__ == "__main__":
    unittest.main()
