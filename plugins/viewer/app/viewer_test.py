#!/usr/bin/env python3
"""Viewer (#5446): `.github/ci/check.py --test plugins/viewer/app/viewer_test.py`.

Zoom.js's rules (fit, the steps of ⌘+ ⌘−, the pixels a page is rendered at, Space's page, a typed page) run in
Quickshell offscreen. Then the window itself, a copy of the app offscreen in a throwaway home, is driven over its IPC
with PDFs made here (pycairo; ghostscript locks one): it opens one and counts its pages, a 320-page one at once, goes
to a page, zooms by the rules, and says what is wrong with a file that isn't a PDF, one that is gone and one locked
with a password, which it asks for."""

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
        # Another file opened while it asks: the prompt goes, and isn't tried on the new one (review)
        self.open("locked.pdf")
        s = self.open("sample.pdf")
        self.assertEqual((s["pages"], s["asking"], s["problem"]), (12, False, None))
        self.call("password", "anything")
        self.assertEqual(self.state()["pages"], 12)
        # Esc: locked, saying so
        self.open("locked.pdf")
        self.call("password", "")
        s = self.until(lambda s: s["problem"])
        self.assertIn("locked.pdf is locked", s["problem"]["title"])


if __name__ == "__main__":
    unittest.main()
