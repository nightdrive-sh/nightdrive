"""`photos view`: the file the window shows a photo by: the original where Qt reads it, else a copy in the cache"""
import os
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from case import Case, GdkPixbuf
import index
import library
import sample
import view

WEBP = GdkPixbuf and "webp" in {f.get_name() for f in GdkPixbuf.Pixbuf.get_formats()}
TIFF = GdkPixbuf and "tiff" in {f.get_name() for f in GdkPixbuf.Pixbuf.get_formats() if f.is_writable()}


class View(Case):
    def tiff(self, name, n=0):
        """A picture Qt can't read here, under any name"""
        pb = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 90 + n, 60)
        pb.fill(0x336699ff)
        self.top.joinpath(name).parent.mkdir(parents=True, exist_ok=True)
        pb.savev(str(self.top / name), "tiff", [], [])

    def picture(self, db, file):
        index.scan(db, self.source)
        return view.picture(db, self.source, file)

    def test_the_original(self):
        p = self.add("Trip/a.jpg")
        self.assertEqual(self.picture(self.open(), "Trip/a.jpg"), str(p))
        self.assertEqual(self.photos("view", "Trip/a.jpg")["path"], str(p))

    @unittest.skipUnless(TIFF, "gdk-pixbuf writes no TIFF here")
    def test_a_copy_of_what_qt_cannot_read(self):
        self.tiff("scan.tiff")
        self.tiff("named.jpg", 1)
        db = self.open()
        for file, wide in (("scan.tiff", 90), ("named.jpg", 91)):
            got = Path(self.picture(db, file))
            self.assertTrue(got.is_relative_to(self.home / ".cache"), got)
            self.assertTrue(got.read_bytes().startswith(view.OWN))
            self.assertEqual(GdkPixbuf.Pixbuf.new_from_file(str(got)).get_width(), wide)
            made = got.stat().st_ino
            self.assertEqual((self.picture(db, file), got.stat().st_ino), (str(got), made))     # made once

    @unittest.skipUnless(TIFF, "gdk-pixbuf writes no TIFF here")
    def test_only_the_latest_copies_are_kept(self):
        for i in range(4):
            self.tiff(f"{i}.tiff", i)
        db = self.open()
        with mock.patch.object(view, "KEEP", 2):
            got = [self.picture(db, f"{i}.tiff") for i in (0, 1)]
            for i, p in enumerate(got):
                os.utime(p, (1000 + i, 1000 + i))
            got[0] = self.picture(db, "0.tiff")         # looked at again
            got.append(self.picture(db, "2.tiff"))
        self.assertEqual([os.path.exists(p) for p in got], [True, False, True])

    def test_a_copy_where_qt_fails_at_the_original(self):
        self.add("a.jpg", size=(90, 60))
        db = self.open()
        index.scan(db, self.source)
        got = Path(view.picture(db, self.source, "a.jpg", copy=True))
        self.assertTrue(got.is_relative_to(self.home / ".cache"), got)
        self.assertEqual(self.photos("view", "a.jpg", "--copy")["path"], str(got))
        self.add("b.jpg").write_bytes(b"\xff\xd8\xff\xe0" + b"junk" * 9)
        index.scan(db, self.source)
        with self.assertRaises(library.LibraryError):
            view.picture(db, self.source, "b.jpg", copy=True)

    @unittest.skipUnless(TIFF, "gdk-pixbuf writes no TIFF here")
    def test_one_changed_since_the_scan_isnt_kept_as_the_old_one(self):
        self.tiff("a.tiff"), self.tiff("b.tiff")
        db = self.open()
        index.scan(db, self.source)
        self.tiff("a.tiff", 40)
        with self.assertRaises(library.LibraryError):
            view.picture(db, self.source, "a.tiff")
        got = view.picture(db, self.source, "b.tiff")
        self.assertEqual(GdkPixbuf.Pixbuf.new_from_file(got).get_width(), 90)

    def test_what_cannot_be_shown(self):
        self.add("a.jpg")
        (self.top / "broken.heic").write_bytes(b"\0\0\0\x18ftypheic" + b"\0" * 50)
        db = self.open()
        self.assertIsNone(self.picture(db, "no.jpg"))
        with self.assertRaises(library.LibraryError):
            self.picture(db, "broken.heic")
        for file in ("no.jpg", "broken.heic", "../a.jpg"):
            r = self.run_photos("view", file, "--json")
            self.assertNotEqual(r.returncode, 0, file)
            self.assertIn("photos: ", r.stderr)
            self.assertNotIn("Traceback", r.stderr)


class Scenes(Case):
    @unittest.skipUnless(find_spec("cairo"), "needs python3-cairo")
    def test_a_library_to_look_at(self):
        sample.scenes(self.top, 6)
        got = self.photos("timeline")
        self.assertEqual(sum(len(m["photos"]) for m in got["months"]), 6)
        self.assertTrue(all(p["width"] and p["taken"] for m in got["months"] for p in m["photos"]))


if __name__ == "__main__":
    unittest.main()
