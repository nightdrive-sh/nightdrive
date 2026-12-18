#!/usr/bin/env python3
"""Viewer (#5446): `.github/ci/check.py --test plugins/viewer/app/viewer_test.py`.

Zoom.js's rules (fit, the steps of ⌘+ ⌘−, the pixels a page is rendered at, Space's page, a typed page) run in
Quickshell offscreen. Then the window itself, a copy of the app offscreen in a throwaway home, is driven over its IPC
with PDFs made here (pycairo; ghostscript locks one): it opens one and counts its pages, a 320-page one at once, goes
to a page, zooms by the rules, and says what is wrong with a file that isn't a PDF, one that is gone and one locked
with a password, which it asks for. Viewer 2 (#5447): the sidebar's contents and where they lead, the search (its
count, the first match from the page in sight, round the matches, a 320-page book searched at once), the text selected
by a drag (from the margin too) and by ⌘A, the right click's rows, and the links: one in the document goes to its
page, a web link to the browser, a file: link nowhere. Each file has a window of its own (#5452): the calls go to the
one last given a file, and viewer_windows_test.py tests the windows themselves."""

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PX_PER_PT = 96 / 72

try:
    import cairo
except ImportError:
    cairo = None


def make_pdf(path, pages, landscape=()):
    """A PDF of `pages` A4 pages saying their number; the pages in `landscape` turned."""
    s = cairo.PDFSurface(str(path), 595, 842)
    c = cairo.Context(s)
    for i in range(pages):
        w, h = (842, 595) if i in landscape else (595, 842)
        s.set_size(w, h)
        c.set_font_size(36)
        c.move_to(60, 100)
        c.show_text("Page %d" % (i + 1))
        c.show_page()
    s.finish()


LINE = "The garden shed keeps its tools on the north wall"


def make_book(path):
    """Six pages of lines, an outline (two chapters, a section in the first), a link to page 5 and a web link on each
    page, a file: link on page 2; "banana" twice on page 3 and once on page 6."""
    s = cairo.PDFSurface(str(path), 595, 842)
    c = cairo.Context(s)
    one = s.add_outline(cairo.PDF_OUTLINE_ROOT, "Chapter One", "page=1", 0)
    s.add_outline(one, "Section A", "page=2 pos=[0 400]", 0)
    s.add_outline(cairo.PDF_OUTLINE_ROOT, "Chapter Two", "page=4", 0)
    for i in range(6):
        c.set_font_size(14)
        for l in range(4):
            c.move_to(60, 100 + 20 * l)
            c.show_text("%s, page %d line %d" % (LINE, i + 1, l + 1))
        if i == 2:
            c.move_to(60, 300); c.show_text("A banana and another banana")
        if i == 5:
            c.move_to(60, 300); c.show_text("The last banana")
        c.move_to(60, 400)
        c.tag_begin(cairo.TAG_LINK, "page=5 pos=[0 100]"); c.show_text("Go to page five"); c.tag_end(cairo.TAG_LINK)
        c.move_to(60, 440)
        c.tag_begin(cairo.TAG_LINK, "uri='https://example.org/garden'"); c.show_text("The guide on the web"); c.tag_end(cairo.TAG_LINK)
        if i == 1:
            c.move_to(60, 480)
            c.tag_begin(cairo.TAG_LINK, "uri='file:///etc/hostname'"); c.show_text("A file on disk"); c.tag_end(cairo.TAG_LINK)
        c.show_page()
    s.finish()


def make_long(path, pages):
    """A long book: "fox" twice on every page"""
    s = cairo.PDFSurface(str(path), 595, 842)
    c = cairo.Context(s)
    for i in range(pages):
        c.set_font_size(12)
        for l in range(2):
            c.move_to(60, 60 + 18 * l); c.show_text("Page %d: the quick brown fox" % (i + 1))
        c.show_page()
    s.finish()


