"""The index: what a photo says of itself, what a rescan reads again, what it drops and what it must not"""
import os
import sqlite3
import time
import unittest
from unittest import mock

from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from case import Case
import index
import library
import meta
import query


class Meta(Case):
    def test_exif(self):
        p = self.add("a.jpg", taken="2023:02:03 04:05:06", size=(80, 60), turn=6, make="Apple", model="iPhone 15")
        got = meta.read(str(p), 0)
        self.assertEqual((got["taken"], got["dated"]), ("2023-02-03T04:05:06", "exif"))
        self.assertEqual((got["width"], got["height"]), (60, 80))      # as it is looked at, after the turn
        self.assertEqual(got["camera"], "Apple iPhone 15")

    def test_no_date_or_a_false_one_is_the_files_time(self):
        at = time.mktime((2021, 5, 6, 7, 8, 9, 0, 0, -1))
        for taken in (None, "0000:00:00 00:00:00", "2024:13:45 12:00:00", "2199:01:01 00:00:00"):
            p = self.add("a.jpg", taken=taken)
            got = meta.read(str(p), int(at) * 10**9)
            self.assertEqual((got["taken"], got["dated"]), ("2021-05-06T07:08:09", "file"), taken)

    def test_camera_says_its_maker_once(self):
        self.assertEqual(meta.camera("Canon", "Canon EOS R6"), "Canon EOS R6")
        self.assertEqual(meta.camera("NIKON", None), "NIKON")
        self.assertIsNone(meta.camera(None, " "))

    def test_a_key_is_the_contents(self):
        big = b"x" * 300_000
        a, b = self.add("a.jpg", data=big), self.add("N/b.jpg", data=big)
        other = self.add("c.jpg", data=big[:-1] + b"y")
        key = lambda p: meta.key(str(p), p.stat().st_size)     # noqa: E731
        self.assertEqual(key(a), key(b))
        self.assertNotEqual(key(a), key(other))
        # Not compressed: a difference in the middle counts too
        for name, c in (("a.bmp", b"1"), ("b.bmp", b"2")):
            (self.top / name).write_bytes(b"0" * 200_000 + c + b"0" * 200_000)
        self.assertNotEqual(key(self.top / "a.bmp"), key(self.top / "b.bmp"))


