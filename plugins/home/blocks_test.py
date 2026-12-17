#!/usr/bin/env python3
"""The pages' sections and blocks (#5068): `.github/ci/check.py --test plugins/home/blocks_test.py`.
- The layout: what a block may be, one a newer Home wrote kept whole, ids that are the same at each read.
- The edits by hand: a page of lights written out by its first section, lights that join and leave the page's own, an
  undo that puts a block or a section back, limits that refuse rather than cut.
- What the window works out (app/Page.js, Blocks.js, Groups.js, run in Quickshell): the places the keys go through, the
  way among cards, the words for a state.
The settings live in a throwaway home; nothing reaches Home Assistant."""

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "lib"))
import layout  # noqa: E402
import blocks  # noqa: E402
import cli  # noqa: E402
import edits  # noqa: E402
import history  # noqa: E402
import sections  # noqa: E402

NEWER = {"id": "x1", "type": "hologram", "entity": "hologram.one", "depth": 3, "name": {"fi": "Yksi"}, "glyph": 7}


class Blocks(unittest.TestCase):
    def test_problems(self):
        for good in ({"type": "light", "entity": "light.a"}, {"type": "lights"}, {"type": "lights", "entities": ["light.a"]},
                     {"type": "sensor", "entity": "binary_sensor.a", "graph": True, "name": "Ovi", "glyph": "door-open"},
                     {"type": "button", "entity": "script.x"}, {"type": "lights", "width": 5}, {"type": "lights", "width": "full"},
                     {"type": "lights", "width": 1}, {"type": "lights", "look": "slider"}, {"type": "lock", "entity": "lock.a", "look": "row"}):
            self.assertIsNone(blocks.problem(good), good)
        for bad in (None, {}, {"type": "hologram"}, {"type": "light"}, {"type": "light", "entity": "switch.a"},
                    {"type": "light", "entity": "light.a\n"}, {"type": "light", "entity": ["light.a"]}, {"type": []},
                    {"type": "lights", "entities": []}, {"type": "lights", "entities": ["light.a", "lock.b"]},
                    {"type": "lights", "entity": "light.a"}, {"type": "switch", "entity": "switch.a", "name": " "},
                    {"type": "switch", "entity": "switch.a", "glyph": "<b>"}, {"type": "sensor", "entity": "sensor.a", "graph": "yes"},
                    *({"type": "lights", "width": w} for w in (0, 6, 2.5, "2", "wide", None, [2])),
                    *({"type": "lock", "entity": "lock.a", "look": w} for w in ("slider", "gauge", "", None, True))):
            self.assertIsInstance(blocks.problem(bad), str, bad)

    def test_every_type_is_drawn_and_done(self):
        import act
        files = re.search(r"files: \(\{(.*?)\}\)", (HERE / "app/Block.qml").read_text(), re.S).group(1)
        self.assertEqual(set(re.findall(r'"?(\w+)"?: "\w+\.qml"', files)), set(blocks.TYPES))
        for kind, spec in blocks.TYPES.items():
            for domain in spec["domains"]:
                self.assertTrue(kind == "sensor" or domain in act.ACTIONS, domain)


