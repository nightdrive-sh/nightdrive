#!/usr/bin/env python3
"""Selecting an article's text with the mouse and copying it (#5411): BlockText is a TextEdit set as the Text was (the
lines beside the drop cap, the indent), TextSelect runs a selection across blocks and the opening (HeroText), and
SelectArea turns the mouse's steps into it, a click on a link still opening the link. A right click's menus have
Copy Link where there is a link to copy (#5412).

The components run in Quickshell (offscreen) from a copy of the app, their answers read back; wl-copy is a stand-in
that writes what it is given to a file, so the clipboard's contents are checked without touching the real one."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

LOREM = ("Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod tempor incididunt ut labore et dolore "
         "magna aliqua. Ut enim ad minim veniam, quis nostrud exercitation ullamco laboris nisi ut aliquip ex ea. ")

RUNNER = """
import QtQuick
import Quickshell
import qs.kit
ShellRoot {
FloatingWindow {
    implicitWidth: 900; implicitHeight: 900
    AppLook { id: lk }
    Type { id: ty }
    QtObject { id: app; property var opened: []; function openUrl(u) { opened.push(u) } function say(t) {}
               function hasLink(st) { return !!st && /^https?:/.test(st.link || "") } }
    StoryMenu { id: storyMenu; c: lk; app: app }
    TextSelect { id: sel; app: app }
    Item {
        id: page
        width: 900; height: 900
        SelectArea { id: area; anchors.fill: parent; z: 1; sel: sel; c: lk; app: app; story: ({ link: "https://example.invalid/story" }) }
        // The opening as Pages.qml measures it, unseen at the same place: the pointer finds the one shown
        Item { opacity: 0; HeroText { id: unseen; x: 450; y: 800; width: 300; c: lk; sel: sel; key: -1; full: "Unseen copy"; font.pixelSize: 40 } }
        HeroText { id: head; x: 20; width: 600; c: lk; sel: sel; key: -1; full: "The headline"; font.pixelSize: 40 }
        BlockText { id: b0; x: 20; y: 80; width: 400; t: ty; c: lk; sel: sel; key: 0; dropCap: true; capWidth: 50
                    block: ({ t: "p", h: "Selecting text, %(lorem)s" }) }
        BlockText { id: b1; x: 20; y: 400; width: 400; t: ty; c: lk; sel: sel; key: 1; indent: true
                    block: ({ t: "p", h: "Second has <a href=\\"https://example.invalid/x\\">a link</a> in it." }) }
        // Block 2 is on a page not made: only its measured copy is there
        BlockText { id: m2; visible: false; width: 400; t: ty; c: lk; sel: sel; key: 2; measure: true
                    block: ({ t: "p", h: "Only measured." }) }
        BlockText { id: b3; x: 20; y: 500; width: 400; t: ty; c: lk; sel: sel; key: 3
                    block: ({ t: "p", h: "Third block." }) }
        BlockText { id: short; x: 450; width: 400; t: ty; c: lk; dropCap: true; capWidth: 50; block: ({ t: "p", h: "Short." }) }
        BlockText { id: beside; x: 450; y: 200; width: 400; t: ty; c: lk; capRoom: 2; capWidth: 50; indent: true
                    block: ({ t: "p", h: "%(lorem)s" }) }
        HeroText { id: cut; x: 450; y: 600; width: 300; c: lk; maxLines: 2; full: "%(lorem)s" }
    }
    Timer {
        running: true; interval: 600
        onTriggered: { try { run() } catch (e) { console.warn("FAILED " + e) } quit.start() }
        // A place in text t, in the area's coordinates: a little inside the character
        function at(t, pos) { const r = t.positionToRectangle(pos); return t.mapToItem(area, r.x + 2, r.y + 6) }
        function run() {
            const out = {}
            out.unseenFound = sel.at(area, Qt.point(460, 815)).t === unseen
            out.capLines = b0.lines; out.capBase = b0.base; out.capStart = b0.plain(0, 8)
            out.shortLines = short.lines
            const r0 = beside.positionToRectangle(beside.base), r3 = beside.positionToRectangle(beside.posAt(0, 2.5 * beside.lineH) + beside.base)
            out.besideFirstX = r0.x; out.besideThirdX = r3.x; out.besideIndent = beside.indentWidth
            out.cut = cut.shown; out.cutLines = cut.lineCount

            // A drag from the headline's third letter into the second block's sixth
            let p = at(head, 2), q = at(b1, 6)
            area.pressAt(p.x, p.y, false); area.moveTo(q.x, q.y); area.releaseAt(q.x, q.y)
            out.dragged = sel.selectedText
            out.current = AppSelection.current === sel
            sel.copy()
            // Shift carries it on into the third block, past the one only measured
            q = at(b3, 5)
            area.pressAt(q.x, q.y, true); area.releaseAt(q.x, q.y)
            out.shifted = sel.selectedText
            out.shownIn3 = b3.selectedText
            // A click on the link opens it; a click on words lets the selection go
            const li = b1.plain(0, b1.size()).indexOf("a link")
            q = at(b1, li + 2)
            area.pressAt(q.x, q.y, false); out.link = area.releaseAt(q.x, q.y); out.opened = app.opened
            q = at(b3, 2)
            area.pressAt(q.x, q.y, false); area.releaseAt(q.x, q.y)
            out.cleared = sel.selectedText; out.clearedIn1 = b1.selectedText
            // A double click picks the word
            q = at(b1, 3)
            area.pressAt(q.x, q.y, false); area.releaseAt(q.x, q.y); area.pressAt(q.x, q.y, false); area.doubleAt(q.x, q.y); area.releaseAt(q.x, q.y)
            out.word = sel.selectedText
            // A right click on the words: Copy for the selection, Copy Link for the article (#5412); a book has no link
            out.menuSelected = area.menuAt(q.x, q.y)
            sel.deselect()
            out.menuArticle = area.menuAt(q.x, q.y)
            area.story = null
            out.menuBook = area.menuAt(q.x, q.y)
            // A story's menu on the front page and the list: Copy Link with Read later and Save, where it has a link
            out.storyMenu = storyMenu.openFor({ link: "https://example.invalid/s" }, page, Qt.point(10, 10))
            out.storyMenuNoLink = storyMenu.openFor({ link: "" }, page, Qt.point(10, 10))
            console.warn("RESULT " + JSON.stringify(out))
            cut.font.pixelSize = 30         // ⌘+: cut again to its lines, after it is laid out (quit's)
        }
    }
    Timer {
        id: quit; interval: 800                                     // wl-copy's stand-in writes meanwhile
        onTriggered: { console.warn("BIGGER " + JSON.stringify({ lines: cut.lineCount, shown: cut.shown })); Qt.quit() }
    }
}
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class TextSelectTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "app"
            shutil.copytree(HERE, app, ignore=shutil.ignore_patterns("*_test.py", "__pycache__", "*.md", "wordmarks"))
            (app / "shell.qml").write_text(RUNNER % {"lorem": LOREM * 2})
            bin_dir = Path(tmp) / "bin"
            bin_dir.mkdir()
            clip = Path(tmp) / "clipboard"
            (bin_dir / "wl-copy").write_text("#!/bin/sh\ncat > '%s'\n" % clip)
            (bin_dir / "wl-copy").chmod(0o755)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1",
                       PATH=str(bin_dir) + os.pathsep + os.environ.get("PATH", ""))
            env.pop("WAYLAND_DISPLAY", None)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
            cls.clipboard = clip.read_text() if clip.exists() else None
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found or "FAILED" in log:
            raise AssertionError("the components didn't run:\n" + log)
        cls.out = json.loads(found.group(1))
        cls.bigger = json.loads(re.search(r"BIGGER (\{.*\})", log).group(1))

    def test_the_lines_go_beside_the_cap_as_before(self):
        o = self.out
        self.assertGreater(o["capLines"], 3)
        self.assertEqual(o["capBase"], 2)                       # the floated table's two places
        self.assertEqual(o["capStart"], "Selecting")            # the cap's letter, drawn apart, is in the text
        self.assertEqual(o["shortLines"], 1)                    # the table beside it isn't counted as lines
        self.assertAlmostEqual(o["besideFirstX"], 50 + o["besideIndent"], delta=1)
        self.assertAlmostEqual(o["besideThirdX"], 0, delta=1)

    def test_a_long_line_is_cut_with_an_ellipsis(self):
        self.assertTrue(self.out["cut"].endswith("…"))
        self.assertEqual(self.out["cutLines"], 2)

    def test_an_unseen_copy_is_passed_over(self):
        self.assertFalse(self.out["unseenFound"])

    def test_a_bigger_text_is_cut_again(self):
        self.assertEqual(self.bigger["lines"], 2)
        self.assertTrue(self.bigger["shown"].endswith("…"))
        self.assertLess(len(self.bigger["shown"]), len(self.out["cut"]))

    def test_a_drag_selects_from_the_headline_into_the_text(self):
        got = self.out["dragged"]
        self.assertTrue(got.startswith("e headline\n\nSelecting text, Lorem"), got)
        self.assertTrue(got.endswith("\n\nSecond"), got)
        self.assertTrue(self.out["current"])

    def test_copy_puts_it_on_the_clipboard(self):
        self.assertEqual(self.clipboard, self.out["dragged"])

    def test_shift_carries_it_on_past_a_block_only_measured(self):
        got = self.out["shifted"]
        self.assertTrue(got.endswith("\n\nOnly measured.\n\nThird"), got)
        self.assertEqual(self.out["shownIn3"], "Third")

    def test_a_click_on_a_link_still_opens_it(self):
        self.assertEqual(self.out["link"], "https://example.invalid/x")
        self.assertEqual(self.out["opened"], ["https://example.invalid/x"])

    def test_a_click_on_words_lets_the_selection_go(self):
        self.assertEqual(self.out["cleared"], "")
        self.assertEqual(self.out["clearedIn1"], "")

    def test_a_double_click_picks_the_word(self):
        self.assertEqual(self.out["word"], "Second")

    def test_a_right_click_gives_copy_link(self):
        self.assertEqual(self.out["menuSelected"], "Copy, Copy Link")
        self.assertEqual(self.out["menuArticle"], "Copy Link")
        self.assertEqual(self.out["menuBook"], "")
        self.assertEqual(self.out["storyMenu"], "Read later, Save, Copy Link")
        self.assertEqual(self.out["storyMenuNoLink"], "Read later, Save")


if __name__ == "__main__":
    unittest.main()
