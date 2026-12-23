#!/usr/bin/env python3
"""How the bottom bar's chips share its width (SessionsFit.js, under Node), #5836: with 24 lone sessions the row went on
under Ask Claude and past the screen's edge. However many there are, what shows must fit in the room."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

FIT = Path(__file__).resolve().parent / "SessionsFit.js"
NODE = shutil.which("node")
RUN = """
const fs = require("fs")
const src = fs.readFileSync(process.argv[1], "utf8").replace(".pragma library", "")
const F = new Function(src + "; return { fit }")()
const cases = JSON.parse(fs.readFileSync(0, "utf8"))
console.log(JSON.stringify(cases.map(c => {
    let asked = 0
    const r = F.fit(c.items, c.own, c.room, i => { asked++; return c.keep[i] || 0 }, c.m)
    return Object.assign(r, { asked })
})))
"""
# SessionsBar.qml's measures, and its room at 1512 px with + and Ask Claude's icon
M = {"gap": 2, "dot": 29, "dotTight": 12, "minChip": 34, "textMin": 72, "timeW": 45, "more": 38}
ROOM = 1420


def lone(n, width=150):
    """n sessions of their own, a dot between each"""
    items, own = [], []
    for i in range(n):
        if i:
            items.append({"kind": "dot"})
            own.append(0)
        items.append({"kind": "chip", "lead": False})
        own.append(width)
    return items, own


def case(items, own, room=ROOM, keep=None):
    return {"items": items, "own": own, "room": room, "keep": keep or {}, "m": M}


def used(r):
    shown = sum(w + M["gap"] for w, h in zip(r["widths"], r["hidden"]) if not h)
    return shown + (M["more"] + M["gap"] if r["more"] else 0)


@unittest.skipUnless(NODE, "needs node")
class Fit(unittest.TestCase):
    def fit(self, *cases):
        p = subprocess.run([NODE, "-e", RUN, str(FIT)], input=json.dumps(cases), capture_output=True, text=True,
                           timeout=30, check=True)
        return json.loads(p.stdout)

    def test_all_fit_at_their_own_width(self):
        r, = self.fit(case(*lone(4)))
        self.assertEqual(r["widths"], [150, 29, 150, 29, 150, 29, 150])
        self.assertTrue(r["times"][0])
        self.assertEqual((r["more"], any(r["icons"]), any(r["hidden"]), r["asked"]), (0, False, False, 0))

    def test_shared_before_the_dots_draw_in(self):
        r, = self.fit(case(*lone(10)))
        self.assertEqual(r["widths"][1], M["dot"])
        self.assertTrue(M["textMin"] <= r["widths"][0] < 150)

    def test_short_names_that_fit_once_the_dots_draw_in_keep_their_width(self):
        r, = self.fit(case(*lone(20, width=55)))
        self.assertEqual((r["widths"][0], r["widths"][1], any(r["icons"])), (55, M["dotTight"], False))
        self.assertLessEqual(used(r), ROOM)

    def test_24_lone_sessions_fit_as_icons(self):
        r, = self.fit(case(*lone(24)))
        self.assertEqual((r["more"], r["widths"][1]), (0, M["dotTight"]))
        self.assertTrue(r["icons"][0])
        self.assertLessEqual(used(r), ROOM)

    def test_never_wider_than_the_room(self):
        cases = []
        for room in (300, 700, ROOM):
            for n in range(1, 70):
                items, own = lone(n)
                for i in range(0, len(items), 6):   # every third a lead
                    items[i]["lead"], own[i] = True, 180
                cases += [case(*lone(n), room=room), case(items, own, room=room)]
        for c, r in zip(cases, self.fit(*cases)):
            self.assertLessEqual(used(r), c["room"], (len(c["items"]), c["room"]))
            chips = [i for i, it in enumerate(c["items"]) if it["kind"] == "chip"]
            self.assertEqual(r["more"], sum(r["hidden"][i] for i in chips))

    def test_the_last_go_first_but_one_that_asks_stays(self):
        items, own = lone(50)
        asks, wants = 98, 96   # the last two chips
        r, = self.fit(case(items, own, keep={asks: 2, wants: 1}))
        self.assertGreater(r["more"], 0)
        self.assertFalse(r["hidden"][0] or r["hidden"][asks] or r["hidden"][wants])
        self.assertTrue(r["hidden"][94])

    def test_what_shows_has_one_dot_between_each(self):
        items, own = lone(50)
        r, = self.fit(case(items, own, keep={98: 2}))
        kinds = [it["kind"] for it, h in zip(items, r["hidden"]) if not h]
        self.assertEqual(kinds, (["chip", "dot"] * len(kinds))[:len(kinds)])
        self.assertEqual(kinds[-1], "chip")

    def test_leads_names_shorten_before_a_session_is_hidden(self):
        items = [{"kind": "chip", "lead": True}] * 3 + [{"kind": "chip", "lead": False}] * 30
        r, = self.fit(case(items, [180] * 3 + [150] * 30))
        self.assertEqual(r["more"], 0)
        self.assertTrue(M["textMin"] <= r["widths"][0] < 180)
        self.assertFalse(r["icons"][0])


if __name__ == "__main__":
    unittest.main()
