#!/usr/bin/env python3
"""Where a page's blocks stand (#5097, #5100): `.github/ci/check.py --test plugins/home/edges_test.py`.
Every block type, as a card and as a row, a long slider, a row among cards and a card among rows (whose ground, plain
or picked, is the block's own rectangle) starts where the page's name does and ends where its buttons do, in a wide window and a narrow one: a row's ground (a
long slider's, a picked row's) went out past them by the rows' padding. And with sections in rows and columns (#5129) each
line of them does the same, at four widths, with nothing over anything and no column under about 280 px beside another. The whole window offscreen (drag_test's), in a
throwaway home; nothing reaches Home Assistant."""

import json
import shutil
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "lib"))
import layout  # noqa: E402
from drag_test import run_window  # noqa: E402

# One of each type in lib/blocks.py, and one Home doesn't know
KINDS = [("light", "light.a"), ("switch", "switch.b"), ("button", "scene.c"), ("slider", "number.d"), ("climate", "climate.e"),
         ("sensor", "sensor.f"), ("cover", "cover.g"), ("lock", "lock.h"), ("hologram", "hologram.i")]


def blocks(pre):
    return [{"id": "lights", "type": "lights", "look": "slider"} if pre == "c" else {"id": pre + "-lights", "type": "lights"},
            *({"id": f"{pre}-{t}", "type": t, "entity": e} for t, e in KINDS),
            {"id": pre + "-other", "type": "light", "entity": "light.a", "look": "row" if pre == "c" else "tile"},
            {"id": pre + "-long", "type": "light", "entity": "light.a", "look": "slider"}]


ROOMS = [{"id": "r", "name": "Room", "lights": [{"id": "light.a"}], "sections": [
    {"id": "s1", "title": "Cards", "view": "cards", "blocks": blocks("c")},
    {"id": "s2", "title": "Rows", "blocks": blocks("r")}]}]


def light(bid, **more):
    return {"id": bid, "type": "light", "entity": "light.a", **more}


# Three columns, one over the whole page, two stacked beside a tall one, 2:1
COLUMNS = [{"id": "c", "name": "Columns", "lights": [{"id": "light.a"}], "sections": [
    {"id": "a1", "title": "One", "row": 1, "column": 1, "view": "cards", "blocks": [light("x1"), light("x2")]},
    {"id": "a2", "row": 1, "column": 2, "view": "cards", "blocks": [light("x3")]},
    {"id": "a3", "title": "Three", "row": 1, "column": 3, "blocks": [light("x4"), light("x5")]},
    {"id": "b1", "row": 2, "column": 1, "blocks": [{"id": "x6", "type": "lights", "look": "slider"}]},
    {"id": "c1", "row": 3, "column": 1, "blocks": [light("x7")]},
    {"id": "c2", "row": 3, "column": 1, "title": "Under", "blocks": [light("x8", look="tile", width="full")]},
    {"id": "c3", "row": 3, "column": 2, "blocks": [light(f"y{i}") for i in range(5)]},
    {"id": "d1", "row": 4, "column": 1, "share": 2, "blocks": [light("z1")]},
    {"id": "d2", "row": 4, "column": 2, "title": "Narrow", "blocks": [light("z2", look="tile", width="full")]}]}]

