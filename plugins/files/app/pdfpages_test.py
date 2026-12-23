#!/usr/bin/env python3
"""Quick Look's ← → turn a PDF's pages (PdfPages.qml, #5358): `.github/ci/check.py --test
plugins/files/app/pdfpages_test.py`. PdfPages runs in Quickshell (offscreen) with Files' own cli.py drawing the pages
of a made-up PDF (lib/pdf_sample.py) into a throwaway cache: a turn on shows the page drawn, a turn past the last page
or before the first is refused, three turns at once end on the last one asked, page 1 is peek's picture again, and
a page of a file gone since is said to be not drawn."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIB = HERE.parent / "lib"
sys.path.insert(0, str(LIB))
import pdf_sample  # noqa: E402

RUNNER = """
import QtQuick
import Quickshell
ShellRoot {
    id: root
    property var log: []
    function note(what, p) { p = p || pages; log.push([what, p.page, p.picture, p.failed]) }
    PdfPages {
        id: pages
        helper: "%s"
        info: ({ path: "%s", picture: "/first.png", pages: 4 })
    }
    PdfPages {                                         // a PDF gone since it was peeked
        id: gone
        helper: "%s"
        info: ({ path: "%s", picture: "/first.png", pages: 4 })
    }
    // Each step waits for the drawing it set off: the page's picture, or the time a refused turn would have taken
    property var steps: [
        () => { root.note("back from 1: " + pages.turn(-1)) },
        () => { pages.turn(1) },
        () => { root.note("on to 2") },
        () => { pages.turn(1); pages.turn(1); pages.turn(1) },      // a key held down: 3, 4, then nothing past 4
        () => { root.note("held to 4") },
        () => { root.note("past 4: " + pages.turn(1)) },
        () => { pages.turn(-3); root.note("back to 1") },
        () => { gone.turn(1) },
        () => { root.note("gone", gone) }
    ]
    property int at: 0
    Timer {
        interval: 50; repeat: true; running: true
        property int waited: 0
        onTriggered: {
            if ((pages.drawing || gone.drawing) && ++waited < 300) return
            waited = 0
            if (root.at === root.steps.length) { console.warn("RESULT " + JSON.stringify(root.log)); Qt.quit(); return }
            root.steps[root.at++]()
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs") and shutil.which("pdftoppm"), "needs Quickshell (qs) and pdftoppm")
class PdfPagesTurn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        pdf = Path(cls.tmp, "doc.pdf")
        pdf.write_bytes(pdf_sample.pdf(4))
        shell = Path(cls.tmp, "shell.qml")
        # PdfPages and the Format.js it imports beside the shell: Quickshell takes no import from outside its folder
        for name in ("PdfPages.qml", "Format.js"):
            shutil.copy(HERE / name, cls.tmp)
        Path(cls.tmp, "kit").symlink_to((HERE / "kit").resolve())       # Format.js' FilePath.js
        cli = LIB / "cli.py"
        shell.write_text(RUNNER % (cli, pdf, cli, Path(cls.tmp, "gone.pdf")))
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", XDG_CACHE_HOME=cls.tmp + "/cache")
        run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=90)
        line = next((l for l in (run.stdout + run.stderr).splitlines() if "RESULT " in l), None)
        if line is None:
            raise AssertionError("no result from qs:\n" + run.stdout + run.stderr)
        cls.log = {what: (page, picture, failed) for what, page, picture, failed
                   in json.loads(line.split("RESULT ", 1)[1])}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_no_page_before_the_first(self):
        self.assertEqual(self.log["back from 1: false"], (1, "", False))

    def test_a_turn_shows_the_next_page(self):
        page, picture, failed = self.log["on to 2"]
        self.assertEqual((page, failed), (2, False))
        self.assertTrue(picture.endswith("-2.png") and Path(picture).stat().st_size, picture)

    def test_turns_at_once_end_on_the_last_asked(self):
        page, picture, failed = self.log["held to 4"]
        self.assertEqual((page, failed), (4, False))
        self.assertTrue(picture.endswith("-4.png"), picture)

    def test_no_page_past_the_last(self):
        self.assertEqual(self.log["past 4: false"][0], 4)

    def test_a_page_that_cant_be_drawn_says_so(self):
        """The corner says so rather than a number over the page before"""
        self.assertEqual(self.log["gone"], (2, "", True))

    def test_page_one_is_peeks_picture(self):
        self.assertEqual(self.log["back to 1"], (1, "", False))


if __name__ == "__main__":
    sys.exit(unittest.main())
