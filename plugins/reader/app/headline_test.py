#!/usr/bin/env python3
"""The lines of a headline (#6109): as far apart whatever is in it. A sign the headline's font lacks (↦, an emoji)
comes from another font with taller lines, and Text's lineHeight, a share of the natural height, took them for every
line. Headline.qml (the front page's cards, a book's cover) and HeroText.qml (an article's and a chapter's opening) are
drawn offscreen in a copy of the app, and the baselines read from the pixels: every line starts with an H, so the rows
with ink in the first columns are its stems."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIZE = 40
SIGNS = ("a", "\u21a6", "\U0001f389")

RUNNER = """
pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
ShellRoot {
FloatingWindow {
    id: win
    implicitWidth: 1500; implicitHeight: 800
    Type { id: ty }
    QtObject { id: cc; property color textSel: "blue"; property color textSelText: "white" }
    readonly property var titles: %(titles)s
    Item {
        id: box
        width: 1500; height: 800
        Rectangle { anchors.fill: parent; color: "black" }
        Repeater {
            id: cards
            model: win.titles
            Headline { required property string modelData; required property int index
                       x: 10 + index * 240; y: 20; width: 230; size: %(size)d; room: 700; ratio: 1.12
                       family: ty.display; text: modelData }
        }
        Repeater {
            id: heroes
            model: win.titles
            HeroText { required property string modelData; required property int index
                       x: 750 + index * 240; y: 20; width: 230; c: cc; color: "white"; lineHeight: 1.12
                       font.family: ty.display; font.weight: Font.Medium; font.pixelSize: %(size)d; full: modelData }
        }
        // Fitted: many words in a low room, one word wider than the line, and more than the smallest type can show
        Headline { id: many; y: 400; width: 230; size: 40; minSize: 15; room: 120; family: ty.display
                   text: "Hills and harbours of the quiet northern coast in the long winter" }
        Headline { id: word; y: 550; width: 230; size: 40; minSize: 15; room: 120; family: ty.display
                   text: "Suihkuturbiinimekaanikko" }
        Headline { id: over; y: 700; width: 100; size: 40; minSize: 15; room: 40; family: ty.display
                   text: "Hills and harbours of the quiet northern coast in the long winter" }
        Headline { id: rtl; y: 400; x: 300; width: 230; size: 20; room: 200; family: ty.display
                   text: "\u05db\u05d5\u05ea\u05e8\u05ea \u05e2\u05d1\u05e8\u05d9\u05ea" }
    }
    Timer {
        running: true; interval: 900
        onTriggered: box.grabToImage(r => {
            r.saveToFile("%(out)s/shot.ppm")
            const of = h => ({ size: h.fitted, lines: h.lines, height: h.contentHeight, room: h.room })
            console.warn("FACTS " + JSON.stringify({ many: of(many), word: of(word), over: of(over),
                sides: [rtl.align === Text.AlignRight, many.align === Text.AlignLeft],
                heroes: [0, 1, 2].map(i => heroes.itemAt(i).height), cards: [0, 1, 2].map(i => cards.itemAt(i).height) }))
            Qt.quit()
        })
    }
}
}
"""


def baselines(path, x):
    """The last row of each run of ink in the columns of the lines' first stem."""
    head, rest = path.read_bytes().split(b"\n", 1)
    size, rest = rest.split(b"\n", 1)
    _, px = rest.split(b"\n", 1)
    w = int(size.split()[0])
    ink = [y for y in range(380) if any(px[3 * (w * y + i)] > 150 for i in range(x, x + 12))]
    return [y for y in ink if y + 1 not in ink]


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class HeadlineLines(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "app"
            shutil.copytree(HERE, app, ignore=shutil.ignore_patterns("*_test.py", "__pycache__", "*.md", "wordmarks"))
            titles = [f"Hxgå {s} Hillside Harbours Hxgå" for s in SIGNS]
            (app / "shell.qml").write_text(RUNNER % {"titles": json.dumps(titles), "size": SIZE, "out": tmp})
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
            log = run.stdout + run.stderr
            found = re.search(r"FACTS (\{.*\})", log)
            if not found:
                raise AssertionError("the headlines weren't drawn:\n" + log)
            cls.facts = json.loads(found.group(1))
            shot = Path(tmp) / "shot.ppm"
            cls.cards = [baselines(shot, 10 + i * 240) for i in range(len(SIGNS))]
            cls.heroes = [baselines(shot, 750 + i * 240) for i in range(len(SIGNS))]

    def test_lines_are_1_12_apart_whatever_sign_is_in_them(self):
        for lines in self.cards + self.heroes:
            self.assertGreaterEqual(len(lines), 3, lines)
            for a, b in zip(lines, lines[1:]):
                self.assertAlmostEqual(b - a, 1.12 * SIZE, delta=1.01, msg=(self.cards, self.heroes))

    def test_the_first_line_stands_where_it_would_without_the_sign(self):
        for lines in self.cards + self.heroes:
            self.assertAlmostEqual(lines[0], self.cards[0][0], delta=1, msg=(self.cards, self.heroes))

    def test_the_sign_takes_no_height(self):
        for kind in ("cards", "heroes"):
            self.assertEqual(len({round(h) for h in self.facts[kind]}), 1, self.facts)

    def test_a_long_one_is_set_smaller_until_it_fits(self):
        many = self.facts["many"]
        self.assertTrue(15 < many["size"] < 40, many)
        self.assertLessEqual(many["height"], many["room"], many)
        self.assertEqual(" ".join(many["lines"]), "Hills and harbours of the quiet northern coast in the long winter")

    def test_a_word_wider_than_the_line_is_set_smaller_not_broken(self):
        self.assertEqual(len(self.facts["word"]["lines"]), 1, self.facts["word"])
        self.assertLess(self.facts["word"]["size"], 40)

    def test_past_the_smallest_the_rest_goes_on_the_last_line(self):
        over = self.facts["over"]
        self.assertEqual((over["size"], len(over["lines"])), (15, 2), over)
        self.assertTrue(over["lines"][-1].endswith("long winter"), over)       # elided there

    def test_a_right_to_left_headline_stands_at_the_right(self):
        self.assertEqual(self.facts["sides"], [True, True])


if __name__ == "__main__":
    unittest.main()