class Settings(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.environ.get("HOME")
        os.environ["HOME"] = self.tmp.name
        layout.save([{"id": "r1", "name": "Kitchen", "lights": [{"id": "light.a", "name": "Window"}, {"id": "light.b"}]},
                     {"id": "r2", "name": "Hall", "lights": [{"id": "light.h"}]}])

    def tearDown(self):
        os.environ["HOME"] = self.home
        self.tmp.cleanup()

    def page(self, i=0):
        return layout.stored()[i]

    def lights(self, i=0):
        return [li["id"] for li in self.page(i)["lights"]]

    def shown(self, i=0):
        return [[b.get("entity", b["type"]) for b in s["blocks"]] for s in self.page(i).get("sections", [])]


class Layout(Settings):
    def test_kept_as_it_came(self):
        layout.ndsettings.update("home", {"rooms": [{"id": "r", "name": "R", "group": " Up  stairs ", "area": 3, "later": 1, "sections": [
            {"title": " Doors ", "view": "circles", "closed": "yes", "new": True, "blocks": [
                dict(NEWER), {"type": "lock", "entity": "lock.a", "glyph": 4, "name": ""}, "nonsense", {"no": "type"},
                {"type": "light", "entity": "switch.a"}]}, 7]}]})
        r = self.page()
        self.assertEqual((r["group"], "area" in r, r["later"]), ("Up stairs", False, 1))
        s = r["sections"][0]
        self.assertEqual({k: v for k, v in s.items() if k not in ("id", "blocks")}, {"title": "Doors", "new": True, "view": "circles"})
        self.assertEqual(s["blocks"][0], NEWER)
        self.assertEqual([b["type"] for b in s["blocks"]], ["hologram", "lock", "light"])
        self.assertEqual(set(s["blocks"][1]), {"id", "type", "entity"})

    def test_widths(self):
        wide = [2, 5, "full", 1, 6, True, 2.0, "3", None, [2]]
        layout.ndsettings.update("home", {"rooms": [{"id": "r", "name": "R", "sections": [
            {"view": "cards", "blocks": [{"type": "lights", "width": w} for w in wide]}]}]})
        self.assertEqual([b.get("width") for b in self.page()["sections"][0]["blocks"]], [2, 5, "full"] + [None] * 7)

    def test_ids_hold(self):
        twice = {"id": "same", "type": "light", "entity": "light.a"}
        layout.ndsettings.update("home", {"rooms": [{"id": "r", "name": "R", "sections": [
            {"blocks": [{"type": "light", "entity": "light.a"}, twice, dict(twice)]}, {"blocks": []}]}]})
        first = self.page()["sections"]
        self.assertEqual(first, self.page()["sections"])                     # worked out the same each time
        ids = [x["id"] for s in first for x in [s, *s["blocks"]]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(first[0]["blocks"][1]["id"], "same")
        layout.rename_room("r", "Other")                                     # and an edit saves those very ones
        self.assertEqual([x["id"] for s in self.page()["sections"] for x in [s, *s["blocks"]]], ids)

    def test_an_edit_keeps_a_newer_homes_block(self):
        layout.ndsettings.update("home", {"rooms": [{"id": "r", "name": "R", "sections": [{"id": "s", "blocks": [NEWER]}]}]})
        sections.add_block("r", "s", "switch", ["switch.a"])
        self.assertEqual(self.page()["sections"][0]["blocks"][0], NEWER)


class Edits(Settings):
    def test_a_page_of_lights_is_written_out(self):
        _, sid = sections.add_section("r1", "Doors")
        self.assertEqual(self.shown(), [["light.a", "light.b"], []])
        self.assertEqual(self.page()["sections"][0]["blocks"][0]["name"], "Window")
        sections.add_block("r1", sid, "lock", ["lock.front"])
        self.assertEqual(self.shown(), [["light.a", "light.b"], ["lock.front"]])
        self.assertNotIn("sections", self.page(1))

    def test_an_empty_page_has_no_empty_section(self):
        _, rid = layout.add_room("Study")
        sections.add_section(rid, "Now")
        self.assertEqual(len(self.page(2)["sections"]), 1)
        _, rid = layout.add_room("Attic")
        sections.add_block(rid, "", "switch", ["switch.a"])
        self.assertEqual(self.shown(3), [["switch.a"]])

    def test_a_lights_id_names_its_block_before_there_are_sections(self):
        sections.set_field("r1", "light.b", "glyph", "lamp")
        self.assertEqual(self.page()["sections"][0]["blocks"][1]["glyph"], "lamp")

    def test_lights_join_and_leave(self):
        sections.add_block("r1", "", "light", ["light.c"])
        self.assertEqual(self.lights(), ["light.a", "light.b", "light.c"])
        sections.add_block("r1", "", "light", ["light.h"])                   # the hall's: only shown here
        self.assertNotIn("light.h", self.lights())
        sections.remove_block("r1", "light.c")
        self.assertEqual(self.lights(), ["light.a", "light.b"])
        _, group = sections.add_block("r1", "", "lights", [])                # stands for the page's lights
        sections.remove_block("r1", "light.a")
        self.assertEqual(self.lights(), ["light.b"])
        sections.remove_block("r1", group)                                   # light.b has its own block still
        self.assertEqual(self.lights(), ["light.b"])

    def test_the_light_commands_take_the_blocks_along(self):
        sections.set_view("r1", "", "cards")
        layout.add_light("r1", "light.c")
        layout.rename_light("r1", "light.c", "Table")
        self.assertEqual(self.page()["sections"][0]["blocks"][-1]["name"], "Table")
        layout.remove_light("r1", "light.a")
        self.assertEqual(self.shown(), [["light.b", "light.c"]])
        bid = self.page()["sections"][0]["blocks"][0]["id"]
        sections.set_field("r1", bid, "name", "Lamp")                        # and the other way round
        self.assertEqual(self.page()["lights"][0], {"id": "light.b", "name": "Lamp"})

    def test_undo_puts_the_room_back_as_it_was(self):
        layout.add_light("r1", "light.h")                                    # in two rooms
        sections.add_block("r1", "", "lights", [])
        _, sid = sections.add_section("r1", "Doors")
        rooms = layout.stored()
        rooms[0]["sections"][1]["blocks"].append(dict(NEWER))
        layout.save(rooms)
        before = self.page()
        group = before["sections"][0]["blocks"][-1]["id"]
        for word, args in (("block", ["remove", "r1", "x1"]), ("block", ["remove", "r1", "light.h"]), ("section", ["remove", "r1", sid]),
                           ("block", ["light", "r1", group, "remove", "light.a"]), ("light", ["remove", "r1", "light.a"]),
                           ("section", ["remove", "r1", before["sections"][0]["id"]])):
            edits.WORDS[word](args)
            self.assertNotEqual(self.page(), before, args)
            history.turn(None, True)
            self.assertEqual(self.page(), before, args)

    def test_undo_keeps_what_the_window_had_not_seen(self):
        layout.rename_room("r1", "Renamed elsewhere")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["light", "remove", "r1", "light.a"]), 0)
        said = json.loads(out.getvalue())
        history.turn(said["version"], True)
        self.assertEqual((self.page()["name"], self.lights()), ("Renamed elsewhere", ["light.a", "light.b"]))

    def test_the_last_section_gone(self):
        _, rid = layout.add_room("Study")
        _, sid = sections.add_section(rid, "Now")
        sections.remove_section(rid, sid)
        self.assertNotIn("sections", self.page(2))

    def test_moves(self):
        _, sid = sections.add_section("r1", "Doors")
        first, bid = self.page()["sections"][0]["id"], self.page()["sections"][0]["blocks"][0]["id"]
        sections.move_block("r1", bid, sid, 0)
        self.assertEqual(self.shown(), [["light.b"], ["light.a"]])
        sections.move_section("r1", first, 5)
        self.assertEqual(self.shown(), [["light.a"], ["light.b"]])

    def test_a_groups_lights(self):
        _, bid = sections.add_block("r1", "", "lights", [])
        sections.set_light("r1", bid, "light.h", True)
        group = lambda: self.page()["sections"][0]["blocks"][-1]["entities"]  # noqa: E731
        self.assertEqual(group(), ["light.a", "light.b", "light.h"])
        sections.remove_block("r1", "light.a")                               # the group has a list of its own: still shown
        self.assertEqual(self.lights(), ["light.a", "light.b"])
        sections.set_light("r1", bid, "light.a", False)                      # nothing shows it now
        sections.set_light("r1", bid, "light.b", False)                      # its own block does
        self.assertEqual(self.lights(), ["light.b"])
        with self.assertRaises(layout.Refused):
            sections.set_light("r1", bid, "light.h", False)
        with self.assertRaises(layout.Refused):
            sections.set_light("r1", bid, "lock.front", True)

    def test_refusals(self):
        before = layout.stored()
        for word, *args in (["block", "add", "r1", "", "lock", "switch.a"], ["block", "add", "r1", "", "hologram", "a.b"],
                            ["block", "add", "r1", "nope", "lock", "lock.a"], ["block", "glyph", "r1", "light.a", "../x"],
                            ["block", "graph", "r1", "light.a", "maybe"], ["room", "back", "r1"],
                            ["section", "view", "r1", "", "circles"],
                            ["room", "glyph", "r1", "A b"], ["block"], ["section", "add", "r1", " "]):
            with self.assertRaises(layout.Refused, msg=args):
                edits.WORDS[word](args)
        self.assertEqual(layout.stored(), before)

    def test_a_cards_width(self):
        sections.set_view("r1", "", "cards")
        bid = self.page()["sections"][0]["blocks"][0]["id"]
        for said, kept in (("3", 3), ("full", "full"), ("1", None), ("5", 5)):
            edits.block(["width", "r1", bid, said])
            self.assertEqual(self.page()["sections"][0]["blocks"][0].get("width"), kept)
        for said in ("0", "6", "-2", "wide", ""):
            with self.assertRaises(layout.Refused, msg=said):
                edits.block(["width", "r1", bid, said])
        self.assertEqual(self.page()["sections"][0]["blocks"][0]["width"], 5)

    def test_a_look(self):
        """Look in the window's menu (#5099): one edit, which ⌘Z takes back, and what Claude's tools see of the page"""
        import claude
        bid = "light.a"           # a page of just its lights: its first look writes the sections out
        before = self.page()
        edits.block(["look", "r1", bid, "slider"])
        b = self.page()["sections"][0]["blocks"][0]
        self.assertEqual((b["entity"], b["look"]), ("light.a", "slider"))
        self.assertEqual(claude.block(b, type("Things", (), {"hides": lambda *a: False})())["look"], "slider")
        history.turn(None, True)
        self.assertEqual(self.page(), before)
        history.turn(None, False)
        bid = self.page()["sections"][0]["blocks"][0]["id"]
        edits.block(["look", "r1", bid, "tile"])
        self.assertEqual(self.page()["sections"][0]["blocks"][0]["look"], "tile")
        edits.block(["look", "r1", bid])               # none: as the section shows them
        self.assertNotIn("look", self.page()["sections"][0]["blocks"][0])
        sections.add_block("r1", "", "lock", ["lock.front"])
        lock = self.page()["sections"][0]["blocks"][-1]["id"]
        for said in ("slider", "gauge"):
            with self.assertRaises(layout.Refused, msg=said):
                edits.block(["look", "r1", lock, said])
        self.assertNotIn("look", self.page()["sections"][0]["blocks"][-1])

    def test_limits_refuse_and_never_cut(self):
        many = [{"type": "switch", "entity": f"switch.s{i}"} for i in range(sections.MAX_BLOCKS + 5)]
        layout.save([{"id": "r", "name": "R", "lights": [], "sections": [{"id": "s", "blocks": many}]}])
        self.assertEqual(len(self.shown()[0]), len(many))
        with self.assertRaises(layout.Refused):
            sections.add_block("r", "s", "switch", ["switch.more"])
        self.assertEqual(len(self.shown()[0]), len(many))

    def test_group_and_glyph(self):
        layout.set_group("r1", " Down ")
        layout.set_glyph("r1", "sofa")
        self.assertEqual((self.page()["group"], self.page()["glyph"]), ("Down", "sofa"))
        layout.set_group("r1", "")
        layout.set_glyph("r1", "")
        self.assertEqual(("group" in self.page(), self.page()["glyph"]), (False, "house"))


