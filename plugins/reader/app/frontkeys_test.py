#!/usr/bin/env python3
"""The front page's keys (FrontLayout.js, #5400): an arrow goes to the story that is that way on the page, by the
slots' places and not their order, every story of every template is reached with the arrows alone, and the page's
edge is where → goes on to the next page (← to the one before), coming in at the slot of the same rows, and ↓ (↑) at
the slot of the same columns (#6102), but not while held. A bigger window
gets more columns and rows of blocks, not bigger cards (#5419): every grid is tiled whole, the lead stays its biggest,
and the keys work on those pages the same way. A low window has two rows, its stories side by side (#5583).

FrontLayout.js is QML's JavaScript, so it runs in Quickshell (offscreen) and its answers are read back here."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
DIRS = ["left", "right", "up", "down"]

RUNNER = """
import QtQuick
import Quickshell
import "%s" as Layout
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const dirs = ["left", "right", "up", "down"]
            const dump = tpls => tpls.map(tpl => {
                const slots = tpl.map((s, i) => ({ x: s[0], y: s[1], w: s[2], h: s[3], story: i }))
                const nb = slots.map(s => dirs.map(d => Layout.neighbour(slots, s.story, d)))
                const rows = [0, 1, 2].map(r => [Layout.edge(slots, "left", { y: r, h: 1 }),
                                                 Layout.edge(slots, "right", { y: r, h: 1 })])
                return { slots: slots, nb: nb, rows: rows, none: Layout.neighbour(slots, 99, "left") }
            })
            // A real run of pages: twelve stories, some with pictures, laid out four columns wide
            const stories = []
            for (let i = 0; i < 12; i++) stories.push({ title: "Story " + i, image: i %% 3 ? { w: 1200, h: 800 } : null })
            const pages = Layout.pages(stories, 4, 1.4)
            // A last page whose top row doesn't reach under the slot left
            const short = [{ x: 0, y: 0, w: 1, h: 3, story: 0 }, { x: 1, y: 0, w: 1, h: 3, story: 1 }]
            // Bigger grids: the pages of 60 stories, each page's slots with their neighbours and edges as above
            const many = []
            for (let i = 0; i < 60; i++) many.push({ title: "Story " + i, image: i %% 4 ? { w: 1200, h: i %% 5 ? 800 : 1500 } : null })
            const grids = [[4, 3], [2, 3], [4, 4], [4, 5], [4, 6], [6, 3], [6, 6], [8, 4], [2, 5], [2, 6], [2, 9], [5, 7], [2, 2], [4, 2], [6, 2]].map(g => {
                const ps = Layout.pages(many, g[0], 1.3, g[1])
                return { cols: g[0], rows: g[1], pages: ps.map(p => {
                    const slots = p.slots
                    return { slots: slots, cols: Array.from({ length: g[0] }, (_, x) => [Layout.edge(slots, "top", { x: x, w: 1 }),
                                                                                          Layout.edge(slots, "bottom", { x: x, w: 1 })]), order: Layout.order(slots), nb: slots.map(s => dirs.map(d => Layout.neighbour(slots, s.story, d))),
                             rows: Array.from({ length: g[1] }, (_, r) => [Layout.edge(slots, "left", { y: r, h: 1 }),
                                                                            Layout.edge(slots, "right", { y: r, h: 1 })]) }
                }) }
            })
            console.warn("RESULT " + JSON.stringify({ wide: dump(Layout.WIDE), narrow: dump(Layout.NARROW),
                                                      pages: pages, same: JSON.stringify(Layout.pages(stories, 4, 1.4, 3)) === JSON.stringify(pages),
                                                      nearest: Layout.edge(short, "top", { x: 3, w: 1 }), grids: grids, slotOf: Layout.slotOf(pages[0].slots, pages[0].slots[1].story) }))
            Qt.quit()
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class FrontKeys(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % (HERE / "FrontLayout.js").as_uri())
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("FrontLayout.js didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def templates(self):
        for name, cols in (("wide", 4), ("narrow", 2)):
            for t, tpl in enumerate(self.out[name]):
                yield "%s %d" % (name, t), cols, tpl

    def test_every_story_reached_from_every_other(self):
        for name, _, tpl in self.templates():
            n = len(tpl["slots"])
            for start in range(n):
                seen, todo = {start}, [start]
                while todo:
                    for nxt in tpl["nb"][todo.pop()]:
                        if nxt >= 0 and nxt not in seen:
                            seen.add(nxt)
                            todo.append(nxt)
                self.assertEqual(seen, set(range(n)), "%s: from slot %d" % (name, start))

    def test_an_arrow_goes_that_way(self):
        for name, _, tpl in self.templates():
            slots = tpl["slots"]
            for s, row in zip(slots, tpl["nb"]):
                for d, nxt in zip(DIRS, row):
                    if nxt < 0:
                        continue
                    o = slots[nxt]
                    ok = {"left": o["x"] + o["w"] <= s["x"], "right": o["x"] >= s["x"] + s["w"],
                          "up": o["y"] + o["h"] <= s["y"], "down": o["y"] >= s["y"] + s["h"]}[d]
                    self.assertTrue(ok, "%s: %s from %s went to %s" % (name, d, s, o))

    def test_only_the_edge_turns_the_page(self):
        # No story to the right exactly where the slot touches the page's right edge, and so on: there → turns it
        for name, cols, tpl in self.templates():
            for s, (left, right, up, down) in zip(tpl["slots"], tpl["nb"]):
                self.assertEqual(right < 0, s["x"] + s["w"] == cols, "%s: %s" % (name, s))
                self.assertEqual(left < 0, s["x"] == 0, "%s: %s" % (name, s))
                self.assertEqual(up < 0, s["y"] == 0, "%s: %s" % (name, s))
                self.assertEqual(down < 0, s["y"] + s["h"] == 3, "%s: %s" % (name, s))

    def test_from_a_lead_to_the_top_of_what_is_beside_it(self):
        lead_left = self.out["wide"][0]
        self.assertEqual(lead_left["nb"][0][1], 1)       # → from the lead: the wide story at its top right
        self.assertEqual(lead_left["nb"][1][3], 2)       # ↓ from that: the column under its left half
        self.assertEqual(lead_left["nb"][3][0], 2)       # ← from the right column: the one beside it
        self.assertEqual(lead_left["nb"][2][0], 0)       # and on to the lead

    def test_coming_in_at_the_same_rows(self):
        for name, cols, tpl in self.templates():
            slots = tpl["slots"]
            for r, (left, right) in enumerate(tpl["rows"]):
                a, b = slots[left], slots[right]
                self.assertEqual(a["x"], 0, name)
                self.assertEqual(b["x"] + b["w"], cols, name)
                self.assertTrue(a["y"] <= r < a["y"] + a["h"], "%s: row %d came in at %s" % (name, r, a))
                self.assertTrue(b["y"] <= r < b["y"] + b["h"], "%s: row %d came in at %s" % (name, r, b))

    def test_coming_in_at_the_same_columns(self):
        for name, cols, rows, p, last in self.grid_pages():
            if last:
                continue
            by = {s["story"]: s for s in p["slots"]}
            for x, (top, bottom) in enumerate(p["cols"][:cols]):
                a, b = by[top], by[bottom]
                self.assertEqual((a["y"], b["y"] + b["h"]), (0, rows), name)
                for s in (a, b):
                    self.assertTrue(s["x"] <= x < s["x"] + s["w"], "%s: column %d came in at %s" % (name, x, s))
        self.assertEqual(self.out["nearest"], 1, "nothing under it: the nearest")

    def test_a_story_not_on_the_page(self):
        for name, _, tpl in self.templates():
            self.assertEqual(tpl["none"], -1, name)

    def test_real_pages_hold_every_story_once(self):
        stories = [s["story"] for p in self.out["pages"] for s in p["slots"]]
        self.assertEqual(sorted(stories), list(range(12)))
        self.assertEqual(self.out["slotOf"]["story"], self.out["pages"][0]["slots"][1]["story"])


    def test_three_rows_as_before(self):
        self.assertTrue(self.out["same"])

    def grid_pages(self):
        for g in self.out["grids"]:
            cols = g["cols"] - g["cols"] % 2 if g["cols"] >= 4 else 2      # an odd count is cut to even
            for n, p in enumerate(g["pages"]):
                yield "%dx%d page %d" % (g["cols"], g["rows"], n), cols, g["rows"], p, n == len(g["pages"]) - 1

    def test_bigger_grids_are_tiled_whole(self):
        for name, cols, rows, p, last in self.grid_pages():
            cells = {}
            for s in p["slots"]:
                self.assertTrue(s["x"] >= 0 and s["y"] >= 0 and s["x"] + s["w"] <= cols and s["y"] + s["h"] <= rows,
                                "%s: %s outside" % (name, s))
                for x in range(s["x"], s["x"] + s["w"]):
                    for y in range(s["y"], s["y"] + s["h"]):
                        self.assertNotIn((x, y), cells, "%s: %s overlaps" % (name, s))
                        cells[(x, y)] = s["story"]
            if not last:
                self.assertEqual(len(cells), cols * rows, name)

    def test_bigger_grids_hold_every_story_once(self):
        for g in self.out["grids"]:
            stories = [s["story"] for p in g["pages"] for s in p["slots"]]
            self.assertEqual(sorted(stories), list(range(60)), "%dx%d" % (g["cols"], g["rows"]))

    def test_more_room_more_stories_on_a_page(self):
        per = {(g["cols"], g["rows"]): len(g["pages"][0]["slots"]) for g in self.out["grids"]}
        self.assertLess(per[(4, 3)], per[(4, 6)])
        self.assertLess(per[(4, 3)], per[(6, 3)])
        self.assertLess(per[(4, 6)], per[(6, 6)])

    def test_the_lead_stays_the_biggest(self):
        for name, cols, rows, p, last in self.grid_pages():
            if last:
                continue
            area = [s["w"] * s["h"] for s in p["slots"]]
            self.assertEqual(area[0], max(area), name)
            if cols >= 4 and rows >= 3:         # a narrow page's lead may be a row across it, as before
                self.assertGreaterEqual(area[0], 4, name)

    def test_a_low_window_has_stories_side_by_side(self):
        # Two rows (#5583): every story a column two rows high, two to a block, no row across a block
        for name, cols, rows, p, last in self.grid_pages():
            if rows != 2:
                continue
            for s in p["slots"]:
                self.assertEqual((s["w"], s["h"], s["y"]), (1, 2, 0), "%s: %s" % (name, s))
            if not last:
                self.assertEqual(len(p["slots"]), cols, name)

    def test_keys_on_bigger_grids(self):
        for name, cols, rows, p, last in self.grid_pages():
            slots = p["slots"]
            n = len(slots)
            for start in range(n):
                seen, todo = {start}, [start]
                while todo:
                    for nxt in p["nb"][todo.pop()]:
                        if nxt >= 0:
                            i = next(k for k, s in enumerate(slots) if s["story"] == nxt)
                            if i not in seen:
                                seen.add(i)
                                todo.append(i)
                self.assertEqual(seen, set(range(n)), "%s: from slot %d" % (name, start))
            if last:
                continue
            for s, (left, right, up, down) in zip(slots, p["nb"]):
                self.assertEqual(right < 0, s["x"] + s["w"] == cols, "%s: %s" % (name, s))
                self.assertEqual(left < 0, s["x"] == 0, "%s: %s" % (name, s))
                self.assertEqual(up < 0, s["y"] == 0, "%s: %s" % (name, s))
                self.assertEqual(down < 0, s["y"] + s["h"] == rows, "%s: %s" % (name, s))
            by = {s["story"]: s for s in slots}
            for r, (left, right) in enumerate(p["rows"]):
                a, b = by[left], by[right]
                self.assertEqual(a["x"], 0, name)
                self.assertEqual(b["x"] + b["w"], cols, name)
                self.assertTrue(a["y"] <= r < a["y"] + a["h"], "%s: row %d came in at %s" % (name, r, a))
                self.assertTrue(b["y"] <= r < b["y"] + b["h"], "%s: row %d came in at %s" % (name, r, b))

    def test_tab_reads_block_by_block(self):
        # The lead's block first, then those beside it, then the bands under it: no jumping back up from a band
        for name, cols, rows, p, last in self.grid_pages():
            by = {s["story"]: s for s in p["slots"]}
            order = p["order"]
            self.assertEqual(sorted(order), sorted(by), name)
            blocks = [by[s]["block"] for s in order]
            self.assertEqual(blocks, sorted(blocks), name)
            ys = [by[s]["y"] for s in order]
            top = [i for i, s in enumerate(order) if by[s]["y"] < 3]
            self.assertEqual(top, list(range(len(top))), "%s: %s" % (name, ys))


if __name__ == "__main__":
    unittest.main()