DRIVER = r"""
    Timer { running: true; interval: 100; onTriggered: tc.go() }
    TestCase {
        id: tc; when: false; name: "edges"; parent: content.parent
        property var out: ({})
        function until(f) { for (let i = 0; i < 200 && !f(); i++) wait(30); return !!f() }
        function named(item, test) { if (test(item)) return item; for (const k of item.children) { const f = named(k, test); if (f) return f } return null }
        function go() {
            try { steps() } catch (e) { out.error = String(e) + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        // What stands out of line: "id left right" against the page's name and its buttons' right end
        function check() {
            const head = named(page, i => i.indent !== undefined && i.title === page.room.name)
            const at = head.mapToItem(null, 0, 0), left = Math.round(at.x + head.indent), right = Math.round(at.x + head.width - head.indent)
            const wrong = []
            for (const s of page.room.sections) {
                let most = 0
                for (const b of s.blocks) {
                    const block = page.placed[b.id]
                    const p = block.mapToItem(null, 0, 0), l = Math.round(p.x), r = Math.round(p.x + block.width)
                    most = Math.max(most, r)
                    // A card may end short of the line (its width is rounded down), never past it; a row ends at it
                    const full = !block.card
                    if (l < left || r > right || full && (l !== left || r < right - 1)) wrong.push(b.id + " " + l + " " + r)
                }
                if (right - most > 4) wrong.push(s.id + " ends at " + most)
            }
            return [left, right].join(" ") + (wrong.length ? ": " + wrong.join(", ") : "")
        }
        // The columns on each line of the page, and what is wrong with them
        function lines() {
            const head = named(page, i => i.indent !== undefined && i.title === page.room.name), at = head.mapToItem(null, 0, 0)
            const left = Math.round(at.x + head.indent), right = Math.round(at.x + head.width - head.indent), wrong = [], boxes = [], on = []
            page.sections.forEach((s, i) => {
                const slot = page.slots[i], l = on[slot.line] = on[slot.line] || { from: Infinity, to: 0, columns: {} }
                const v = page.placed["s:" + s.id], box = { id: s.id, x: v.mapToItem(null, 0, 0).x, y: v.mapToItem(null, 0, 0).y, w: v.width, h: v.height }
                for (const b of boxes) if (box.x < b.x + b.w && b.x < box.x + box.w && box.y < b.y + b.h && b.y < box.y + box.h) wrong.push(b.id + " and " + s.id + " overlap")
                boxes.push(box)
                l.columns[slot.column] = slot.width
                for (const b of s.blocks) {
                    const o = page.placed[b.id], x = Math.round(o.mapToItem(null, 0, 0).x)
                    l.from = Math.min(l.from, x); l.to = Math.max(l.to, x + Math.round(o.width))
                }
            })
            on.forEach((l, n) => {
                const widths = Object.values(l.columns)
                if (l.from !== left || Math.abs(l.to - right) > 1) wrong.push("line " + n + " is " + l.from + "–" + l.to + ", not " + left + "–" + right)
                if (widths.length > 1 && Math.min(...widths) < 270) wrong.push("line " + n + " has a column of " + Math.min(...widths))
            })
            return { wrong: wrong, columns: on.map(l => Object.keys(l.columns).length).join(" ") }
        }
        function steps() {
            until(() => store.loaded && page.places.length)
            win.inPage = true
            wait(300)
            if (page.room.id === "c") out.lines = lines()
            else out.edges = check()
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Edges(unittest.TestCase):
    def test_in_line(self):
        layout.save(json.loads(json.dumps(ROOMS)))
        for width in (1400, 560):
            got, log = run_window(DRIVER, width)
            self.assertTrue(got, log[-4000:])
            self.assertNotIn("error", got, got.get("error"))
            left, right = map(int, got["edges"].split(":")[0].split())
            self.assertGreater(right - left, width - 400 if width > 900 else width - 100, f"not {width} px wide: {got['edges']}")
            self.assertNotIn(":", got["edges"], f"{width} px: {got['edges']} (the name's left and right; a block's that stands out)")

    def test_columns(self):
        layout.save(json.loads(json.dumps(COLUMNS)))
        for width, columns in ((1800, "3 1 2 2"), (1400, "3 1 2 2"), (720, "1 1 1 1 1 1 1 1"), (420, "1 1 1 1 1 1 1 1")):
            got, log = run_window(DRIVER, width)
            self.assertTrue(got, log[-4000:])
            self.assertNotIn("error", got, got.get("error"))
            self.assertEqual(got["lines"], {"wrong": [], "columns": columns}, f"{width} px")


if __name__ == "__main__":
    unittest.main()
