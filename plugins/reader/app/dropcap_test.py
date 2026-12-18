#!/usr/bin/env python3
"""The drop cap beside a short first paragraph (#5410): the paragraph after runs on around the cap (Flow.capFlow), or,
when it isn't a paragraph, the cap's paragraph is padded to the cap's height so it starts under it; Paginate.js starts
the cap's paragraph only where the cap fits (keep) and keeps the lines beside the cap in its column (stay).

The cap itself is set as in print (#5436): its capital from the first line's capitals down to the third line's
baseline, its ink at the column's edge (a round or slanted letter hanging a little past it) and a steady gap to the
text. DropCap.qml and BlockText.qml are drawn offscreen in a copy of the app and their pixels read back.

Flow.js and Paginate.js are QML's JavaScript, so they run in Quickshell (offscreen) and their answers are read back."""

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
import "%s" as Flow
import "%s" as Pager
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const p = h => ({ t: "p", h: h || "text" })
            const flows = {
                twoLines: Flow.capFlow([p(), p(), p()], 0, 2),
                oneLine: Flow.capFlow([p(), p()], 0, 1),
                threeLines: Flow.capFlow([p(), p()], 0, 3),
                heading: Flow.capFlow([p(), { t: "h", h: "x" }], 0, 2),
                picture: Flow.capFlow([p(), { t: "img" }, p()], 0, 2),
                quote: Flow.capFlow([p(), { t: "q", h: "x" }], 0, 1),
                last: Flow.capFlow([p()], 0, 1),
                afterPicture: Flow.capFlow([{ t: "img" }, p(), p()], 1, 2),
                noCap: Flow.capFlow([p(), p()], -1, 1),
                capLines: Flow.CAP_LINES
            }
            const s = (lines, more) => Object.assign({ split: true, lines: lines, lineH: 10, before: 0 }, more || {})
            // Columns of ten lines, two to a page: a paragraph of 8 lines, then the cap's of 2
            const keep = Pager.paginate([s(8), s(2, { keep: 3 })], 2, 100, 100, 10)
            // A paragraph of 7, the cap's of 2 (3 lines free), then one beside the cap: its 1 line left stays there
            const stay = Pager.paginate([s(7), s(2, { keep: 3 }), s(5, { stay: 1 })], 2, 100, 100, 10)
            console.warn("RESULT " + JSON.stringify({ flows: flows, keep: keep, stay: stay }))
            Qt.quit()
        }
    }
}
"""


def where(pages, b):
    """(page, column, start, n, y) of each piece of block b."""
    return [(p, c, x["start"], x["n"], x["y"]) for p, page in enumerate(pages)
            for c, col in enumerate(page["cols"]) for x in col if x["b"] == b]


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class DropCap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % ((HERE / "Flow.js").as_uri(), (HERE / "Paginate.js").as_uri()))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("Flow.js and Paginate.js didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def test_the_next_paragraph_goes_beside_the_cap(self):
        f = self.out["flows"]
        self.assertEqual(f["capLines"], 3)
        self.assertEqual(f["twoLines"], {"pad": 0, "wrap": 1, "lines": 1})
        self.assertEqual(f["oneLine"], {"pad": 0, "wrap": 1, "lines": 2})

    def test_a_long_enough_paragraph_needs_nothing(self):
        f = self.out["flows"]
        self.assertEqual(f["threeLines"], {"pad": 0, "wrap": -1, "lines": 0})
        self.assertEqual(f["noCap"], {"pad": 0, "wrap": -1, "lines": 0})

    def test_anything_else_starts_under_the_cap(self):
        f = self.out["flows"]
        for name in ("heading", "picture", "quote", "last"):
            self.assertEqual(f[name], {"pad": 3, "wrap": -1, "lines": 0}, name)

    def test_the_cap_after_a_picture(self):
        self.assertEqual(self.out["flows"]["afterPicture"], {"pad": 0, "wrap": 2, "lines": 1})

    def test_the_cap_starts_only_where_it_fits(self):
        # Two lines were free at the first column's foot: the cap's three would hang out of it
        self.assertEqual(where(self.out["keep"], 1), [(0, 1, 0, 2, 0)])

    def test_the_lines_beside_the_cap_stay_with_it(self):
        pages = self.out["stay"]
        self.assertEqual(where(pages, 1), [(0, 0, 0, 2, 70)])
        # Its first line at the column's foot, beside the cap, though a single line there would move on otherwise
        self.assertEqual(where(pages, 2)[0], (0, 0, 0, 1, 90))


# Each probe: a paragraph opening with a drop cap, the cap red and the words green on black, grabbed to a PPM. The
# words have only flat-footed letters and capitals no taller than H, so their ink shows the capitals' line and the
# baselines; H is the cap that must fit exactly, A T O may overshoot as their shapes do.
PROBES = [(letter, scale, width) for letter in "HATO" for scale in (1.0, 1.38) for width in (600, 320)]
MARGIN = 40
WORDS = " ".join(["Him nim mix", "rim nix mim", "zinn Him mix"] * 12)

CAP_RUNNER = """
import QtQuick
import Quickshell
ShellRoot {
FloatingWindow {
    id: win
    implicitWidth: 700; implicitHeight: 300
    color: "black"
    property int left: %(count)d
    Repeater {
        model: %(probes)s
        Item {
            id: probe
            required property var modelData
            width: 700; height: 300
            Type { id: ty; scale: probe.modelData[1] }
            QtObject { id: cc; property color accent: "lime"; property color body: "lime"; property color text: "lime"
                       property color title: "red"; property color textSel: "blue"; property color textSelText: "white"
                       property string mono: "monospace" }
            Rectangle { anchors.fill: parent; color: "black" }
            DropCap { id: measure; visible: false; t: ty; letter: probe.modelData[0] }
            Item {
                x: %(margin)d; y: %(margin)d
                BlockText { id: words; width: probe.modelData[2]; t: ty; c: cc; dropCap: true; capWidth: measure.room
                            block: ({ t: "p", h: probe.modelData[0] + "%(words)s" }) }
                DropCap { t: ty; paragraph: words; letter: probe.modelData[0]; color: "red" }
            }
            Timer {
                running: true; interval: 800
                onTriggered: probe.grabToImage(r => {
                    r.saveToFile("%(out)s/" + probe.modelData.join("-") + ".ppm")
                    console.warn("GAP " + probe.modelData.join("-") + " " + measure.gap)
                    if (--win.left === 0) Qt.quit()
                })
            }
        }
    }
}
}
"""


def ink(path):
    """The cap's ink (left, top, right, bottom), the words' line bands beside it and where they start, from a PPM."""
    head, rest = path.read_bytes().split(b"\n", 1)
    size, rest = rest.split(b"\n", 1)
    _, px = rest.split(b"\n", 1)
    w, h = map(int, size.split())

    def red(x, y):
        i = 3 * (y * w + x)
        return px[i] > 128 and px[i + 1] < 80

    def green(x, y):
        i = 3 * (y * w + x)
        return px[i + 1] > 128 and px[i] < 80

    cap = [(x, y) for y in range(h) for x in range(w) if red(x, y)]
    left, right = min(x for x, _ in cap), max(x for x, _ in cap)
    top, bottom = min(y for _, y in cap), max(y for _, y in cap)
    bands = []
    for y in range(h):
        if any(green(x, y) for x in range(right + 1, w)):
            # An i's dot over a line of small letters is apart from them: a line's ink has gaps of a few pixels
            if bands and bands[-1][1] >= y - 6:
                bands[-1][1] = y
            else:
                bands.append([y, y])
    start = min(x for y in range(bands[0][0], bands[2][1] + 1) for x in range(right + 1, w) if green(x, y))
    return {"cap": (left, top, right, bottom), "lines": bands, "start": start}


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class CapSetting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "app"
            shutil.copytree(HERE, app, ignore=shutil.ignore_patterns("*_test.py", "__pycache__", "*.md", "wordmarks"))
            (app / "shell.qml").write_text(CAP_RUNNER % {
                "count": len(PROBES), "probes": json.dumps([list(p) for p in PROBES]), "margin": MARGIN,
                "words": WORDS, "out": tmp})
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
            log = run.stdout + run.stderr
            cls.gaps = {k: int(v) for k, v in re.findall(r"GAP (\S+) (\d+)", log)}
            if len(cls.gaps) != len(PROBES):
                raise AssertionError("the drop caps weren't drawn:\n" + log)
            cls.ink = {k: ink(Path(tmp) / (k + ".ppm")) for k in cls.gaps}

    def each(self):
        """(letter, key, ink) of every probe; key as QML joins it (1.0 is 1)."""
        return [(letter, k, self.ink[k]) for letter, scale, width in PROBES
                for k in ["%s-%s-%s" % (letter, scale if scale % 1 else int(scale), width)]]

    def test_an_H_fills_the_first_capitals_to_the_third_baseline(self):
        for letter, key, i in self.each():
            with self.subTest(key):
                if letter == "H":
                    lines = i["lines"]
                    self.assertLessEqual(abs(i["cap"][1] - lines[0][0]), 1, "its top at the first line's capitals")
                    self.assertLessEqual(abs(i["cap"][3] - lines[2][1]), 1, "its foot on the third line's baseline")

    def test_every_letter_stands_on_the_third_baseline(self):
        for letter, key, i in self.each():
            with self.subTest(key):
                lines = i["lines"]
                # O's curve dips a pixel or two under the line, as a round letter's does
                self.assertLessEqual(abs(i["cap"][3] - lines[2][1]), 2)
                # A's apex and O's curve reach the capitals' line; T's serifs rise a little past it, as the face has them
                self.assertLessEqual(i["cap"][1], lines[0][0] + 2)
                self.assertGreaterEqual(i["cap"][1], lines[0][0] - 0.06 * (lines[2][1] - lines[0][0]))

    def test_the_gap_to_the_text_is_the_same_for_every_letter(self):
        for letter, key, i in self.each():
            with self.subTest(key):
                gap = i["start"] - i["cap"][2] - 1
                self.assertLessEqual(abs(gap - self.gaps[key]), 3)

    def test_round_and_slanted_letters_hang_past_the_edge(self):
        for letter, key, i in self.each():
            with self.subTest(key):
                if letter in "AO":
                    self.assertLess(i["cap"][0], MARGIN, "its ink a little left of the text's edge")
                    self.assertGreater(i["cap"][0], MARGIN - 8)
                else:
                    self.assertLessEqual(abs(i["cap"][0] - MARGIN), 1, "its ink at the text's edge")


if __name__ == "__main__":
    unittest.main()
