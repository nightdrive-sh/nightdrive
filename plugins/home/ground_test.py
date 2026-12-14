#!/usr/bin/env python3
"""The rows' ground on a page with tiles (#5126): `.github/ci/check.py --test plugins/home/ground_test.py`.
Two pages had a row of the same name over their cards, one with a ground and one without: a section saw only its own
tiles. Every row of a page with a tile anywhere has the cards' ground and gap, an opened group of lights too, each time
its page is shown; a page of rows alone stays a plain list. The whole window offscreen (drag_test's), in a throwaway
home; nothing reaches Home Assistant."""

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


def light(bid, **more):
    return {"id": bid, "type": "light", "entity": "light.a", **more}


def page(rid, *sections):
    return {"id": rid, "name": rid, "lights": [{"id": "light.a"}],
            "sections": [{"id": rid + str(i), **s} for i, s in enumerate(sections)]}


ROOMS = [
    page("plain", {"blocks": [light("p1"), light("p2")]}, {"title": "More", "blocks": [light("p3")]}),
    page("kitchen", {"blocks": [light("k1"), {"id": "k2", "type": "lights"}]}, {"view": "cards", "blocks": [light("k3")]}),
    page("living", {"blocks": [light("l1", look="slider"), light("l2")]}, {"view": "cards", "blocks": [light("l3")]}),
    # The only tile is one by its own look, in a closed section
    page("hall", {"blocks": [light("h1"), light("h2")]}, {"title": "Shut", "closed": True, "blocks": [light("h3", look="tile")]}),
]

DRIVER = r"""
    Timer { running: true; interval: 100; onTriggered: tc.go() }
    TestCase {
        id: tc; when: false; name: "ground"; parent: content.parent
        property var out: ({})
        function until(f) { for (let i = 0; i < 200 && !f(); i++) wait(30); return !!f() }
        function go() {
            try { steps() } catch (e) { out.error = String(e) + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        // The page's rows drawn on a ground, and the gap between its first two
        function look(id) {
            win.pickRoom(id)
            win.inPage = false             // nothing picked: a highlight is a ground too
            until(() => page.roomId === id && page.sections.every(s => page.placed[Page.sectionKey(s)]))
            wait(150)
            const b = page.sections[0].blocks, all = page.sections.reduce((a, s) => a.concat(s.blocks), [])
            const y = i => page.placed[b[i].id].mapToItem(null, 0, 0).y
            return all.filter(x => page.placed[x.id] && !page.placed[x.id].card && page.faceOf({ kind: "block", key: x.id }).color.a > 0).map(x => x.id).join(" ")
                + " | " + Math.round(y(1) - y(0) - page.placed[b[0].id].height)
        }
        function steps() {
            until(() => store.loaded && page.places.length)
            out.seen = ["plain", "kitchen", "living", "kitchen", "plain", "hall", "living", "kitchen"].map(id => id + ": " + look(id))
            page.toggleOpen("k2"); wait(300)
            out.opened = page.placed.k2.part.color.a > 0
            look("plain")
            out.folded = look("kitchen")
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Ground(unittest.TestCase):
    def test_across_sections_and_pages(self):
        layout.save(json.loads(json.dumps(ROOMS)))
        got, log = run_window(DRIVER, 1400)
        self.assertTrue(got, log[-4000:])
        kitchen, plain, living = "kitchen: k1 k2 | 8", "plain:  | 2", "living: l1 l2 | 8"
        self.assertEqual(got, {"seen": [plain, kitchen, living, kitchen, plain, "hall: h1 h2 | 8", living, kitchen],
                               "opened": True, "folded": "k1 k2 | 8"}, log[-1500:])


if __name__ == "__main__":
    unittest.main()
