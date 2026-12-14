#!/usr/bin/env python3
"""A page's sections in rows and columns (#5129): `.github/ci/check.py --test plugins/home/rows_test.py`.
- rows.py: what the numbers mean (gaps, none, out of range), a section put beside another, what is written for it.
- Rows.js, which the window has: the same page from the same numbers, on many made-up pages, and where the sections
  stand in a width; what it says is no move is none in rows.py too, and each key's step is one.
- The edits (`nighthome section put`, `add`, `share`) on a page, with one undo each.
The settings live in a throwaway home."""

import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "lib"))
import edits  # noqa: E402
import history  # noqa: E402
import layout  # noqa: E402
import rows  # noqa: E402
import shown  # noqa: E402


def sec(sid, row=None, column=None, share=None, **more):
    return {"id": sid, **{k: v for k, v in (("row", row), ("column", column), ("share", share)) if v is not None}, **more}


def said(secs):
    """The page in a line: "a | b/c, d": a beside b over c, and d under them"""
    return ", ".join(" | ".join("/".join(c) for c in rows.ids(row)) for row in rows.shape(secs))


ABCD = [sec("a", 1, 1), sec("b", 1, 2), sec("c", 1, 2), sec("d", 2, 1)]           # a | b/c, d


class Shape(unittest.TestCase):
    def test_what_the_numbers_mean(self):
        for name, secs, want in (
                ("none: one column", [sec("a"), sec("b")], "a, b"),
                ("rows and columns", ABCD, "a | b/c, d"),
                ("only their order means something", [sec("a", 9, 4), sec("b", 9, 1), sec("c", 2, 7)], "c, b | a"),
                ("without a row: after the one before it", [sec("a", 2, 1), sec("x"), sec("b", 1, 1), sec("c", 2, 2)], "b, a | c, x"),
                ("first without a row", [sec("x"), sec("a", -3, 1)], "x, a"),
                ("one column is a row for each", [sec("a", 1, 2), sec("b", 1, 2)], "a, b"),
                ("no column: the first", [sec("a", 1), sec("b", 1, 2)], "a | b"),
                ("more columns than fit: the last takes them", [sec(x, 1, i) for i, x in enumerate("abcdefgh")], "a | b | c | d | e | f/g/h"),
                ("no number", [sec("a", "top", 1), sec("b", True, 1), sec("c", 1.5, 1), sec("d", 2.0, 1), sec("e", 2, 2)], "a, b, c, d | e")):
            with self.subTest(name):
                self.assertEqual(said(secs), want)
                self.assertEqual(said(rows.flat(rows.shape(secs))), want)           # the list in its order says the same

    def test_shares(self):
        self.assertEqual([rows.share_of([sec("a", 1, 1, s)]) for s in (None, 2, 9, 0, -1, "x")], [1, 2, 4, 1, 1, 1])
        self.assertEqual(rows.share_of([sec("a"), sec("b", share=3)]), 3)

    def test_put(self):
        for sid, side, target, want in (
                ("a", "under", "b", "b/a/c, d"), ("a", "over", "b", "a/b/c, d"), ("d", "left", "a", "d | a | b/c"),
                ("d", "right", "a", "a | d | b/c"), ("c", "above", "c", "c, a | b, d"), ("c", "right", "c", "a | b | c, d"),
                ("c", "left", "b", "a | c | b, d"), ("d", "above", "a", "d, a | b/c"), ("b", "below", "a", "a | c, b, d"),
                ("a", "under", "d", "b/c, d, a"), ("a", "left", "a", "a | b/c, d"), ("d", "below", "a", "a | b/c, d")):
            with self.subTest(f"{sid} {side} {target}"):
                got = rows.put([dict(s) for s in ABCD], sid, side, target)
                # A row left with one column is a row for each of its sections
                self.assertEqual(said(got), want.replace("b/a/c, d", "b, a, c, d").replace("a/b/c, d", "a, b, c, d").replace("b/c, d, a", "b, c, d, a"))
                self.assertEqual(sorted(s["id"] for s in got), list("abcd"))

    def test_back_in_one_column_it_says_nothing(self):
        got = rows.put([sec("a", 1, 1, 2), sec("b", 1, 2)], "b", "below", "a")
        self.assertEqual(got, [sec("a"), sec("b")])

    def test_a_full_row(self):
        six = [sec(x, 1, i + 1) for i, x in enumerate("abcdef")]
        self.assertIsNone(rows.put([*six, sec("g", 2, 1)], "g", "left", "a"))
        self.assertEqual(said(rows.put(six, "f", "left", "a")), "f | a | b | c | d | e")

    def test_what_is_out_of_range_stays_in_the_file(self):
        wide = [sec(x, 1, i + 1, 7 if i == 0 else None) for i, x in enumerate("abcdefgh")]
        got = rows.put([*wide, sec("y", 2, 1), sec("z", 2, 2)], "z", "above", "a")
        self.assertEqual([(s["id"], s["column"], s.get("share")) for s in got if s["row"] == 2], [(x, i + 1, 7 if i == 0 else None) for i, x in enumerate("abcdefgh")])

    def test_shares_go_along(self):
        two = [sec("a", 1, 1, 2), sec("b", 1, 2), sec("c", 2, 1)]
        shares = lambda secs: [[rows.share_of(c) for c in row] for row in rows.shape(secs)]  # noqa: E731
        self.assertEqual(shares(rows.put([dict(s) for s in two], "a", "right", "b")), [[1, 2], [1]])         # a column that changes places
        self.assertEqual(shares(rows.put([dict(s) for s in two], "c", "over", "a")), [[2, 1]])               # into one: its width
        self.assertEqual(shares(rows.put([dict(s) for s in two], "c", "over", "b")), [[2, 1]])

    def test_a_share_only_one_of_them_said(self):
        for got in (rows.put([sec("a", 1, 1, 2), sec("b", 1, 1), sec("c", 1, 2)], "a", "below", "a"),
                    (lambda s: rows.without(s, s[0]))([sec("a", 1, 1, 2), sec("b", 1, 1), sec("c", 1, 2)])):
            self.assertEqual([rows.share_of(c) for c in rows.shape(got)[0]], [2, 1])

    def test_taken_away_the_rest_keep_their_numbers(self):
        wide = [sec(x, 1, i + 1, 7 if i == 0 else None) for i, x in enumerate("abcdefgh")]
        self.assertEqual(rows.without(wide, wide[1]), [wide[0], *wide[2:]])
        moved = rows.put([dict(s) for s in wide], "b", "below", "a")
        self.assertEqual(moved[0]["share"], 7)

    def test_lines(self):
        def at(n, width, *shares):
            row = [[sec(str(i), 1, i, shares[i] if i < len(shares) else None)] for i in range(n)]
            return [[(c[0]["id"], round(px)) for c, px in line] for line in rows.lines(row, width, 28)]
        self.assertEqual(at(3, 1000), [[("0", 315), ("1", 315), ("2", 315)]])
        self.assertEqual(at(3, 800), [[("0", 386), ("1", 386)], [("2", 800)]])
        self.assertEqual(at(3, 400), [[("0", 400)], [("1", 400)], [("2", 400)]])
        self.assertEqual([len(line) for line in at(5, 1000)], [3, 2])
        self.assertEqual(at(2, 1000, 2), [[("0", 657), ("1", 315)]])
        self.assertEqual(at(2, 700, 2), [[("0", 700)], [("1", 700)]])                  # the narrow one would be under 270
        self.assertEqual(at(2, 100), [[("0", 100)], [("1", 100)]])