PAGE_QML = """
import QtQuick
import Quickshell
import "%(app)s/Page.js" as Page
import "%(app)s/Blocks.js" as Blocks
import "%(app)s/Groups.js" as Groups
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const types = %(types)s
            const plain = { id: "r", lights: [{ id: "light.a" }, { id: "light.b" }] }
            const page = { id: "r", lights: [{ id: "light.a" }], sections: [
                { id: "s1", view: "cards", blocks: [{ id: "g", type: "lights" }, { id: "n", type: "hologram", entity: "x.y" }, { id: "z", type: "lights", entities: null }] },
                { id: "s2", title: "Doors", closed: true, blocks: [{ id: "l", type: "lock", entity: "lock.a" }] }] }
            const keys = (room, open) => Page.places(types, room, open).map(p => p.key)
            const at = k => Page.places(types, page, { "s:s2": true }).find(p => p.key === k)
            // Three cards and one, then a row under them
            const rects = [[0, 0, 100, 100], [110, 0, 100, 100], [220, 0, 100, 100], [0, 110, 100, 100], [0, 220, 320, 50]]
                .map(r => ({ x: r[0], y: r[1], width: r[2], height: r[3] }))
            const go = (from, dx, dy) => Page.nearest(rects, from, dx, dy)
            const l = (on, bright, more) => Object.assign({ on: on, state: on ? "on" : "off", bright: bright, dimmable: true, members: [] }, more)
            const lights = { a: l(true, 0.5), b: l(true, 1), c: l(false, 0), g: l(true, 1, { members: ["a", "c"] }), d: l(false, 0, { state: "unavailable" }) }
            const some = Groups.together(lights, ["g", "b", "a", "d", "none"])
            const t = { min: 0, max: 100, step: 5, value: 35 }
            console.warn("RESULT " + JSON.stringify({
                plain: keys(plain, {}), page: keys(page, {}), opened: keys(page, { g: true, "s:s2": true }),
                followed: Page.followed(types, [page]),
                spans: [[{}, 3], [{ width: 2 }, 3], [{ width: 5 }, 3], [{ width: "full" }, 7], [{ width: 4 }, 1], [{ width: "half" }, 4], [{ width: 2.5 }, 4]].map(a => Page.span(a[0], a[1])),
                widths: [[[1, 1, 1], 6, 1240, 8], [[2, 1, 1], 4, 800, 8], [[1, 1, 1, 1, 1], 4, 1001, 8], [[1, 1], 2, 0, 8], [[3, 3, 1], 4, 800, 8], [[1, 1, 4], 4, 800, 8], [[1, 1, 6], 6, 1240, 8], [[6], 6, 1240, 8]].map(a => Page.widths(...a)),
                down: go(0, 0, 1), downFar: go(2, 0, 1), up: go(4, 0, -1), right: go(0, 1, 0), left: go(0, -1, 0), end: go(4, 0, 1),
                over: Page.moved(page, at("l"), -1), past: Page.moved(page, at("l"), 1), within: Page.moved(page, at("g"), 1),
                together: [some.on, some.bright, some.lit, some.of], none: Groups.together(lights, ["d"]).usable,
                steps: [Groups.stepped(lights.a, 1), Groups.stepped(lights.c, 1), Groups.stepped(l(true, 0.05), -1), Groups.stepped(lights.a, -1, true)],
                nums: [21.48, 1234.5, 0.042, 0, null, -3.42].map(Blocks.num), snap: [Blocks.snap(t, 37.6), Blocks.snap(t, 400), Blocks.stepped(21.500001, 0.5)],
                press: [["lock", "locked"], ["lock", "unlocked"], ["lock", "locking"], ["cover", "closed"], ["cover", "open"], ["cover", "opening"],
                        ["scene", "x"], ["sensor", "1"]].map(p => Blocks.press({ domain: p[0], state: p[1] })) }))
            Qt.quit()
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Window(unittest.TestCase):
    def test_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(PAGE_QML % {"app": (HERE / "app").as_uri(), "types": json.dumps(blocks.TYPES)})
            run = subprocess.run(["qs", "-p", str(shell)], env=dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1"),
                                 capture_output=True, text=True, timeout=30)
        found = re.search(r"RESULT (\{.*\})", run.stdout + run.stderr)
        self.assertTrue(found, run.stdout + run.stderr)
        got = json.loads(found.group(1))
        want = {
            "plain": ["light.a", "light.b"], "page": ["g", "n", "z", "s:s2"], "opened": ["g", "g/light.a", "n", "z", "s:s2", "l"],
            "followed": ["light.a", "lock.a"],                               # the unknown block's isn't asked for
            "spans": [1, 2, 3, 7, 1, 1, 1], "down": 3,
            # One line shares the page; a line under a full one keeps its columns; a line of its own narrows no other
            "widths": [[408, 408, 408], [396, 194, 194], [244, 245, 244, 244, 244], [0, 0], [598, 598, 194], [396, 396, 800],
                       [616, 616, 1240], [1240]], "downFar": 3, "up": 3, "right": 1, "left": -1, "end": -1,
            "over": {"section": "s1", "index": 3}, "past": None, "within": {"section": "s1", "index": 1},
            "together": [True, 0.75, 2, 4], "none": False, "steps": [60, 10, 0, 1],
            "nums": ["21.5", "1235", "0.04", "0", "", "-3.4"], "snap": [40, 100, 21.5],
            "press": ["unlock", "lock", "", "open", "close", "stop", "run", ""]}
        for k, v in want.items():
            self.assertEqual(got[k], v, k)


if __name__ == "__main__":
    unittest.main()