RUNNER = """
import QtQuick
import Quickshell
import "Zoom.js" as Z
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            console.warn("RESULT " + JSON.stringify({
                fitW: Z.fitWidth(900, 595), fitWide: Z.fitWidth(100000, 595), fitNone: Z.fitWidth(0, 595),
                fitPage: Z.fitPage(900, 700, 595, 842), fitPageWide: Z.fitPage(400, 4000, 595, 842),
                ins: [0.05, 0.1, 1, 1.074, 1.0999, 3.5, 4].map(Z.stepIn),
                outs: [5, 4, 1.074, 1, 0.1].map(Z.stepOut),
                size: Z.pageSize(595, 842, 1.5),
                render: Z.renderSize(793, 1123, 1.2), huge: Z.renderSize(5000, 7000, 2),
                steps: [Z.pageStep(3, 0, 1, 12), Z.pageStep(3, 0, -1, 12), Z.pageStep(3, 200, -1, 12),
                        Z.pageStep(11, 0, 1, 12), Z.pageStep(0, 0, -1, 12)],
                typed: ["3", " 12 ", "0", "13", "x", "", "2a"].map(t => Z.typedPage(t, 12)),
                label: Z.label(2, 12), none: Z.label(0, 0),
                keepY: Z.keepY(0.5, 1000, 400, 100),
                keepX: [Z.keepX(0, 800, 600, 300, 800), Z.keepX(100, 1000, 2000, 400, 800), Z.keepX(1900, 2000, 2000, 799, 800)],
                percent: Z.percent(1.074), min: Z.MIN, max: Z.MAX, maxPixels: Z.MAX_PIXELS }))
            Qt.quit()
        }
    }
}
"""


def bare_env(home, run):
    """Quickshell offscreen in a throwaway home: none of the desktop's display, bus or theme"""
    env = {k: v for k, v in os.environ.items()
           if k not in ("WAYLAND_DISPLAY", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "GTK_MODULES", "QT_QPA_PLATFORMTHEME")}
    env.update(HOME=str(home), XDG_RUNTIME_DIR=str(run), XDG_STATE_HOME=str(home / ".local/state"),
               XDG_CONFIG_HOME=str(home / ".config"), XDG_DATA_HOME=str(home / ".local/share"),
               XDG_CACHE_HOME=str(home / ".cache"), QT_QPA_PLATFORM="offscreen", QT_QPA_PLATFORMTHEME="generic",
               NO_COLOR="1")
    return env


