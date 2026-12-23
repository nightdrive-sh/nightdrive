#!/usr/bin/env python3
"""Photos' window on a made-up library, run offscreen as the key tests are: a photo open is the one on the disk, as sharp as
it is shown, and what can't be shown is said (the review of #5745)."""
import json
import os
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "plugins/photos/lib")]
import appkeys  # noqa: E402
import case  # noqa: E402
import sample  # noqa: E402
import view  # noqa: E402

GdkPixbuf = case.GdkPixbuf
TIFF = GdkPixbuf and "tiff" in {f.get_name() for f in GdkPixbuf.Pixbuf.get_formats() if f.is_writable()}


@unittest.skipUnless(appkeys.available() and case.READY, "needs Quickshell (qs), gdk-pixbuf2 and libgexiv2")
class Window(unittest.TestCase):
    def start(self, fill):
        self.app = appkeys.App("plugins/photos/app", lambda home, env: fill(home))
        self.addCleanup(self.app.close)
        self.top = self.app.home / "Pictures"

    def add(self, home, file, w=80, h=60, taken="2026:01:01 12:00:00", data=b"", **tags):
        p = home / "Pictures" / file
        p.parent.mkdir(parents=True, exist_ok=True)
        new = p.with_name(".new")
        new.write_bytes(sample.with_exif(sample.picture(w, h), taken=taken, **tags) + data)
        os.replace(new, p)

    def state(self):
        try:
            return json.loads(self.app.call("photos", "state"))
        except ValueError:
            return {}

    def until(self, test, seconds=25):
        end = time.monotonic() + seconds
        while not test(s := self.state() or {"count": -1, "open": "", "read": [0, 0], "whole": False, "failed": False, "wrong": ""}):
            if time.monotonic() > end:
                self.fail("never came; the window: %s\n%s" % (s, self.app.output()))
            time.sleep(0.1)
        return s

    def show(self, file):
        self.app.call("photos", "open", file)
        return self.until(lambda s: s["open"] == file and (s["whole"] or s["failed"]))

    def test_changed_and_deleted_on_the_disk(self):
        def fill(home):
            for i in range(4):
                self.add(home, "%d.jpg" % i, taken="2026:01:01 12:0%d:00" % i)
        self.start(fill)
        self.until(lambda s: s["count"] == 4)
        self.assertEqual(self.show("2.jpg")["read"], [80, 60])
        self.add(self.app.home, "2.jpg", 40, 90, taken="2026:01:01 12:02:00")
        self.until(lambda s: s["read"] == [40, 90])
        self.add(self.app.home, "2.jpg", 400, 900, taken="2026:01:01 12:02:00")     # the same shape, sharper
        self.until(lambda s: s["read"][0] > 300)
        os.rename(self.top / "0.jpg", self.top / "new.jpg.part")
        self.add(self.app.home, "9.jpg", taken="2026:02:01 12:00:00")               # a newer one in the same moment
        (self.top / "2.jpg").unlink()
        self.until(lambda s: s["count"] == 3 and s["open"] == "1.jpg")      # the one after it, not the timeline

    def test_as_sharp_as_it_is_shown(self):
        def fill(home):
            self.add(home, "wide.jpg", 3000, 2000)
            self.add(home, "phone.jpg", 3000, 2000, turn=6)
        self.start(fill)
        self.app.resize(500)
        self.until(lambda s: s["count"] == 2)
        small = self.show("wide.jpg")["read"][0]
        self.assertLess(small, 1500)
        self.app.resize(1200)
        self.until(lambda s: s["read"][0] >= 1100)
        self.app.call("photos", "open", "phone.jpg")
        self.until(lambda s: s["open"] == "phone.jpg" and s["whole"])
        self.app.press("z")
        self.until(lambda s: s["read"] == [2000, 3000])

    @unittest.skipUnless(TIFF, "gdk-pixbuf writes no TIFF here")
    def test_a_copy_cleared_from_the_cache_is_made_again(self):
        def fill(home):
            for i in range(2):
                pb = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 90 + i, 60)
                pb.fill(0x336699ff)
                (home / "Pictures").mkdir(exist_ok=True)
                pb.savev(str(home / "Pictures" / ("%d.tiff" % i)), "tiff", [], [])
        self.start(fill)
        self.until(lambda s: s["count"] == 2)
        self.assertEqual(self.show("0.tiff")["read"], [90, 60])
        copies = [p for p in self.app.home.rglob("view/*") if p.read_bytes().startswith(view.OWN)]
        self.assertEqual(len(copies), 1)
        self.show("1.tiff")
        copies[0].unlink()
        s = self.show("0.tiff")
        self.assertEqual((s["read"][0], s["failed"]), (90, False))

    def test_what_cannot_be_shown_is_said(self):
        def fill(home):
            self.add(home, "a.jpg")
            (home / "Pictures/broken.jpg").write_bytes(b"\xff\xd8\xff\xe0" + b"junk" * 20)
        self.start(fill)
        self.until(lambda s: s["count"] == 2)
        self.assertTrue(self.show("broken.jpg")["failed"])
        self.assertFalse(self.show("a.jpg")["failed"])

    def test_a_library_that_cannot_be_read_is_said(self):
        def fill(home):
            self.add(home, "a.jpg")
            p = home / ".cache/nightdrive/photos"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("in the way")
        self.start(fill)
        self.until(lambda s: s["wrong"])
        said = "Photos can’t be shown"          # the window's own question may still be under way: the watch said it first
        self.assertIn(said, self.app.until(lambda s: said in s["texts"])["texts"])
        next(self.app.home.rglob("nightdrive/photos")).unlink()
        self.until(lambda s: s["count"] == 1 and not s["wrong"])        # tried again by itself

    def test_the_timelines_count_while_a_folder_shows(self):
        self.start(lambda home: self.add(home, "Trip/a.jpg"))
        self.until(lambda s: s["count"] == 1)
        self.app.call("photos", "view", "Trip")
        self.until(lambda s: s["view"] == "Trip")
        self.add(self.app.home, "b.jpg", data=b"2")
        self.until(lambda s: s["timeline"] == 2 and s["count"] == 1)


if __name__ == "__main__":
    unittest.main()