class Edits(unittest.TestCase):
    def setUp(self):
        block = lambda b: {"id": b, "type": "light", "entity": "light." + b}  # noqa: E731
        layout.save([{"id": "r", "name": "R", "lights": [{"id": "light.x"}], "sections": [
            {**s, "blocks": [block("b" + s["id"])]} for s in (sec("a", title="A"), sec("b"), sec("c", title="C", future=1))]}])

    def page(self):
        return layout.stored()[0]["sections"]

    def does(self, *args):
        before = layout.stored()
        out = edits.section(list(args))
        after = layout.stored()
        self.assertNotEqual(before, after)
        history.turn(None, True)
        self.assertEqual(layout.stored(), before)          # one undo
        history.turn(None, False)
        self.assertEqual(layout.stored(), after)
        return out[1]

    def test_put_and_share(self):
        self.does("put", "r", "c", "right", "a")
        self.assertEqual(said(self.page()), "a | c, b")
        self.assertEqual(self.page()[1]["future"], 1)
        self.does("put", "r", "b", "under", "a")
        self.assertEqual(said(self.page()), "a/b | c")
        self.does("share", "r", "b", "2")
        self.assertEqual([s.get("share") for s in self.page()], [2, 2, None])
        self.does("move", "r", "b", "0")
        self.assertEqual(said(self.page()), "b, a | c")
        for args in (["put", "r", "a", "beside", "b"], ["put", "r", "a", "left", "no"], ["share", "r", "b", "2"], ["share", "r", "a", "5"], ["share", "r", "a", "x"]):
            with self.assertRaises(layout.Refused, msg=args):
                edits.section(args)
        self.assertEqual(edits.section(["put", "r", "a", "left", "c"])[0], layout.stored())        # there already: no change

    def test_new_ones(self):
        new = self.does("add", "r", "", "right", "a")
        self.assertEqual(said(self.page()), f"a | {new}, b, c")
        self.assertNotIn("title", next(s for s in self.page() if s["id"] == new))
        under = self.does("add", "r", "Under", "below", new)
        self.assertEqual(said(self.page()), f"a | {new}, {under}, b, c")
        with self.assertRaises(layout.Refused):
            edits.section(["add", "r", ""])

    def test_on_a_page_of_lights(self):
        layout.save([{"id": "r", "name": "R", "lights": [{"id": "light.x"}]}])
        new = self.does("add", "r", "", "right", "")
        first = self.page()[0]
        self.assertEqual((said(self.page()), len(first["blocks"])), (f"{first['id']} | {new}", 1))

    def test_three_one_three_by_hand(self):
        """Jari's page from a plain list of lights, an edit at a time as the window makes them: three columns of lights, a
        slider over the whole width for all of them, three columns of other controls"""
        layout.save([{"id": "r", "name": "R", "lights": [{"id": f"light.l{i}"} for i in range(3)]}])
        one = edits.section(["add", "r", "", "right", ""])[1]
        two = edits.section(["add", "r", "", "right", one])[1]
        for i, sid in ((1, one), (2, two)):
            edits.block(["move", "r", self.page()[0]["blocks"][1]["id"], sid, "0"])
            self.assertEqual([b["entity"] for s in self.page() if s["id"] == sid for b in s["blocks"]], [f"light.l{i}"])
        under = edits.section(["add", "r", "", "below", one])[1]
        everything = edits.block(["add", "r", under, "lights"])[1]
        edits.block(["look", "r", everything, "slider"])
        low = [edits.section(["add", "r", "Heating", "below", under])[1]]
        for title in ("Blinds", "Doors"):
            low.append(edits.section(["add", "r", title, "right", low[-1]])[1])
        for sid, kind, eid in zip(low, ("climate", "cover", "lock"), ("climate.a", "cover.b", "lock.c"), strict=True):
            edits.block(["add", "r", sid, kind, eid])
        first = self.page()[0]["id"]
        self.assertEqual(said(self.page()), f"{first} | {one} | {two}, {under}, {' | '.join(low)}")
        self.assertEqual([len(s["blocks"]) for s in self.page()], [1] * 7)

    def test_an_emptied_column_goes(self):
        edits.section(["put", "r", "b", "right", "a"])
        edits.block(["move", "r", "bb", "a", "1"])                       # b has no name and nothing more in it
        self.assertEqual(said(self.page()), "a, c")
        edits.block(["move", "r", "ba", "c", "0"])
        edits.block(["move", "r", "bb", "c", "0"])
        self.assertEqual((said(self.page()), self.page()[0]["blocks"]), ("a, c", []))       # one with a name stays
        edits.section(["put", "r", "c", "right", "a"])
        edits.section(["remove", "r", "a"])
        self.assertEqual(self.page()[0]["id"], "c")

    def test_a_newer_homes_look_is_no_matter(self):
        room = {"name": "R", "sections": [{"id": "a", "blocks": [{"id": "n", "type": "newer", "look": {"x": 1}}]}]}
        self.assertEqual(shown.page(room)["at"][0]["lines"], ["1 no name (newer), 1110 px"])

    def test_where_it_lands(self):
        edits.section(["put", "r", "b", "right", "a"])
        page = shown.page(layout.stored()[0])
        self.assertEqual([p["window"] for p in page["at"]], [1400, 860, 420])
        self.assertEqual(page["at"][0]["lines"], ["1 A (light), 541 px | 2 no name (light), 541 px", "3 C (light), 1110 px"])
        self.assertEqual(page["at"][2]["lines"], ["1 A (light), 356 px", "2 no name (light), 356 px", "3 C (light), 356 px"])


