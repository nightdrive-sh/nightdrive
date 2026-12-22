#!/usr/bin/env python3
"""What Viewer's keys do where a document differs from a list (#5709), beside appkeys_test.py: a page number typed, the
matches stepped through, ⇧ held, the key sheet up, nothing open, and Print's panel or the password's prompt over the pages."""
import json
import shutil
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(Path(__file__).resolve().parent)]
import appkeys  # noqa: E402
import viewer_test  # noqa: E402

PAGES = 6


def fill(home, env):
    viewer_test.make_book(home / "book.pdf")


@unittest.skipUnless(appkeys.available() and viewer_test.cairo, "needs Quickshell (qs) and pycairo")
class OwnKeys(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # A window for each test, started a few at a time: a start is mostly waiting, and one by one they took a minute
        empty = ("test_nothing_open", "test_password_up")
        names = unittest.defaultTestLoader.getTestCaseNames(cls)
        with ThreadPoolExecutor(4) as pool:
            cls.apps = dict(zip(names, pool.map(lambda n: cls.start(n not in empty), names)))

    @classmethod
    def start(cls, book):
        app = appkeys.App("plugins/viewer/app", fill)
        cls.addClassCleanup(app.close)
        if book:
            app.call("viewer", "open", app.home / "book.pdf")
            app.until(lambda s: cls.viewer(app)["pages"] == PAGES)
        else:
            app.state()
        return app

    def app(self):
        return self.apps[self._testMethodName]

    @staticmethod
    def viewer(app):
        return json.loads(app.call("viewer", "state") or '{"pages": 0}')

    def after(self, app, *keys):
        """Viewer's state after the keys, once a scroll's glide is over."""
        app.press(*keys, quiet=250)
        return self.viewer(app)

    def test_pages(self):
        app = self.app()
        for key, page in (("End", 6), ("Home", 1), ("Space", 2), ("Next", 3), ("shift+Next", 4), ("shift+Space", 3),
                          ("Prior", 2), ("shift+Prior", 1), ("G", 6), ("shift+Home", 1), ("shift+End", 6)):
            self.assertEqual(self.after(app, key)["page"], page, key)
        self.assertEqual(self.after(app, "g", "g")["page"], 1)
        top = self.after(app, "J")["top"]
        self.assertGreater(top, 0)
        self.assertLess(self.after(app, "K")["top"], top)

    def test_page_number(self):
        app = self.app()
        self.assertTrue(app.press("4")["field"])
        self.assertEqual(self.viewer(app)["page"], 1)
        self.assertEqual(self.after(app, "Return")["page"], 4)
        app.press("0")
        self.assertEqual(self.after(app, "2", "Return")["page"], 2)
        self.assertEqual(self.after(app, "ctrl+l", "5", "Return")["page"], 5)
        app.press("3")
        self.assertFalse(app.press("Escape")["field"])
        self.assertEqual(self.viewer(app)["page"], 5)

    def test_matches(self):
        app = self.app()
        before = app.state()
        for key in ("n", "N"):
            self.assertEqual(app.press(key), before, "%s without a search" % key)
        app.call("viewer", "search", "page")
        app.until(lambda s: self.viewer(app)["matches"] > 2)
        app.press("Return")
        app.call("viewer", "goTo", 1)
        found = self.viewer(app)["matches"]
        # The keys back on the pages, the search still open: ⌘L and Esc
        app.press("ctrl+l", "Escape")
        at = self.viewer(app)["match"]
        self.assertEqual(self.after(app, "n")["match"], at % found + 1)
        self.assertEqual(self.after(app, "N")["match"], at)

    def test_escape(self):
        app = self.app()
        app.press("/")
        app.press("ctrl+l", "Escape")
        self.assertTrue(self.after(app, "ctrl+a")["selected"])
        s = self.after(app, "Escape")
        self.assertEqual((s["selected"], s["searching"]), ("", True))
        self.assertFalse(self.after(app, "Escape")["searching"])

    def test_copy(self):
        # ⌘C as Hyprland sends it, and as itself (#5718); with nothing selected it says nothing
        app = self.app()
        self.assertNotIn("Copied", app.press("ctrl+Insert")["texts"])
        app.press("ctrl+a")
        for key in ("ctrl+Insert", "ctrl+c"):
            self.assertIn("Copied", app.press(key)["texts"], key)
            app.until(lambda s: "Copied" not in s["texts"], 15)
            self.assertNotIn("Copied", app.state()["texts"])

    def test_zoom_and_sidebar(self):
        app = self.app()
        fit, side = (self.viewer(app)[k] for k in ("fit", "sidebar"))
        self.assertNotEqual(self.after(app, "z")["fit"], fit)
        self.assertEqual(self.after(app, "Z")["fit"], fit)
        self.assertEqual(self.after(app, "F")["sidebar"], not side)
        self.assertEqual(self.after(app, "ctrl+b")["sidebar"], side)

    def test_not_the_pages(self):
        app = self.app()
        before = app.state()
        for key in ("Tab", "h", "l", "o", "s", "d", "Return", "Left", "Right", "ctrl+n", "ctrl+Down", "alt+j"):
            self.assertEqual(app.press(key), before, key)

    def test_sheet_up(self):
        app = self.app()
        self.assertTrue(app.press("?")["sheet"])
        self.assertFalse(app.press("End")["sheet"])
        self.assertEqual(self.viewer(app)["page"], PAGES)
        app.press("?")
        self.assertTrue(self.after(app, "ctrl+a")["selected"])

    def test_nothing_open(self):
        app = self.app()
        before = app.state()
        for key in ("3", "0", "n", "ctrl+f", "ctrl+a", "End", "Escape"):
            self.assertEqual(app.press(key), before, key)
        self.assertTrue(app.press("/")["field"])

    def test_print_up(self):
        app = self.app()
        side = self.viewer(app)["sidebar"]
        self.assertTrue(self.after(app, "ctrl+p")["printing"])
        s = self.after(app, "ctrl+b")
        self.assertEqual((s["sidebar"], s["printing"]), (not side, True))
        self.assertTrue(self.after(app, "ctrl+f")["searching"])

    @unittest.skipUnless(shutil.which("gs"), "needs ghostscript (gs) to lock a PDF")
    def test_password_up(self):
        app = self.app()
        side, locked = self.viewer(app)["sidebar"], app.home / "locked.pdf"
        subprocess.run(["gs", "-q", "-dNOPAUSE", "-dBATCH", "-sDEVICE=pdfwrite", "-sOwnerPassword=secret",
                        "-sUserPassword=secret", "-sOutputFile=" + str(locked), str(app.home / "book.pdf")], check=True)
        app.call("viewer", "open", locked)
        app.until(lambda s: self.viewer(app)["asking"])
        s = self.after(app, "ctrl+f")
        self.assertEqual((s["searching"], s["asking"]), (False, True))
        self.assertEqual(self.after(app, "ctrl+b")["sidebar"], not side)


if __name__ == "__main__":
    unittest.main()
