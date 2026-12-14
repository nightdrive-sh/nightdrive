#!/usr/bin/env python3
"""Where a page's blocks stand (#5097, #5100): `.github/ci/check.py --test plugins/home/edges_test.py`.
Every block type, as a card and as a row, a long slider, a row among cards and a card among rows (whose ground, plain
or picked, is the block's own rectangle) starts where the page's name does and ends where its buttons do, in a wide window and a narrow one: a row's ground (a
long slider's, a picked row's) went out past them by the rows' padding. The whole window offscreen (drag_test's), in a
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
        function steps() {
            until(() => store.loaded && page.places.length)
            win.inPage = true
            wait(300)
            out.edges = check()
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


if __name__ == "__main__":
    unittest.main()