RUNNER = """
import QtQuick
import Quickshell
import "%s" as Rows
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const out = %s.map(p => {
                const rows = Rows.shape(p.secs), all = p.secs.map((s, i) => i), slots = Rows.slots(p.secs, p.width, 28)
                return { shape: rows, slots: slots, tops: Rows.tops(slots, all.map(i => 50 + 10 * i), all.map(i => 14)),
                         still: all.map(i => p.sides.map(side => all.map(j => Rows.still(rows, i, side, j)))),
                         full: all.map(i => all.map(j => !Rows.roomy(rows, i, j))),
                         step: all.map(i => [[0, -1], [0, 1], [-1, 0], [1, 0]].map(d => Rows.step(rows, i, d[0], d[1]))),
                         beyond: all.map(i => [Rows.beyond(slots, i, -1), Rows.beyond(slots, i, 1)]) }
            })
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Window(unittest.TestCase):
    def run_js(self, pages):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % ((HERE / "app/Rows.js").as_uri(), json.dumps([{**p, "sides": rows.SIDES} for p in pages])))
            run = subprocess.run(["qs", "-p", str(shell)], env=dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1"),
                                 capture_output=True, text=True, timeout=60)
        found = re.search(r"RESULT (\[.*\])", run.stdout + run.stderr)
        self.assertTrue(found, (run.stdout + run.stderr)[-3000:])
        return json.loads(found.group(1))

    def test_the_same_as_rows_py(self):
        rnd = random.Random(5129)
        numbers = [1, 1, 2, 2, 3, 4, None, 7, -2, 2.0, "x"]
        pages = [{"width": rnd.choice([300, 600, 900, 1300, 1760]), "secs": [
            sec(f"s{i}", rnd.choice(numbers[:rnd.choice([4, 6, 11])]), rnd.choice([1, 2, 3, 4, 5, 6, 7, 8, None, "y"]), rnd.choice([None, None, 1, 2, 9, 0]))
            for i in range(rnd.randint(1, 10))]} for _ in range(150)]
        for p, got in zip(pages, self.run_js(pages), strict=True):
            secs = p["secs"]
            at = {s["id"]: i for i, s in enumerate(secs)}
            shape = rows.shape(secs)
            with self.subTest(json.dumps(secs)):
                self.assertEqual(got["shape"], [[[at[s["id"]] for s in c] for c in row] for row in shape])
                want = [[([at[s["id"]] for s in c], px) for c, px in line] for row in shape for line in rows.lines(row, p["width"], 28)]
                for n, line in enumerate(want):
                    slots = [got["slots"][c[0]] for c, _ in line]
                    self.assertTrue(all(s["line"] == n for s in slots))
                    for s, (_, px) in zip(slots, line, strict=True):
                        self.assertLess(abs(s["width"] - px), 1.01)
                    self.assertEqual((slots[0]["x"], slots[-1]["x"] + slots[-1]["width"]), (0, p["width"]))      # from edge to edge
                self.nothing_covered(got)
                self.moves(secs, got)

    def nothing_covered(self, got):
        boxes = [(s["x"], s["x"] + s["width"], y, y + 50 + 10 * i) for i, (s, y) in enumerate(zip(got["slots"], got["tops"]["y"], strict=True))]
        for i, a in enumerate(boxes):
            for b in boxes[i + 1:]:
                self.assertFalse(a[0] < b[1] and b[0] < a[1] and a[2] < b[3] and b[2] < a[3], (a, b))
        self.assertEqual(got["tops"]["height"], max(b[3] for b in boxes))

    def moves(self, secs, got):
        was = said(secs)
        for i, s in enumerate(secs):
            for k, side in enumerate(rows.SIDES):
                for j, other in enumerate(secs):
                    new = rows.put([dict(x) for x in secs], s["id"], side, other["id"])
                    if side in ("left", "right"):
                        self.assertEqual(new is None, got["full"][i][j], (s["id"], side, other["id"]))
                    if new is not None:
                        self.assertEqual(said(new) == was, got["still"][i][k][j], (s["id"], side, other["id"], was))
            for step in got["step"][i]:
                if isinstance(step, dict):
                    self.assertNotIn(said(rows.put([dict(x) for x in secs], s["id"], step["side"], secs[step["to"]]["id"]) or secs), (was,), (s["id"], step))

    def test_up_and_down_over_rows(self):
        # a | b | c, d, e/f | g (wide enough for three)
        secs = [sec("a", 1, 1), sec("b", 1, 2), sec("c", 1, 3), sec("d", 2, 1), sec("e", 3, 1), sec("f", 3, 1), sec("g", 3, 2)]
        got = self.run_js([{"secs": secs, "width": 1200}])[0]
        names = ["-" if a < 0 else secs[a]["id"] for pair in got["beyond"] for a in pair]
        self.assertEqual(" ".join(names), "- d - d - d b e d f e - d -")


if __name__ == "__main__":
    unittest.main()
