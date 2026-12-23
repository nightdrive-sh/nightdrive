"""The thumbnails: their sizes and turn, PNG only where something shows through, one that moves keeps its own, one that
can't be drawn isn't tried each time, and the long gone ones' removed"""
import os
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.append(str(Path(__file__).resolve().parents[2] / "files/lib"))     # heif_sample
from case import Case, GdkPixbuf
import index
import sample
import thumbs


def heic_makes():
    import shutil
    import subprocess
    if not GdkPixbuf or "heic" not in {f.get_name() for f in GdkPixbuf.Pixbuf.get_formats()}:
        return False
    return bool(shutil.which("ffmpeg")) and "libx265" in subprocess.run(
        ["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout


class Thumbs(Case):
    def fill(self, db):
        index.scan(db, self.source)
        return thumbs.fill(db, self.source)

    def thumb(self, db, file, size="large"):
        key = db.execute("SELECT key FROM photos WHERE file = ?", (os.fsencode(file),)).fetchone()[0]
        return thumbs.folder(self.source, size) / key

    def shape(self, p):
        pb = GdkPixbuf.Pixbuf.new_from_file(str(p))
        return pb.get_width(), pb.get_height()

    def test_sizes(self):
        self.add("a.jpg", size=(1600, 1200)), self.add("wide.jpg", size=(3000, 300)), self.add("tiny.jpg", size=(40, 30))
        db = self.open()
        self.assertEqual(self.fill(db), 3)
        self.assertEqual(self.shape(self.thumb(db, "a.jpg")), (683, 512))
        self.assertEqual(self.shape(self.thumb(db, "a.jpg", "small")), (213, 160))
        self.assertEqual(self.shape(self.thumb(db, "wide.jpg")), (1536, 154))
        self.assertEqual(self.shape(self.thumb(db, "tiny.jpg")), (40, 30))      # never larger than it is
        self.assertEqual(self.fill(db), 0)

    def test_turned_as_its_exif_says(self):
        self.add("a.jpg", size=(1600, 1200), turn=6)
        db = self.open()
        self.fill(db)
        p = self.thumb(db, "a.jpg")
        self.assertEqual(self.shape(p), (384, 512))
        pb = GdkPixbuf.Pixbuf.new_from_file(str(p))
        at = lambda x, y: pb.get_pixels()[y * pb.get_rowstride() + x * pb.get_n_channels()]     # noqa: E731
        self.assertGreater(at(375, 5), 200)         # the white corner, top left in the file, is now top right
        self.assertLess(at(5, 5), 150)

    def test_png_only_where_something_shows_through(self):
        for name, color in (("solid.png", 0x204060FF), ("glass.png", 0x20406080)):
            (self.top / name).write_bytes(sample.picture(60, 40, color, "png"))
        db = self.open()
        self.assertEqual(self.fill(db), 2)
        self.assertEqual(self.thumb(db, "solid.png").read_bytes()[:2], b"\xff\xd8")
        self.assertEqual(self.thumb(db, "glass.png").read_bytes()[1:4], b"PNG")

    def test_a_moved_photo_keeps_its_thumbnail(self):
        p = self.add("a.jpg")
        db = self.open()
        self.fill(db)
        (self.top / "N").mkdir()
        p.rename(self.top / "N/a.jpg")
        index.scan(db, self.source)
        self.assertEqual(thumbs.missing(db, self.source), [])

    def test_one_that_cant_be_drawn(self):
        (self.top / "a.jpg").write_bytes(b"not a picture")
        self.add("b.jpg")
        db = self.open()
        self.assertEqual(self.fill(db), 1)
        self.assertEqual(thumbs.missing(db, self.source), [])
        with mock.patch.object(thumbs.time, "time", lambda now=time.time(): now + thumbs.RETRY + 60):
            self.assertEqual([r[0] for r in thumbs.missing(db, self.source)], ["a.jpg"])
        self.add("a.jpg", data=b"whole now")
        self.assertEqual(self.fill(db), 1)

    def test_a_cache_that_cant_be_written_says_nothing_of_the_photo(self):
        self.add("a.jpg")
        db = self.open()
        index.scan(db, self.source)
        with mock.patch.object(thumbs.os, "replace", side_effect=OSError("disk full")):
            self.assertRaises(OSError, thumbs.fill, db, self.source)
        self.assertEqual(db.execute("SELECT broken FROM photos").fetchone(), (None,))
        self.assertEqual(thumbs.fill(db, self.source), 1)

    def test_a_file_changed_since_the_scan_waits_for_the_next(self):
        self.add("a.jpg", size=(80, 60))
        db = self.open()
        index.scan(db, self.source)
        self.add("a.jpg", size=(60, 200))           # its picture isn't the old key's
        self.assertEqual(thumbs.fill(db, self.source), 0)
        self.assertEqual(thumbs.made(self.source), set())
        self.assertEqual(self.fill(db), 1)
        self.assertEqual(self.shape(self.thumb(db, "a.jpg")), (60, 200))

    def test_nearly_square_isnt_turned(self):
        self.add("a.jpg", size=(2000, 1999))
        db = self.open()
        self.fill(db)
        self.assertEqual(db.execute("SELECT width, height FROM photos").fetchone(), (2000, 1999))

    def test_a_killed_runs_leftovers_go(self):
        self.add("a.jpg")
        db = self.open()
        old, new = (thumbs.library.cache() / f".thumb-{n}" for n in ("old", "new"))
        old.touch(), new.touch()
        os.utime(old, (1, 1))
        self.fill(db)
        self.assertEqual((old.exists(), new.exists()), (False, True))

    def test_a_deleted_photos_goes_after_the_trash(self):
        p, twin = self.add("a.jpg", data=b"1"), self.add("b.jpg", data=b"2")
        self.add("c.jpg", data=b"2")
        db = self.open()
        self.fill(db)
        a, b = self.thumb(db, "a.jpg"), self.thumb(db, "b.jpg")
        p.unlink(), twin.unlink()
        self.fill(db)
        self.assertTrue(a.exists())             # the Trash shows it, and Restore needs it
        db.execute("UPDATE gone SET since = since - ?", (index.KEEP_GONE + 60,))
        self.fill(db)
        self.assertFalse(a.exists())
        self.assertTrue(b.exists())             # c.jpg is the same photo

    def test_an_index_made_again_forgets_no_thumbnail(self):
        p = self.add("a.jpg")
        db = self.open()
        self.fill(db)
        thumb = self.thumb(db, "a.jpg")
        db.close()
        index.discard(self.source)
        p.unlink()
        db = self.open()
        self.fill(db)
        self.assertTrue(thumb.exists())
        db.execute("UPDATE gone SET since = since - ?", (index.KEEP_GONE + 60,))
        self.fill(db)
        self.assertFalse(thumb.exists())

    def test_shown_without_the_original(self):
        """An original in another store: its thumbnail shows, and none is asked for that this disk can't draw"""
        self.add("a.jpg")
        db = self.open()
        self.fill(db)
        key = self.thumb(db, "a.jpg").name
        with mock.patch.object(self.source, "local", return_value=None):
            for size in thumbs.SIZES:
                (thumbs.folder(self.source, size) / key).unlink()
            self.assertEqual(thumbs.fill(db, self.source), 0)
        self.assertEqual(db.execute("SELECT broken FROM photos").fetchone(), (None,))
        self.assertEqual(thumbs.fill(db, self.source), 1)

    def test_the_first_thing_a_process_does(self):
        """Nothing has loaded gi yet when the drawing begins, in many threads"""
        for n in range(8):
            self.add(f"{n}.jpg", data=bytes([n]))
        index.whole(self.open(), self.source)
        r = self.run_photos("thumbs", *(self.top / f"{n}.jpg" for n in range(8)))
        self.assertEqual((r.returncode, len(r.stdout.splitlines())), (0, 8), r.stderr)

    @unittest.skipUnless(heic_makes(), "needs ffmpeg's libx265 and a HEIC reader (libheif-ffmpeg)")
    def test_an_iphones_heic(self):
        import heif_sample
        heif_sample.make(self.top / "a.heic", w=320, h=240, rotate=270, orientation=6, taken="2024:01:02 03:04:05")
        db = self.open()
        self.assertEqual(self.fill(db), 1)
        self.assertEqual(self.shape(self.thumb(db, "a.heic")), (240, 320))
        self.assertEqual(db.execute("SELECT width, height, taken FROM photos").fetchone(),
                         (240, 320, "2024-01-02T03:04:05"))


if __name__ == "__main__":
    unittest.main()
