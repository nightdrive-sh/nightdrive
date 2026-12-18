#!/usr/bin/env python3
"""The front page's keys (FrontLayout.js, #5400): an arrow goes to the story that is that way on the page, by the
slots' places and not their order, every story of every template is reached with the arrows alone, and the page's
edge is where → goes on to the next page (← to the one before), coming in at the slot of the same rows.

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
            console.warn("RESULT " + JSON.stringify({ wide: dump(Layout.WIDE), narrow: dump(Layout.NARROW),
                                                      pages: pages, slotOf: Layout.slotOf(pages[0].slots, pages[0].slots[1].story) }))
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

    def test_a_story_not_on_the_page(self):
        for name, _, tpl in self.templates():
            self.assertEqual(tpl["none"], -1, name)

    def test_real_pages_hold_every_story_once(self):
        stories = [s["story"] for p in self.out["pages"] for s in p["slots"]]
        self.assertEqual(sorted(stories), list(range(12)))
        self.assertEqual(self.out["slotOf"]["story"], self.out["pages"][0]["slots"][1]["story"])


if __name__ == "__main__":
    unittest.main()
