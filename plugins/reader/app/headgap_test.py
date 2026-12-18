#!/usr/bin/env python3
"""The space under a heading (#5438): some 30 px at the usual text size between a heading's ink and the next line's
(10 less than it had), scaling with the text, clearly less than the space above it, and the text after it on the
body's line grid.

A paragraph, a heading and a paragraph are placed as the pages place them (Flow.js, Paginate.js, the drop
ArticlePage.qml gives a heading), drawn offscreen with BlockText.qml in a copy of the app, and their pixels read back:
the paragraphs green, the heading red. Its words have descenders and the paragraphs' ascenders, so the gaps are
between the inks as the reader sees them."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCALES = (1.0, 1.38)
WIDTH = 600
HEADING = "Popular gypsy stories"
WORDS = "Holk the black fields hold"

RUNNER = """
pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import "Flow.js" as Flow
import "Paginate.js" as Pager
ShellRoot {
FloatingWindow {
    id: win
    implicitWidth: %(width)d; implicitHeight: 400
    color: "black"
    property int left: %(count)d
    Repeater {
        model: %(scales)s
        Item {
            id: probe
            required property var modelData
            width: %(width)d; height: 400
            Type { id: ty; scale: probe.modelData }
            QtObject { id: cc; property color accent: "lime"; property color body: "lime"; property color text: "lime"
                       property color title: "red"; property color textSel: "blue"; property color textSelText: "white"
                       property string mono: "monospace" }
            readonly property int unit: ty.bodyLine
            readonly property var blocks: [{ t: "p", h: "%(words)s" }, { t: "h", h: "%(heading)s" }, { t: "p", h: "%(words)s" }]
            // As Pages.qml builds its spec, one line each
            readonly property var pieces: {
                const spec = [{ split: true, lines: 1, lineH: unit, before: Flow.before(blocks, 0, unit) },
                              { split: false, lines: 1, height: Flow.headH(ty.subLine, unit), before: Flow.before(blocks, 1, unit), keepNext: true },
                              { split: true, lines: 1, lineH: unit, before: Flow.before(blocks, 2, unit) }]
                return Pager.paginate(spec, 1, 20 * unit, 20 * unit, unit)[0].cols[0]
            }
            Rectangle { anchors.fill: parent; color: "black" }
            Repeater {
                model: probe.pieces
                Item {
                    id: piece
                    required property var modelData
                    readonly property var block: probe.blocks[modelData.b]
                    // ArticlePage.qml's drop
                    y: 20 + modelData.y + (block.t === "h" ? Flow.headDrop(probe.unit) : 0)
                    BlockText { width: %(width)d; t: ty; c: cc; block: piece.block }
                }
            }
            Timer {
                running: true; interval: 800
                onTriggered: probe.grabToImage(r => {
                    r.saveToFile("%(out)s/" + probe.modelData + ".ppm")
                    const h = { t: "h", h: "x" }, k = t => ({ t: t, h: "x" })
                    console.warn("BEFORE " + JSON.stringify(["li", "q", "pre", "p", "h"].map(t => Flow.before([k("p"), h, k(t)], 2, 30))
                                 .concat([Flow.before([k("p"), k("li")], 1, 30), Flow.before([k("p"), k("h")], 1, 30)])))
                    console.warn("PIECES " + probe.modelData + " " + probe.unit + " " + JSON.stringify(probe.pieces))
                    if (--win.left === 0) Qt.quit()
                })
            }
        }
    }
}
}
"""


def bands(path):
    """Each run of rows with ink, top to bottom: (top, bottom, colour)."""
    head, rest = path.read_bytes().split(b"\n", 1)
    size, rest = rest.split(b"\n", 1)
    _, px = rest.split(b"\n", 1)
    w, h = map(int, size.split())
    out = []
    for y in range(h):
        row = px[3 * w * y:3 * w * (y + 1)]
        red = any(row[i] > 128 and row[i + 1] < 80 for i in range(0, len(row), 3))
        green = any(row[i + 1] > 128 and row[i] < 80 for i in range(0, len(row), 3))
        colour = "red" if red else "green" if green else None
        if colour is None:
            continue
        if out and out[-1][2] == colour and out[-1][1] >= y - 4:
            out[-1][1] = y
        else:
            out.append([y, y, colour])
    return out


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class HeadingGap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "app"
            shutil.copytree(HERE, app, ignore=shutil.ignore_patterns("*_test.py", "__pycache__", "*.md", "wordmarks"))
            (app / "shell.qml").write_text(RUNNER % {
                "count": len(SCALES), "scales": json.dumps(list(SCALES)), "width": WIDTH,
                "words": WORDS, "heading": HEADING, "out": tmp})
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
            log = run.stdout + run.stderr
            found = re.findall(r"PIECES (\S+) (\d+) (\[.*\])", log)
            if len(found) != len(SCALES):
                raise AssertionError("the blocks weren't drawn:\n" + log)
            cls.before = json.loads(re.search(r"BEFORE (\[.*\])", log).group(1))
            cls.probes = {float(s): {"unit": int(u), "pieces": json.loads(p),
                                     "bands": bands(Path(tmp) / (s + ".ppm"))} for s, u, p in found}

    def gaps(self, scale):
        b = self.probes[scale]["bands"]
        self.assertEqual([x[2] for x in b], ["green", "red", "green"], b)
        return b[1][0] - b[0][1] - 1, b[2][0] - b[1][1] - 1

    def test_some_30_px_under_a_heading_scaled_with_the_text(self):
        for scale in SCALES:
            _, below = self.gaps(scale)
            self.assertGreaterEqual(below, 27 * scale, scale)
            self.assertLessEqual(below, 33 * scale, scale)

    def test_more_above_it_than_under_it(self):
        for scale in SCALES:
            above, below = self.gaps(scale)
            self.assertGreaterEqual(above, 1.3 * below, (scale, above, below))

    def test_the_text_after_it_stays_on_the_line_grid(self):
        for scale in SCALES:
            p = self.probes[scale]
            self.assertEqual(p["pieces"][2]["y"] % p["unit"], 0, p)

    def test_what_a_heading_opens_follows_it_without_a_line_more(self):
        # A list, quote, code or paragraph right under a heading; a heading under a heading keeps its line
        self.assertEqual(self.before[:5], [0, 0, 0, 0, 30])
        # Elsewhere a list and a heading still have a line before them
        self.assertEqual(self.before[5:], [30, 30])


if __name__ == "__main__":
    unittest.main()
