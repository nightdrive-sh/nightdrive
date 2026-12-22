#!/usr/bin/env python3
"""An article's picture at the left in a wide window (#5663): the opening and two columns beside it on the first page,
three columns after it; on top (a portrait one in the column) in a narrower window or with text too big for the
columns; no room left for one an article doesn't have; and the text's end clear of the line under it at every size.

ArticleView.qml runs offscreen in a copy of the app with a stand-in for the window, at each width and text size, and
says how it laid the article out."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

RUNNER = """
import QtQuick
import Quickshell
import qs.kit
ShellRoot {
FloatingWindow {
    id: win
    implicitWidth: 1700; implicitHeight: 900
    AppLook { id: lk }
    Type { id: ty }
    QtObject {
        id: app
        property string sourceName: "New"
        property var look: lk
        property QtObject store: QtObject { signal articleLoaded(string id, var data); function article(id) {} }
        function feedName(f) { return "Daily" }
        function say(t) {}
        function finishedLater(s) {}
        function hasLink(s) { return false }
    }
    ArticleView { id: view; height: 828; width: 1276; c: lk; t: ty; app: app }
    // [name, picture, width, text size, page to turn to first]; no picture named: the same article goes on
    property var steps: [["wide", "land", 1276, 1.0], ["narrow", "", 1188, 1.0], ["one", "", 420, 1.0],
                         ["big", "land", 1276, 1.38], ["none", "none", 1276, 1.0],
                         ["portraitWide", "port", 1276, 1.0, 1], ["portraitNarrow", "", 1188, 1.0], ["portraitBack", "", 1276, 1.0]]
    property var step
    function pages() { return Array.from(view.children).find(x => x.heroX !== undefined) }
    function go() {
        step = steps.shift()
        if (!step) { console.warn("DONE"); Qt.quit(); return }
        const [name, pic, w, scale] = step
        view.width = w; ty.scale = scale
        if (pic) {
            const image = pic === "none" ? null : { path: "/nowhere.jpg", w: pic === "land" ? 1600 : 700, h: 900 }
            view.show({ id: name, feed: "f", title: "A headline", summary: "", image: image, published: 1 })
            const blocks = []
            for (let i = 0; i < 40; i++) blocks.push({ t: "p", h: "P" + i + " " + "some words of the story ".repeat(16) })
            app.store.articleLoaded(name, { blocks: blocks })
        }
        turner.start()
    }
    Timer { id: turner; interval: 500; onTriggered: { if (win.step[4]) view.turn(win.step[4]); teller.start() } }
    Timer {
        id: teller; interval: 600
        onTriggered: {
            const p = win.pages(), at = p.anchor()
            let end = 0
            view.pages.forEach((pg, n) => pg.cols.forEach(col => col.forEach(x => end = Math.max(end, x.y + x.h + (n ? 0 : p.heroH)))))
            console.warn("SAW " + JSON.stringify({ name: win.step[0], beside: p.beside, cols: view.pages.map(x => x.cols.length),
                heroX: p.heroX, spread: p.spreadW, width: p.width, page: view.page, opens: (view.blocks[at.b].h || "").split(" ")[0],
                images: view.blocks.filter(b => b.t === "img").length, gap: p.height - p.footerH + 10 - end, line: ty.bodyLine }))
            win.go()
        }
    }
    Timer { running: true; interval: 500; onTriggered: win.go() }
}
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class ArticleWide(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "app"
            shutil.copytree(HERE, app, ignore=shutil.ignore_patterns("*_test.py", "__pycache__", "*.md", "wordmarks"))
            (app / "shell.qml").write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
            log = run.stdout + run.stderr
        if "DONE" not in log:
            raise AssertionError("the article wasn't laid out:\n" + log)
        cls.saw = {d["name"]: d for d in map(json.loads, re.findall(r"SAW (\{.*\})", log))}

    def test_wide_has_two_columns_beside_the_picture_then_three(self):
        for name in ("wide", "portraitWide"):
            d = self.saw[name]
            self.assertTrue(d["beside"], d)
            self.assertEqual(d["cols"][0], 2, d)
            self.assertEqual(set(d["cols"][1:]), {3}, d)
            self.assertGreater(d["heroX"], 300, d)
            self.assertLessEqual(d["spread"], d["width"] - 128, d)
            self.assertEqual(d["images"], 0, d)

    def test_narrower_or_with_the_biggest_text_it_stays_on_top(self):
        for name, cols in (("narrow", 2), ("one", 1), ("big", 2)):
            d = self.saw[name]
            self.assertFalse(d["beside"], d)
            self.assertEqual((set(d["cols"]), d["heroX"]), ({cols}, 0), d)

    def test_without_a_picture_no_room_is_left_for_one(self):
        d = self.saw["none"]
        self.assertEqual((d["beside"], set(d["cols"]), d["heroX"]), (False, {2}, 0), d)

    def test_a_new_width_keeps_the_place_when_the_portrait_moves_into_the_text(self):
        wide, narrow, back = (self.saw[n] for n in ("portraitWide", "portraitNarrow", "portraitBack"))
        self.assertEqual((wide["page"], narrow["images"], back["images"]), (1, 1, 0))
        # The paragraph the page opened with is on the page shown: at its top, or a few further down it
        n = [int(d["opens"][1:]) for d in (wide, narrow, back)]
        self.assertGreater(n[0], 1)
        self.assertLessEqual(n[1], n[0])
        self.assertLessEqual(n[0] - n[1], 12, n)
        self.assertEqual(n[2], n[0], n)

    def test_the_text_ends_clear_of_the_line_under_it(self):
        for d in self.saw.values():
            self.assertGreaterEqual(d["gap"], 10 + (1 if d["name"] == "one" else 2) * d["line"], d)


if __name__ == "__main__":
    unittest.main()