def copy_app(to):
    shutil.copytree(HERE, to, ignore=shutil.ignore_patterns("*_test.py", "__pycache__", "*.md", "wordmarks"))


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Rules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "home").mkdir()
            (tmp / "run").mkdir(mode=0o700)
            app = tmp / "app"
            copy_app(app)
            (app / "shell.qml").write_text(RUNNER)
            run = subprocess.run(["qs", "-p", str(app)], env=bare_env(tmp / "home", tmp / "run"),
                                 capture_output=True, text=True, timeout=60)
            log = run.stdout + run.stderr
            line = next((l for l in log.splitlines() if "RESULT " in l), None)
            if not line:
                raise AssertionError("Zoom.js didn't run:\n" + log)
            cls.r = json.loads(line.split("RESULT ", 1)[1])

    def test_fit(self):
        self.assertAlmostEqual(self.r["fitW"], (900 - 48) / (595 * PX_PER_PT), places=4)
        self.assertEqual(self.r["fitWide"], self.r["max"])          # never past 400 %
        self.assertEqual(self.r["fitNone"], 1)                      # not laid out yet: 100 %
        self.assertAlmostEqual(self.r["fitPage"], (700 - 24) / (842 * PX_PER_PT), places=4)   # the height decides
        self.assertAlmostEqual(self.r["fitPageWide"], (400 - 48) / (595 * PX_PER_PT), places=4)   # a tall window: the width

    def test_steps(self):
        self.assertEqual(self.r["ins"], [0.1, 0.25, 1.1, 1.1, 1.25, 4, 4])   # 1.0999 is 1.1: on to 1.25
        self.assertEqual(self.r["outs"], [4, 3, 1, 0.9, 0.1])

    def test_sizes(self):
        self.assertEqual(self.r["size"], {"w": round(595 * PX_PER_PT * 1.5), "h": round(842 * PX_PER_PT * 1.5)})
        self.assertEqual(self.r["render"], {"w": round(793 * 1.2), "h": round(1123 * 1.2)})   # as many pixels as shown
        huge = self.r["huge"]
        self.assertLessEqual(huge["w"] * huge["h"], self.r["maxPixels"] * 1.001)               # capped
        self.assertAlmostEqual(huge["w"] / huge["h"], 5000 / 7000, places=2)                    # its shape kept

    def test_page_step(self):
        # Space: the next; ⇧Space at a page's top: the one before; scrolled into it: its top; the ends hold
        self.assertEqual(self.r["steps"], [4, 2, 3, 11, 0])

    def test_typed_page(self):
        self.assertEqual(self.r["typed"], [2, 11, -1, -1, -1, -1, -1])
        self.assertEqual((self.r["label"], self.r["none"]), ("3 / 12", ""))
        self.assertEqual(self.r["percent"], "107 %")

    def test_keep(self):
        self.assertEqual(self.r["keepY"], 1000 + 200 - 100)
        self.assertEqual(self.r["keepX"], [0, 600, 1200])   # fits: 0; the point kept; the end holds


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
@unittest.skipUnless(cairo, "needs pycairo (python3-cairo) to make the PDFs")
@unittest.skipUnless(Path("/usr/lib64/qt6/qml/QtQuick/Pdf").is_dir(), "needs QtQuick.Pdf (qt6-qtpdf)")
class Window(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = cls.dir = Path(cls.tmp.name)
        (tmp / "home").mkdir()
        (tmp / "run").mkdir(mode=0o700)
        make_pdf(tmp / "sample.pdf", 12, landscape={4})
        make_pdf(tmp / "big book.pdf", 320)            # a space in its name: the URL takes it
        make_book(tmp / "book.pdf")
        make_long(tmp / "long.pdf", 320)
        (tmp / "garbage.pdf").write_bytes(b"%PDF-1.4 not really\n" + bytes(range(256)) * 8)
        cls.locked = None
        if shutil.which("gs"):
            cls.locked = tmp / "locked.pdf"
            subprocess.run(["gs", "-q", "-dNOPAUSE", "-dBATCH", "-sDEVICE=pdfwrite", "-sOwnerPassword=owner",
                            "-sUserPassword=secret", "-sOutputFile=" + str(cls.locked), str(tmp / "sample.pdf")],
                           check=True, capture_output=True, timeout=60)
        cls.app = tmp / "app"
        copy_app(cls.app)
        cls.env = bare_env(tmp / "home", tmp / "run")
        cls.log = open(tmp / "log", "w")
        cls.proc = subprocess.Popen(["qs", "-p", str(cls.app)], env=cls.env, stdout=cls.log, stderr=subprocess.STDOUT,
                                    cwd=str(tmp))
        end = time.time() + 20
        while time.time() < end:
            out = subprocess.run(["qs", "ipc", "-p", str(cls.app), "show"], env=cls.env, capture_output=True,
                                 text=True, cwd=str(tmp)).stdout
            if "target viewer" in out:
                break
            time.sleep(0.2)
        else:
            cls.tearDownClass()
            raise AssertionError("Viewer didn't start:\n" + (tmp / "log").read_text())

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        try:
            cls.proc.wait(10)
        except subprocess.TimeoutExpired:
            cls.proc.kill()
        cls.log.close()
        cls.tmp.cleanup()

    def call(self, *args):
        return subprocess.run(["qs", "ipc", "-p", str(self.app), "call", "viewer", *map(str, args)], env=self.env,
                              capture_output=True, text=True, cwd=str(self.dir), timeout=10).stdout.strip()

    def state(self):
        return json.loads(self.call("state"))

    def until(self, test, seconds=5):
        end = time.time() + seconds
        while True:
            s = self.state()
            if test(s) or time.time() > end:
                return s
            time.sleep(0.05)

    def open(self, name):
        self.call("open", self.dir / name)
        return self.until(lambda s: s["path"].endswith(name) and (s["pages"] > 0 or s["problem"] or s["asking"]))

    def test_opens_and_counts(self):
        s = self.open("sample.pdf")
        self.assertEqual((s["pages"], s["page"], s["label"], s["fit"]), (12, 1, "1 / 12", "width"))
        self.assertIsNone(s["problem"])

    def test_big_opens_at_once(self):
        started = time.time()
        s = self.open("big book.pdf")
        self.assertEqual(s["pages"], 320)
        self.assertLess(time.time() - started, 3)
        self.call("goTo", 300)
        s = self.until(lambda s: s["page"] == 300)
        self.assertEqual(s["label"], "300 / 320")
        self.call("goTo", 999)                          # past the end: the last
        self.assertEqual(self.until(lambda s: s["page"] == 320)["page"], 320)

    def test_zoom(self):
        fit = self.open("sample.pdf")["zoom"]
        self.call("zoom", "in")
        s = self.state()
        self.assertGreater(s["zoom"], fit)
        self.assertEqual(s["fit"], "")                  # a zoom of its own: neither fit picked
        self.call("zoom", "out")
        self.call("zoom", "out")
        self.assertLess(self.state()["zoom"], fit)
        self.call("zoom", "fit")                        # ⌘0: the width again
        self.assertEqual((self.state()["zoom"], self.state()["fit"]), (fit, "width"))
        self.call("zoom", "toggle")                     # z: the whole page, smaller in a tall-enough window or not
        s = self.state()
        self.assertEqual(s["fit"], "page")
        self.assertLessEqual(s["zoom"], fit)
        self.call("zoom", "fit")                        # ⌘0 keeps the fit picked
        self.assertEqual(self.state()["fit"], "page")
        self.call("zoom", "1000")
        self.assertEqual(self.state()["zoom"], 4)       # 400 % at most
        self.call("zoom", "1")
        self.assertEqual(self.state()["zoom"], 0.1)
        self.call("zoom", "width")

    def test_not_a_pdf(self):
        s = self.open("garbage.pdf")
        self.assertEqual(s["pages"], 0)
        self.assertIn("doesn't open as a PDF", s["problem"]["title"])
        s = self.open("gone.pdf")
        self.assertIn("Can't find gone.pdf", s["problem"]["title"])

    def test_password(self):
        if not self.locked:
            self.skipTest("needs ghostscript (gs) to lock a PDF")
        s = self.open("locked.pdf")
        self.assertTrue(s["asking"] and s["locked"] and not s["wrong"], s)
        self.assertIsNone(s["problem"])                 # the prompt, not an error
        self.call("password", "wrong")
        s = self.until(lambda s: s["asking"] and s["wrong"])
        self.assertTrue(s["wrong"], s)                  # asked again, saying so
        self.call("password", "secret")
        s = self.until(lambda s: s["pages"] == 12)
        self.assertEqual((s["pages"], s["asking"]), (12, False))
        self.call("close")                              # its window closed: opened again, it asks again
        # Another file opened while it asks: in a window of its own (#5452), which the answer isn't tried on (review)
        self.assertTrue(self.open("locked.pdf")["asking"])
        s = self.open("sample.pdf")
        self.assertEqual((s["pages"], s["asking"], s["problem"]), (12, False, None))
        self.call("password", "anything")
        self.assertEqual(self.state()["pages"], 12)
        # Its window still asks; Esc: locked, saying so
        self.assertTrue(self.open("locked.pdf")["asking"])
        self.call("password", "")
        s = self.until(lambda s: s["problem"])
        self.assertIn("locked.pdf is locked", s["problem"]["title"])


    # Viewer 2 (#5447)

    def test_contents(self):
        s = self.open("book.pdf")
        self.assertEqual(s["outline"], [[0, "Chapter One", 1], [1, "Section A", 2], [0, "Chapter Two", 4]])
        self.assertEqual((s["tab"], s["outlineAt"]), ("pages", 0))
        self.call("sidebarTab", "contents")
        self.assertEqual(self.state()["tab"], "contents")
        self.call("contents", 1)                        # Section A: page 2, 400 points down it
        s = self.until(lambda s: s["page"] == 2)
        self.assertEqual((s["page"], s["outlineAt"]), (2, 1))
        self.call("contents", 2)
        self.assertEqual(self.until(lambda s: s["page"] == 4)["outlineAt"], 2)
        self.call("sidebarTab", "pages")
        s = self.open("sample.pdf")                     # no contents: the pages only
        self.assertEqual((s["outline"], s["tab"]), ([], "pages"))

    def test_sidebar(self):
        self.open("sample.pdf")
        shown = self.state()["sidebar"]
        self.call("sidebar", "toggle")                  # ⌘B, ⇧F
        self.assertEqual(self.state()["sidebar"], not shown)
        self.call("sidebar", "toggle")
        self.assertEqual(self.state()["sidebar"], shown)
        self.call("thumb", 7)                           # a page's thumbnail clicked
        self.assertEqual(self.until(lambda s: s["page"] == 7)["page"], 7)

    def test_search(self):
        self.open("book.pdf")
        self.call("search", "banana")
        s = self.until(lambda s: s["matches"] == 3 and s["match"])
        self.assertEqual((s["matches"], s["match"], s["matchPage"], s["searching"]), (3, 1, 3, True))
        self.assertEqual(s["page"], 3)                  # the match brought into sight
        self.call("find", 1)
        self.assertEqual((self.state()["match"], self.state()["matchPage"]), (2, 3))
        self.call("find", 1)
        self.assertEqual(self.state()["matchPage"], 6)
        self.call("find", 1)                            # past the last: the first again
        self.assertEqual(self.state()["match"], 1)
        self.call("find", -1)
        self.assertEqual(self.until(lambda s: s["page"] == 6)["match"], 3)
        self.call("search", "zzz")
        s = self.until(lambda s: s["query"] == "zzz")
        self.assertEqual((s["matches"], s["match"]), (0, 0))
        self.call("closeSearch")
        s = self.state()
        self.assertEqual((s["searching"], s["query"], s["matches"]), (False, "", 0))

    def test_search_from_here(self):
        # A 320-page book searched at once, its first match the first from the page in sight; past the last from there,
        # the document's first
        self.open("long.pdf")
        self.call("goTo", 200)
        started = time.time()
        self.call("search", "fox")
        s = self.until(lambda s: s["matches"] == 640)
        self.assertEqual(s["matches"], 640)
        self.assertLess(time.time() - started, 4)       # Qt's own pace was a page each 100 ms: 32 s
        self.assertEqual((s["match"], s["matchPage"]), (399, 200))
        self.call("search", "Page 3:")                  # only on page 3, behind the page in sight
        s = self.until(lambda s: s["query"] == "Page 3:" and s["match"])
        self.assertEqual((s["matches"], s["matchPage"], s["page"]), (2, 3, 3))
        self.call("closeSearch")

    def test_select(self):
        self.open("book.pdf")
        # A drag over the first line (y 100 is its baseline, the text above it)
        t = self.call("select", 1, 62, 96, 200, 96)
        self.assertTrue(t and LINE.startswith(t), t)
        # From the left margin down to the margin beside the third line: from the first line's start to the second's end
        self.call("select", 1, 10, 96, 10, 136)
        s = self.state()
        self.assertTrue(s["selected"].startswith("The garden shed") and "line 2" in s["selected"], s["selected"])
        self.assertNotIn("\r", s["selected"])
        self.assertEqual(s["selPage"], 1)
        # ⌘A: the page's text, all of it; Copy gives it with plain line ends
        self.call("goTo", 3)
        t = self.call("selectPage")
        self.assertIn("line 1", t)
        self.assertIn("another banana", t)
        copied = json.loads(json.dumps(self.call("copy")))
        self.assertIn("another banana", copied)
        self.assertNotIn("\r", copied)
        self.assertEqual(self.state()["selPage"], 3)
        # A click elsewhere lets it go
        self.call("click", 3, 300, 700, "true")
        s = self.state()
        self.assertEqual((s["selected"], s["selPage"]), ("", 0))

    def test_another_file(self):
        # Another file opens in a window of its own (#5452): the last one's search and selection stay with it, and the
        # new one has neither
        self.open("long.pdf")
        self.call("search", "Page")
        self.assertEqual(self.until(lambda s: s["matches"] == 640)["matches"], 640)
        self.call("goTo", 3)
        self.call("selectPage")
        s = self.open("big book.pdf")
        self.assertEqual((s["selected"], s["selPage"], s["query"], s["searching"]), ("", 0, "", False))
        self.assertEqual(len(json.loads(self.call("windows"))), len({w["path"] for w in json.loads(self.call("windows"))}))
        s = self.open("long.pdf")                       # its window again, read again, on its page
        self.assertEqual(self.until(lambda s: s["page"] == 3)["page"], 3)
        self.call("closeSearch")

    def test_links(self):
        self.open("book.pdf")
        self.call("click", 1, 80, 395, "false")         # "Go to page five"
        s = self.until(lambda s: s["page"] == 5)
        self.assertEqual(s["page"], 5)
        self.call("click", 2, 80, 435, "true")          # the web link, to the browser (dry: nothing opens)
        self.assertEqual(self.state()["opened"], "https://example.org/garden")
        self.call("click", 2, 80, 475, "true")          # a file: link isn't opened at a document's word
        self.assertEqual(self.state()["opened"], "https://example.org/garden")

    def test_menu(self):
        self.open("book.pdf")
        self.call("click", 1, 300, 700, "true")         # nothing selected
        self.assertEqual(self.call("menu", 1, 300, 700), "")
        self.assertEqual(self.call("menu", 1, 80, 435), "Open Link, Copy Link")
        self.call("closeMenu")
        self.assertEqual(self.call("menu", 1, 80, 395), "Go to Page 5")
        self.call("closeMenu")
        self.call("select", 1, 62, 96, 200, 96)
        self.assertEqual(self.call("menu", 1, 300, 700), "Copy")
        self.call("closeMenu")
        self.assertEqual(self.call("menu", 1, 80, 435), "Open Link, Copy, Copy Link")
        self.call("closeMenu")


if __name__ == "__main__":
    unittest.main()
