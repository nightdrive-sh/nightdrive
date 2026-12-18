#!/usr/bin/env python3
"""Viewer 3 (#5448): `.github/ci/check.py --test plugins/viewer/app/viewer_file_test.py`.

The window (viewer_test.py's copy of the app, offscreen in a throwaway home) driven over its IPC: a PDF opened again
comes back on its page and zoom, the place kept for the last 50 files in ~/.local/state/nightdrive/viewer.json; Save as
copies the file's bytes where the dialog said (its answer given over IPC, no dialog), not onto itself, and says why
when it can't; ⌘P opens the kit's print panel (Files' Print) with the open file. The sidebar is at the right, and
whether it shows is kept there too (#5458)."""

import json
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import viewer_test as vt  # noqa: E402

KEEP = 50


@unittest.skipUnless(vt.cairo, "needs pycairo to make PDFs")
class Files(unittest.TestCase):
    # viewer_test.Window's window and helpers, without its tests
    call, state, until = vt.Window.call, vt.Window.state, vt.Window.until
    tearDownClass = classmethod(vt.Window.tearDownClass.__func__)

    @classmethod
    def setUpClass(cls):
        vt.Window.setUpClass.__func__(cls)
        cls.many = cls.dir / "many"
        cls.many.mkdir()
        for i in range(KEEP + 2):
            vt.make_pdf(cls.many / ("n%02d.pdf" % i), 1)

    @property
    def kept(self):
        f = self.dir / "home/.local/state/nightdrive/viewer.json"
        return json.loads(f.read_text()) if f.exists() else {}

    def open_ready(self, path):
        self.call("open", path)
        s = self.until(lambda s: s["path"] == str(path) and s["pages"] > 0)
        time.sleep(0.15)                  # its place is put back a frame after its pages are read
        return s

    def test_place_kept(self):
        sample = self.dir / "sample.pdf"
        self.open_ready(self.dir / "book.pdf")          # another window, so closing sample's doesn't end Viewer
        self.open_ready(sample)
        self.call("goTo", 7)
        self.call("zoom", "150")
        self.until(lambda s: s["page"] == 7)
        self.call("close")                              # closing its window keeps its place (#5452)
        never = self.dir / "never.pdf"
        never.write_bytes(sample.read_bytes())
        s = self.open_ready(never)
        self.assertEqual((s["page"], s["own"]), (1, 0))  # a file never opened starts at its top, fitting
        s = self.open_ready(sample)
        s = self.until(lambda s: s["page"] == 7)
        self.assertEqual((s["page"], s["zoom"], s["fit"]), (7, 1.5, ""))
        # Written to the state file a moment later
        end = time.time() + 5
        while time.time() < end and str(sample) not in self.kept.get("files", {}):
            time.sleep(0.1)
        self.assertEqual(self.kept["files"][str(sample)]["page"], 6)   # from 0
        self.call("zoom", "width")

    def test_sidebar_at_right_kept(self):
        # At the window's right edge; hidden (⌘B, its button), the pages take its room, and the choice is written
        self.open_ready(self.dir / "sample.pdf")
        self.call("sidebar", "on")
        s = self.until(lambda s: s["sidebar"] and s["pagesW"] < s["width"])
        self.assertEqual(s["sideX"] + 236, s["width"])
        wide = s["pagesW"]
        self.call("sidebar", "toggle")
        s = self.until(lambda s: not s["sidebar"] and s["pagesW"] > wide)
        self.assertEqual(s["pagesW"], s["width"])
        end = time.time() + 5
        while time.time() < end and self.kept.get("sidebar") is not False:
            time.sleep(0.1)
        self.assertIs(self.kept.get("sidebar"), False)
        self.call("sidebar", "on")
        end = time.time() + 5
        while time.time() < end and self.kept.get("sidebar") is not True:
            time.sleep(0.1)
        self.assertIs(self.kept.get("sidebar"), True)

    def test_keeps_the_last_fifty(self):
        # The last 50 opened: n00 opened again (not moved) stays, the two opened longest ago go (review)
        # Each in a window of its own (#5452): the last one's closed as the next opens, not 50 kept open
        def one(path):
            self.open_ready(path)
            self.call("closeOthers")
        for i in range(KEEP):
            one(self.many / ("n%02d.pdf" % i))
        one(self.many / "n00.pdf")
        for i in (KEEP, KEEP + 1):
            one(self.many / ("n%02d.pdf" % i))
        one(self.dir / "book.pdf")
        end = time.time() + 5
        while time.time() < end and str(self.many / "n51.pdf") not in self.kept.get("files", {}):
            time.sleep(0.1)
        files = self.kept["files"]
        self.assertEqual(len(files), KEEP)
        self.assertIn(str(self.many / "n51.pdf"), files)
        self.assertIn(str(self.many / "n00.pdf"), files)
        self.assertNotIn(str(self.many / "n01.pdf"), files)
        self.assertNotIn(str(self.many / "n02.pdf"), files)

    def test_save_as(self):
        src = self.dir / "sample.pdf"
        self.open_ready(src)
        out = self.dir / "saved"
        out.mkdir(exist_ok=True)
        to = out / "copy of it.pdf"
        self.call("saveAs", to)
        s = self.until(lambda s: s["saved"] == str(to))
        self.assertEqual(s["saved"], str(to))
        self.assertEqual(to.read_bytes(), src.read_bytes())
        # Onto itself: nothing written; to a folder that isn't there: it says so, the last copy stays the last
        self.call("saveAs", src)
        self.call("saveAs", self.dir / "nowhere/x.pdf")
        time.sleep(0.5)
        self.assertEqual(self.state()["saved"], str(to))
        self.assertIn("couldn't be saved", self.state()["saveSaid"])
        # A name ending in a space is that name: the copy without it isn't replaced (review)
        spaced = out / "copy of it.pdf "
        self.call("saveAs", spaced)
        self.until(lambda s: s["saved"] == str(spaced))
        self.assertTrue(spaced.exists())
        self.assertEqual(to.read_bytes(), src.read_bytes())

    def test_print_panel(self):
        src = self.dir / "book.pdf"
        self.open_ready(src)
        self.call("printDoc")
        s = self.until(lambda s: s["printing"])
        self.assertEqual((s["printing"], s["printFiles"]), (True, [str(src)]))
        self.call("closePrint")
        self.assertFalse(self.until(lambda s: not s["printing"])["printing"])
        # A PDF whose name ends in something else is still one to print (review)
        odd = self.dir / "scan.2024"
        odd.write_bytes((self.dir / "sample.pdf").read_bytes())
        self.open_ready(odd)
        self.call("printDoc")
        self.assertEqual(self.until(lambda s: s["printing"])["printFiles"], [str(odd)])
        self.call("closePrint")


if __name__ == "__main__":
    unittest.main()