class Scan(Case):
    def scan(self, db, **kw):
        got = index.scan(db, self.source, **kw)
        return got["added"], got["changed"], got["removed"]

    def rows(self, db):
        return {os.fsdecode(f) for (f,) in db.execute("SELECT file FROM photos")}

    def test_only_what_changed_is_read_again(self):
        self.add("a.jpg"), self.add("N/b.jpg")
        db = self.open()
        self.assertEqual(self.scan(db), (2, 0, 0))
        with mock.patch.object(meta, "read", side_effect=AssertionError("read again")):
            self.assertEqual(self.scan(db), (0, 0, 0))
        self.add("a.jpg", taken="2020:01:01 00:00:00", data=b"new"), self.add("c.jpg")
        (self.top / "N/b.jpg").unlink()
        self.assertEqual(self.scan(db), (1, 1, 1))
        self.assertEqual(self.rows(db), {"a.jpg", "c.jpg"})
        self.assertEqual(db.execute("SELECT taken FROM photos WHERE file = ?", (b"a.jpg",)).fetchone()[0][:4], "2020")

    def test_what_is_no_photo_is_left_out(self):
        self.add("a.jpg"), self.add(".trash/b.jpg"), self.add("N/.c.jpg")
        (self.top / "notes.txt").write_text("x")
        (self.top / "clip.mov").write_text("x")
        db = self.open()
        self.scan(db)
        self.assertEqual(self.rows(db), {"a.jpg"})

    def test_half_a_file_is_there_with_the_files_time(self):
        p = self.add("a.jpg", mtime=1_600_000_000)
        p.write_bytes(p.read_bytes()[:30])
        db = self.open()
        self.scan(db)
        self.assertEqual(self.rows(db), {"a.jpg"})

    def test_a_name_that_isnt_utf8(self):
        name = os.fsdecode(b"kes\xe4.jpg")
        self.add(name)
        db = self.open()
        self.scan(db)
        self.assertEqual(self.rows(db), {name})

    def test_a_folder_that_cant_be_read_keeps_its_photos(self):
        self.add("N/a.jpg"), self.add("N/In/b.jpg"), self.add("c.jpg")
        db = self.open()
        self.scan(db)
        real = os.scandir

        def scandir(p):
            if str(p).endswith("/N"):
                raise PermissionError(p)
            return real(p)
        with mock.patch.object(library.os, "scandir", scandir):
            self.assertEqual(self.scan(db), (0, 0, 0))
        self.assertEqual(len(self.rows(db)), 3)
        self.assertEqual(len(db.execute("SELECT * FROM dirs").fetchall()), 2)

    def test_folders_linked_in(self):
        other = self.home / "Disk"
        other.mkdir()
        self.add("a.jpg").rename(other / "a.jpg")
        self.add("N/b.jpg")
        (other / "In").mkdir()
        (other / "latest").symlink_to(other / "In")     # and one to another place of the same linked folder
        (other / "In/c.jpg").write_bytes((self.top / "N/b.jpg").read_bytes())
        (self.top / "Old").symlink_to(other)
        (self.top / "All").symlink_to("/")
        (self.top / "N/round").symlink_to(self.top)     # back into the library: not followed
        (self.top / "N/twice").symlink_to(self.top / "N")
        db = self.open()
        self.scan(db)
        self.assertEqual(self.rows(db), {"Old/a.jpg", "Old/In/c.jpg", "N/b.jpg"})

    def test_a_budget_leaves_the_rest_for_the_next(self):
        for i in range(3):
            self.add(f"{i}.jpg", mtime=1_600_000_000 + i)
        db = self.open()
        self.assertEqual(index.scan(db, self.source, budget=-1)["pending"], 3)
        self.assertEqual(self.rows(db), set())
        self.assertEqual(index.scan(db, self.source)["pending"], 0)
        self.assertEqual(len(self.rows(db)), 3)

    def test_a_file_that_cant_be_read_holds_up_nothing(self):
        for i in range(4):
            self.add(f"{i}.jpg", mtime=1_600_000_000 + i)
        db, real = self.open(), meta.key

        def key(path, size):
            if path.endswith("3.jpg"):          # the newest, so the first
                time.sleep(0.02)
                raise OSError("bad sector")
            return real(path, size)
        with mock.patch.object(meta, "key", key), mock.patch.object(index, "STEP", 0.01):
            self.assertEqual(index.whole(db, self.source)["added"], 3)

    def test_an_original_elsewhere_stays(self):
        """The Storage Box step: a photo whose original isn't on this disk isn't one that was deleted"""
        p = self.add("a.jpg")
        db = self.open()
        self.scan(db)
        db.execute("UPDATE photos SET store = 'box'")
        p.unlink()
        self.assertEqual(self.scan(db), (0, 0, 0))
        self.assertEqual(self.rows(db), {"a.jpg"})
        self.add("a.jpg")               # fetched back: the disk's again
        self.scan(db)
        self.assertEqual(db.execute("SELECT store FROM photos").fetchall(), [("disk",)])

    def test_a_broken_index_is_made_again(self):
        self.add("a.jpg")
        p = library.index_file(library.DiskSource().root)
        p.parent.mkdir(parents=True)
        p.write_bytes(b"not a database, whatever its name says" * 100)
        db = self.open()
        self.assertEqual(self.scan(db), (1, 0, 0))

    def test_a_time_out_of_this_world(self):
        """st_mtime_ns past 2262 is more than SQLite's integer: one such file stopped every command"""
        self.add("a.jpg", taken=None, mtime=10_413_792_000), self.add("b.jpg")
        db = self.open()
        self.assertEqual(self.scan(db), (2, 0, 0))
        self.assertEqual(self.scan(db), (0, 0, 0))
        self.assertEqual(meta.read(str(self.top / "a.jpg"), 1 << 90)["dated"], "file")

    def test_an_unplugged_disk_isnt_a_deletion(self):
        other = self.home / "Disk"
        other.mkdir()
        self.add("a.jpg").rename(other / "a.jpg")
        self.add("b.jpg")
        self.add("one.jpg").rename(other / "one.png")
        (self.top / "Old").symlink_to(other)
        (self.top / "one.jpg").symlink_to(other / "one.png")
        db = self.open()
        self.scan(db)
        other.rename(self.home / "away")
        self.assertEqual(self.scan(db), (0, 0, 0))
        self.top.rename(self.home / "gone")
        self.assertEqual(self.scan(db), (0, 0, 0))
        self.assertEqual(self.rows(db), {"Old/a.jpg", "Old/one.png", "one.jpg", "b.jpg"})
        (self.home / "gone").rename(self.top)
        (self.top / "Old").unlink()                 # the link itself taken away is one
        self.assertEqual(self.scan(db), (0, 0, 2))

    def test_folders_of_originals_elsewhere(self):
        p = self.add("N/L/a.jpg")
        db = self.open()
        self.scan(db)
        db.execute("UPDATE photos SET store = 'box'")
        p.unlink(), p.parent.rmdir(), p.parent.parent.rmdir()
        self.scan(db)
        self.assertEqual([(f["folder"], f["count"]) for f in query.folders(db)][:2], [("N", 1), ("N/L", 1)])
        self.assertTrue(query.is_folder(db, "N"))

    def test_a_twin_deleted_later_starts_the_wait_again(self):
        a, b = self.add("a.jpg"), self.add("b.jpg")
        db = self.open()
        self.scan(db)
        a.unlink()
        self.scan(db)
        db.execute("UPDATE gone SET since = since - ?", (index.KEEP_GONE + 60,))
        b.unlink()
        self.scan(db)
        self.assertEqual(index.orphans(db, set()), [])

    def test_an_older_index_is_made_again(self):
        p = library.index_file(library.DiskSource().root)
        p.parent.mkdir(parents=True)
        with sqlite3.connect(p) as old:
            old.execute("CREATE TABLE photos (x)")
        old.close()
        self.add("a.jpg")
        self.assertEqual(self.scan(self.open()), (1, 0, 0))

    def test_the_pictures_folder_by_its_own_name(self):
        conf = self.home / ".config/user-dirs.dirs"
        conf.parent.mkdir()
        conf.write_text('XDG_PICTURES_DIR="$HOME/Kuvat"\n')
        (self.home / "Kuvat").mkdir()
        self.assertEqual(library.root(), Path(os.path.realpath(self.home / "Kuvat")))
        conf.write_text('XDG_PICTURES_DIR="$HOME/"\n')      # how it says there is none
        self.assertEqual(library.root(), Path(os.path.realpath(self.top)))


if __name__ == "__main__":
    unittest.main()
