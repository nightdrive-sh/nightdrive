#!/usr/bin/env python3
"""Viewer's windows (#5452): `.github/ci/check.py --test plugins/viewer/app/viewer_windows_test.py`.

Each file opens in a window of its own (viewer_test.py's copy of the app, offscreen in a throwaway home, driven over its
IPC): a second file doesn't take the first's place, each window keeps its own page, a file already open brings its
window back instead of a second one, the window that opened with nothing takes the first file, one that only says what
went wrong takes the next, two files of the same name get titles of their own (bin/viewer raises a window by its
title), a file rewritten under its path is read again in its window, the sidebar's choice is a window's own, closing a window keeps its place, and closing the last ends Viewer.
Quickshell's reload opens every window again on its file and page."""

import json
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import viewer_test as vt  # noqa: E402


@unittest.skipUnless(vt.cairo, "needs pycairo to make PDFs")
class Windows(unittest.TestCase):
    call, state, until = vt.Window.call, vt.Window.state, vt.Window.until

    # A process of its own for each test: the windows each one leaves would change the next one's count
    def setUp(self):
        vt.Window.setUpClass.__func__(type(self))
        self.addCleanup(vt.Window.tearDownClass.__func__, type(self))
        for d in ("a", "b"):
            (self.dir / d).mkdir()
            vt.make_pdf(self.dir / d / "invoice.pdf", 3)

    @classmethod
    def setUpClass(cls):
        pass

    @classmethod
    def tearDownClass(cls):
        pass

    def windows(self):
        return json.loads(self.call("windows"))

    def open(self, path):
        title = self.call("open", path)
        self.until(lambda s: s["path"] == str(path) and (s["pages"] > 0 or s["problem"]))
        time.sleep(0.15)                  # its place is put back a frame after its pages are read
        return title

    def test_a_window_each(self):
        sample, book = self.dir / "sample.pdf", self.dir / "book.pdf"
        # The window Viewer started with, showing nothing, takes the first file
        self.assertEqual([w["title"] for w in self.windows()], ["Viewer"])
        self.assertEqual(self.open(sample), "sample.pdf")
        self.assertEqual(len(self.windows()), 1)
        self.call("goTo", 5)
        self.until(lambda s: s["page"] == 5)
        # The second opens beside it: the first stays, on its page
        self.assertEqual(self.open(book), "book.pdf")
        ws = self.windows()
        self.assertEqual([(w["path"], w["current"]) for w in ws], [(str(sample), False), (str(book), True)])
        self.assertEqual(self.state()["page"], 1)
        # Opened again: its window, not another, still on page 5
        self.assertEqual(self.open(sample), "sample.pdf")
        self.assertEqual(len(self.windows()), 2)
        self.assertEqual((self.state()["path"], self.state()["page"]), (str(sample), 5))

    def test_rewritten_read_again(self):
        # Mail writes two attachments of one name to the same file: opened again, its window reads it again (review)
        f = self.dir / "a/invoice.pdf"
        self.open(f)
        self.assertEqual(self.state()["pages"], 3)
        self.open(self.dir / "sample.pdf")
        vt.make_pdf(f, 5)
        self.open(f)
        s = self.until(lambda s: s["path"] == str(f) and s["pages"] == 5)
        self.assertEqual((s["pages"], len(self.windows())), (5, 2))

    def test_same_name_titles(self):
        a, b = self.dir / "a/invoice.pdf", self.dir / "b/invoice.pdf"
        self.assertEqual(self.open(a), "invoice.pdf")
        self.assertEqual(self.open(b), "invoice.pdf (2)")
        self.assertEqual(self.state()["title"], "invoice.pdf (2)")
        # The first one closed: the second is the only one of its name
        self.open(a)
        self.call("close")
        self.assertEqual([w["title"] for w in self.windows()], ["invoice.pdf"])

    def test_problem_window_taken(self):
        # A window that only says what went wrong is taken by the next file; opened again, a file that wasn't there
        # is read again in its window
        gone = self.dir / "gone.pdf"
        self.open(gone)
        self.assertIn("Can't find", self.state()["problem"]["title"])
        vt.make_pdf(gone, 2)
        self.open(gone)
        self.assertEqual((self.state()["pages"], len(self.windows())), (2, 1))
        self.open(self.dir / "sample.pdf")
        self.assertEqual(len(self.windows()), 2)
        broken = self.dir / "garbage.pdf"
        self.open(broken)
        self.assertEqual(len(self.windows()), 3)
        self.open(self.dir / "book.pdf")                # takes the broken one's window
        self.assertEqual([Path(w["path"]).name for w in self.windows()], ["gone.pdf", "sample.pdf", "book.pdf"])

    def test_sidebar_its_own(self):
        self.open(self.dir / "sample.pdf")
        self.call("sidebar", "on")
        self.open(self.dir / "book.pdf")                # opens with the last choice
        self.assertTrue(self.state()["sidebar"])
        self.call("sidebar", "off")
        self.open(self.dir / "sample.pdf")
        self.assertTrue(self.state()["sidebar"])        # the other window keeps its own
        self.open(self.dir / "long.pdf")
        self.assertFalse(self.state()["sidebar"])       # a new one: the last choice

    def test_close_keeps_place_and_last_quits(self):
        sample = self.dir / "sample.pdf"
        self.open(self.dir / "book.pdf")
        self.open(sample)
        self.call("goTo", 9)
        self.until(lambda s: s["page"] == 9)
        self.call("close")
        self.assertEqual([Path(w["path"]).name for w in self.windows()], ["book.pdf"])
        kept = json.loads((self.dir / "home/.local/state/nightdrive/viewer.json").read_text())
        self.assertEqual(kept["files"][str(sample)]["page"], 8)
        self.open(sample)                               # a new window, where it was left
        self.assertEqual(self.until(lambda s: s["page"] == 9)["page"], 9)
        self.call("closeOthers")
        self.call("close")                              # the last one: Viewer ends
        self.proc.wait(10)
        self.assertIsNotNone(self.proc.returncode)

    def test_reload_keeps_windows(self):
        sample, book = self.dir / "sample.pdf", self.dir / "book.pdf"
        self.open(sample)
        self.call("goTo", 4)
        self.until(lambda s: s["page"] == 4)
        self.open(book)
        self.call("goTo", 3)
        self.until(lambda s: s["page"] == 3)
        time.sleep(0.5)
        # A change to the app's QML: AppReload reloads it once the files have settled
        f = self.app / "Zoom.js"
        f.write_text(f.read_text() + "\n")
        end = time.time() + 20
        ws = []
        while time.time() < end:
            time.sleep(0.3)
            try:
                ws = self.windows()
            except (json.JSONDecodeError, subprocess.SubprocessError):
                continue
            if self.reloaded() and [w["path"] for w in ws] == [str(sample), str(book)]:
                break
        self.assertTrue(self.reloaded(), "no reload in the log")
        self.assertEqual([w["path"] for w in ws], [str(sample), str(book)])
        self.open(sample)
        self.assertEqual(self.until(lambda s: s["page"] == 4)["page"], 4)
        self.open(book)
        self.assertEqual(self.until(lambda s: s["page"] == 3)["page"], 3)
        self.assertEqual(len(self.windows()), 2)

    def reloaded(self):
        self.log.flush()
        return "reload" in (self.dir / "log").read_text().lower()

    def tearDown(self):
        log = (self.dir / "log").read_text()
        bad = [line for line in log.splitlines() if "Error" in line and ".qml" in line]
        self.assertEqual(bad, [], "QML errors:\n" + log)


if __name__ == "__main__":
    unittest.main()
