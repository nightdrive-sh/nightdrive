#!/usr/bin/env python3
"""The layout as a whole: Claude's tools and the undo (#5069): `.github/ci/check.py --test plugins/home/layout_test.py`.
- history.py: every change is kept, taken back and made again page by page; one whose page has changed since refuses and
  takes nothing newer along.
- layout_change.py: all or nothing, with every problem at once; a rev that is old refuses; a newer Home's keys and blocks
  stay; what would open can be put on a page.
- claude.py: without Access's Presence choice, what tells whether anyone is home isn't listed, can't be added (in the same
  words as what doesn't exist), and one on a page shows nothing but its id.
- mcp.json's three tools, run as the MCP server runs them, against a made-up Home Assistant (fakehouse.py).
The settings live in a throwaway home."""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "lib"))
sys.path.insert(0, str(HERE))
import fakehouse  # noqa: E402
import claude  # noqa: E402
import cli  # noqa: E402
import ha  # noqa: E402
import history  # noqa: E402
import layout  # noqa: E402
import layout_change  # noqa: E402
import layout_cli  # noqa: E402
import sections  # noqa: E402
from layout import Refused  # noqa: E402

NEWER = {"id": "x1", "type": "hologram", "entity": "hologram.one", "depth": 3}
MOTION = {"id": "m1", "type": "sensor", "entity": "binary_sensor.hall_eye"}
SECRET = ("hall_eye", "Hall eye", "someone_in", "ssid")


class Base(unittest.TestCase):
    limited = False

    def setUp(self):
        self.house = fakehouse.House()
        self.house.__enter__()
        self.addCleanup(self.house.__exit__)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = tmp.name
        env = {"HOME": tmp.name, "XDG_STATE_HOME": f"{tmp.name}/state"}
        if self.limited:
            env.update(NIGHTDRIVE_MCP="1", NIGHTDRIVE_MCP_OPTIONS='{"presence": false}')
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)
        for eid, attrs in {"binary_sensor.hall_eye": {"friendly_name": "Hall eye", "device_class": "motion"},
                           "input_boolean.someone_in": {"friendly_name": "Someone in"},
                           "sensor.phone_ssid": {"friendly_name": "Phone"}}.items():
            self.house.states[eid] = {"state": "on", "attributes": attrs}
        layout.save([
            {"id": "kitchen", "name": "Kitchen", "later": {"a": 1}, "lights": [{"id": "light.kitchen_ceiling"}, {"id": "light.kitchen_window"}]},
            {"id": "hall", "name": "Hall", "lights": [{"id": "light.hall"}], "sections": [
                {"id": "s1", "title": "Doors", "new": 2, "blocks": [{"id": "b1", "type": "lock", "entity": "lock.front_door", "extra": 5}, NEWER, MOTION,
                                                                    {"id": "g1", "type": "switch", "entity": "switch.gone"}]}]},
            {"id": "study", "name": "Study", "lights": []}])
        history.made.clear()

    def things(self):
        c = ha.client.Client.__new__(ha.client.Client)
        c.cfg, c.tok, c.host, c.base = {}, fakehouse.TOKEN, None, f"http://127.0.0.1:{self.house.port}"
        c.pick = lambda: (c.base, None)
        return claude.Things(lambda: c)

    def run_(self, *args, stdin=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch("sys.stdin", io.StringIO(json.dumps(stdin))):
            layout_cli.main(list(args), cli.show, self.things())
        return json.loads(out.getvalue())

    def set(self, **asked):
        return self.run_("set", stdin={"rev": history.rev(layout.stored()), **asked})

    def refused(self, **asked):
        before = layout.stored()
        with self.assertRaises(Refused) as e:
            self.set(**asked)
        self.assertEqual(layout.stored(), before)
        return str(e.exception)

    def names(self):
        return [r["name"] for r in layout.stored()]

    def page(self, rid):
        return next(r for r in layout.stored() if r["id"] == rid)


class Undo(Base):
    def test_back_and_again(self):
        start = layout.stored()
        layout.rename_room("hall", "Entry")
        layout.remove_light("kitchen", "light.kitchen_window")
        end = layout.stored()
        _, v = history.turn(None, True)
        self.assertEqual((v["what"], list(v["pages"])), ("Kitchen changed", ["kitchen"]))
        _, v = history.turn(None, True)
        self.assertEqual(v["what"], "Hall is now Entry")
        self.assertEqual(layout.stored(), start)
        with self.assertRaisesRegex(Refused, "nothing to undo"):
            history.turn(None, True)
        history.turn(None, False)
        self.assertEqual(self.names()[1], "Entry")
        history.turn(None, False)
        self.assertEqual(layout.stored(), end)
        with self.assertRaisesRegex(Refused, "nothing to do again"):
            history.turn(None, False)
        self.assertEqual(history.turn(None, True)[1]["what"], "Kitchen changed")     # the last done first, again

    def test_a_new_change_ends_redo(self):
        layout.rename_room("hall", "Entry")
        history.turn(None, True)
        layout.rename_room("study", "Office")
        with self.assertRaisesRegex(Refused, "nothing to do again"):
            history.turn(None, False)
        history.turn(None, True)
        self.assertEqual(history.turn(None, False)[1]["what"], "Study is now Office")

    def test_an_older_one_leaves_the_newer(self):
        layout.rename_room("hall", "Entry")
        layout.rename_room("study", "Office")
        older = history.made[0]
        history.turn(older, True)
        self.assertEqual(self.names(), ["Kitchen", "Hall", "Office"])
        with self.assertRaisesRegex(Refused, "undone already"):
            history.turn(older, True)

    def test_changed_since_refuses(self):
        layout.rename_room("hall", "Entry")
        layout.set_glyph("hall", "sofa")
        before = layout.stored()
        with self.assertRaisesRegex(Refused, "Entry has changed since: not undone"):
            history.turn(history.made[0], True)
        self.assertEqual(layout.stored(), before)
        rooms = layout.stored()                      # a sync's, past this machine's edits
        rooms[1]["glyph"] = "lamp"
        layout.save(rooms)
        with self.assertRaises(Refused):
            history.turn(None, True)
        self.assertEqual(layout.stored(), rooms)

    def test_rooms_come_back_to_their_place(self):
        start = layout.stored()
        layout.remove_room("hall")
        layout.add_room("Attic")
        gone = history.made[0]
        history.turn(gone, True)
        self.assertEqual(self.names(), ["Kitchen", "Hall", "Study", "Attic"])
        history.turn(None, True)         # Attic, added last
        self.assertEqual(layout.stored(), start)
        history.turn(None, False)
        self.assertEqual(self.names()[-1], "Attic")

    def test_order(self):
        layout.move_room("study", 0)
        moved = history.made[0]
        self.assertEqual(history.listed()[0]["what"], "Groups in another order")
        layout.add_room("Attic")
        history.turn(moved, True)
        self.assertEqual(self.names(), ["Kitchen", "Hall", "Study", "Attic"])
        history.turn(moved, False)
        self.assertEqual(self.names(), ["Study", "Kitchen", "Hall", "Attic"])
        layout.move_room("kitchen", 0)
        with self.assertRaisesRegex(Refused, "moved since"):
            history.turn(moved, True)

    def test_a_room_under_another_heading(self):
        for rid in ("kitchen", "hall"):
            layout.set_group(rid, "Down")
        self.assertEqual(cli.main(["room", "move", "study", "1", "Down"]), 0)      # dragged between them (#5085)
        self.assertEqual([(r["name"], r.get("group")) for r in layout.stored()], [("Kitchen", "Down"), ("Study", "Down"), ("Hall", "Down")])
        history.turn(None, True)                                                   # the place and the heading in one
        self.assertEqual([(r["name"], r.get("group")) for r in layout.stored()], [("Kitchen", "Down"), ("Hall", "Down"), ("Study", None)])
        layout.move_room("hall", 2)                                                # without one it keeps its own
        layout.move_room("kitchen", 2, "")
        self.assertEqual([(r["name"], r.get("group")) for r in layout.stored()], [("Study", None), ("Hall", "Down"), ("Kitchen", None)])

    def test_kept_to_the_last_fifty(self):
        for i in range(history.KEEP + 3):
            layout.rename_room("hall", f"Hall {i}")
        self.assertEqual(len(history.versions()), history.KEEP)
        self.assertEqual(len(set(history.made)), history.KEEP + 3)
        layout.rename_room("hall", f"Hall {history.KEEP + 2}")             # the same: no change, no version
        self.assertEqual(len(history.made), history.KEEP + 3)

    def test_a_broken_or_lost_list(self):
        layout.rename_room("hall", "Entry")
        Path(history.path()).write_text('{"versions": [{"id": 1}, 7, null]}')
        self.assertEqual(history.listed(), [])
        layout.rename_room("hall", "Hall")
        self.assertEqual(len(history.listed()), 1)

    def test_no_place_for_the_list_no_change(self):
        Path(self.home, "state").write_text("in the way")
        with self.assertRaisesRegex(Refused, "wasn't made"):
            layout.rename_room("hall", "Entry")
        self.assertEqual(self.names()[1], "Hall")

    def test_an_edit_reads_as_the_rooms_do(self):
        """The window rereads the file after its own edit, and other text would build the page anew (#5686)"""
        def text(*args):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(cli.main(list(args)), 0)
            return json.dumps(json.loads(out.getvalue())["rooms"])
        text("section", "add", "hall", "More", "right", "s1")
        for args in (["section", "share", "hall", "s1", "2"], ["block", "rename", "hall", "b1", "Front"], ["layout", "back"]):
            self.assertEqual(text(*args), text("rooms"), args)

    def test_the_command(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["room", "rename", "hall", "Entry"]), 0)
        said = json.loads(out.getvalue())
        back = self.run_("back", str(said["version"]))
        self.assertEqual(back["turned"], {"id": said["version"], "what": "Hall is now Entry", "rooms": ["hall"]})
        self.assertEqual(back["rooms"][1]["name"], "Hall")
        self.assertTrue(self.run_("versions")[0]["undone"])


class Set(Base):
    def test_pages(self):
        said = self.set(
            pages=[{"id": "kitchen", "group": "Down", "sections": [{"title": "Main", "view": "cards", "blocks": [
                        {"type": "lights"}, {"type": "lock", "entity": "lock.front_door", "name": "Night light"}]}]},
                   {"id": "new1", "name": "Home", "glyph": "sofa", "sections": [{"blocks": [{"type": "button", "entity": "scene.evening"}]}]}],
            remove=["study"], order=["new1", "hall", "kitchen"])
        rooms = layout.stored()
        self.assertEqual([r["id"] for r in rooms], [said["ids"]["new1"], "hall", "kitchen"])
        kitchen = rooms[2]
        self.assertEqual((kitchen["later"], kitchen["group"], len(kitchen["lights"])), ({"a": 1}, "Down", 2))
        self.assertEqual([b["type"] for b in kitchen["sections"][0]["blocks"]], ["lights", "lock"])
        self.assertEqual(said["rev"], history.rev(rooms))
        self.assertEqual(said["summary"], "Kitchen changed · Home added · Study removed · groups in another order")
        history.turn(said["version"], True)
        self.assertEqual(self.names(), ["Kitchen", "Hall", "Study"])
        self.assertNotIn("sections", self.page("kitchen"))

    def test_a_new_page_is_a_card(self):
        """#5471: a page the change made is a card in Home's conversation, by its id; one changed or removed is none,
        and the tool of another Claude (no NIGHTDRIVE_CHAT of Home's) adds none"""
        import layout_chat
        with mock.patch.object(layout_chat.claude_chat, "added", return_value=True) as added:
            with mock.patch.dict(os.environ, {"NIGHTDRIVE_CHAT": layout_chat.KEY}):
                said = self.set(pages=[{"id": "kitchen", "group": "Down"}, {"id": "new1", "name": "Evening", "lights": []}],
                                remove=["study"])
            added.assert_called_once_with(layout_chat.KEY, [(said["ids"]["new1"], "Evening")])
            added.reset_mock()
            with mock.patch.dict(os.environ, {"NIGHTDRIVE_CHAT": layout_chat.KEY}):
                self.set(pages=[{"id": "kitchen", "group": "Up"}])
            with mock.patch.dict(os.environ, {"NIGHTDRIVE_CHAT": "notes"}):
                self.set(pages=[{"id": "new1", "name": "Late", "lights": []}])
            os.environ.pop("NIGHTDRIVE_CHAT", None)
            self.set(pages=[{"id": "new2", "name": "Night", "lights": []}])
            added.assert_not_called()

    def test_a_cards_width(self):
        def put(*widths):
            self.set(pages=[{"id": "kitchen", "sections": [{"view": "cards", "blocks": [{"type": "lights", "width": w} for w in widths]}]}])
            return [b.get("width") for b in claude.page(self.page("kitchen"), self.things())["sections"][0]["blocks"]]
        self.assertEqual(put(1, 2, "full"), [None, 2, "full"])
        self.assertIn("width is 1–5", self.refused(pages=[{"id": "kitchen", "sections": [{"blocks": [{"type": "lights", "width": 6}]}]}]))
        s = claude.page(self.page("kitchen"), self.things())
        del s["sections"][0]["blocks"][1]["width"]               # given back without it: one card again
        self.set(pages=[s])
        self.assertNotIn("width", self.page("kitchen")["sections"][0]["blocks"][1])

    def test_a_pages_colour(self):
        self.set(pages=[{"id": "kitchen", "colour": "teal"}, {"name": "Attic", "colour": "red"}])
        self.assertEqual([r.get("colour") for r in layout.stored()], ["teal", None, None, "red"])
        self.set(pages=[{"id": "kitchen", "name": "Galley"}])      # left out: it stays
        self.assertEqual(claude.page(self.page("kitchen"), self.things())["colour"], "teal")
        self.assertIn("no colour 'neon': one of red", self.refused(pages=[{"id": "kitchen", "colour": "neon"}]))
        self.set(pages=[{"id": "kitchen", "colour": None}])
        self.assertNotIn("colour", self.page("kitchen"))
        history.turn(None, True)
        self.assertEqual(self.page("kitchen")["colour"], "teal")
        rooms = layout.stored()
        rooms[0]["colour"] = "neon"                                # a newer Home's, given back as it came
        layout.save(rooms)
        self.set(pages=[{"id": "kitchen", "name": "Kitchen", "colour": "neon"}])
        self.assertEqual(self.page("kitchen")["colour"], "neon")

    def test_old_rev(self):
        rev = history.rev(layout.stored())
        layout.rename_room("study", "Office")
        self.assertIn("read it again", self.refused(rev=rev, pages=[{"id": "hall", "name": "X"}]))
        self.assertIn("rev is missing", self.refused(rev=None, pages=[]))
        history.turn(None, True)                                  # back as it was: that rev again
        self.set(rev=rev, pages=[{"id": "hall", "name": "X"}])

    def test_every_problem_and_nothing_saved(self):
        why = self.refused(pages=[
            {"id": "hall", "name": " ", "shade": "red"}, {"id": "nope", "name": "N"}, {"glyph": "not-an-icon"}, 7, {"id": ["x"]},
            {"id": "kitchen", "name": "Good", "lights": ["light.nowhere", "lock.front_door"], "sections": [
                {"view": "circles", "blocks": [{"type": "light", "entity": "lock.front_door"}, {"type": "hologram"}, {"id": "zz", "type": "lights"},
                                               {"type": "lock", "entity": "lock.front_door", "graph": True}]}]}],
            order=["hall"], remove=["kitchen", "attic"], more=1)
        for part in ("no key 'more'", "name is a text", "no key 'shade'", "no page 'nope'", "no icon 'not-an-icon'", "needs a name", "page 4: a page is",
                     "no light.nowhere", "not a light: 'lock.front_door'", "view is rows or cards", "a light block takes", "no block type 'hologram'",
                     "no block 'zz'", "no key 'graph'", "missing:", "no page 'attic'", "kitchen is given in pages too"):
            self.assertIn(part, why)
        self.assertEqual(history.versions(), [])

    def test_what_is_there_may_stay(self):
        hall = claude.page(self.page("hall"), self.things())
        hall["sections"][0]["title"] = "Ways in"
        self.set(pages=[hall])                    # switch.gone isn't in Home Assistant any more, and stays
        s = self.page("hall")["sections"][0]
        self.assertEqual((s["id"], s["new"], s["title"]), ("s1", 2, "Ways in"))
        self.assertEqual(s["blocks"], [{"id": "b1", "type": "lock", "entity": "lock.front_door", "extra": 5}, NEWER, MOTION,
                                       {"id": "g1", "type": "switch", "entity": "switch.gone"}])

    def test_a_newer_homes_block_stays(self):
        shown = claude.page(self.page("hall"), self.things())["sections"][0]["blocks"][1]
        self.assertEqual(shown, {"id": "x1", "type": "hologram", "kept": claude.NEWER})
        for gone in ({"pages": [{"id": "hall", "sections": []}]}, {"pages": [{"id": "hall", "sections": None}]}, {"remove": ["hall"]}):
            self.assertIn("block x1 (hologram, kept) must stay", self.refused(**gone))
        self.assertIn("can't", self.refused(pages=[{"id": "hall", "sections": [{"blocks": [{**shown, "name": "Mine"}]}]}]).replace("not changed", "can't"))
        self.assertIn("give that page too", self.refused(pages=[{"id": "study", "sections": [{"blocks": [shown]}]}]))
        self.assertIn("stays on this one", self.refused(pages=[{"id": "study", "sections": [{"blocks": [shown]}]}, {"id": "hall", "name": "H"}]))
        self.assertIn("given twice", self.refused(pages=[{"id": "hall", "sections": [{"blocks": [shown, shown]}]}]))
        self.set(pages=[{"id": "study", "sections": [{"blocks": [shown]}]}], remove=["hall"])      # moved, whole
        self.assertEqual(self.page("study")["sections"][0]["blocks"], [NEWER])

    def test_made_again_it_is_the_same(self):
        """Two of Claude's changes undone and redone from their one notification: the second fits after the first again"""
        first = {"rev": history.rev(layout.stored()), "pages": [{"id": "study", "sections": [{"blocks": [{"type": "lights"}]}]}, {"name": "Attic"}]}
        said = self.run_("set", stdin=first)
        second = {"rev": said["rev"], "pages": [{"id": "kitchen", "name": "K"}]}
        self.run_("set", stdin=second)
        end = layout.stored()
        history.turn(None, True)
        history.turn(None, True)
        self.run_("set", stdin=first)
        self.run_("set", stdin=second)
        self.assertEqual(layout.stored(), end)

    def test_left_out_isnt_emptied(self):
        self.assertIn("give its blocks", self.refused(pages=[{"id": "hall", "sections": [{"id": "s1", "title": "Ways in"}]}]))
        for lights in (False, "", {}):
            self.assertIn("lights is a list", self.refused(pages=[{"id": "kitchen", "lights": lights}]))

    def test_an_id_that_is_no_text(self):
        self.assertIn("no block ['x']", self.refused(pages=[{"id": "study", "sections": [{"blocks": [{"id": ["x"], "type": "lights"}]}]}]))

    def test_the_same_id_on_two_pages_stays(self):
        lock = {"id": "b1", "type": "lock", "entity": "lock.front_door"}
        layout.save([{"id": p, "name": p, "lights": [], "sections": [{"id": "s", "blocks": [lock]}]} for p in ("a", "b")])
        same = [claude.page(r, self.things()) for r in layout.stored()]
        self.assertIn("like that already", self.refused(pages=same))

    def test_nothing_to_change(self):
        self.assertIn("like that already", self.refused(pages=[{"id": "hall", "name": "Hall"}]))

    def test_check_changes_nothing(self):
        before = layout.stored()
        said = self.run_("check", stdin={"rev": history.rev(before), "pages": [{"id": "hall", "name": "Entry"}]})
        self.assertEqual(said, {"ok": True, "summary": "Hall is now Entry"})
        self.assertEqual((layout.stored(), history.versions()), (before, []))

    def test_rows_and_columns(self):
        """Jari's own example (#5129): three columns, one slider for all the lights under them, three columns again"""
        b = lambda t, e: {"type": t, "entity": e}  # noqa: E731
        page = {"id": "study", "lights": [{"id": "light.living_floor"}, {"id": "light.living_shelf"}, {"id": "light.kitchen_table"}], "sections": [
            {"row": 3, "column": 1, "title": "Heating", "blocks": [b("climate", "climate.living")]},
            {"row": 1, "column": 1, "view": "cards", "blocks": [b("light", "light.living_floor")]},
            {"row": 1, "column": 2, "view": "cards", "blocks": [b("light", "light.living_shelf")]},
            {"row": 1, "column": 3, "view": "cards", "blocks": [b("light", "light.kitchen_table")]},
            {"row": 2, "column": 1, "blocks": [{"type": "lights", "look": "slider"}]},
            {"row": 3, "column": 2, "share": 2, "blocks": [b("cover", "cover.blinds")]},
            {"row": 3, "column": 2, "share": 2, "blocks": [b("sensor", "sensor.outdoor")]}]}
        checked = self.run_("check", stdin={"rev": history.rev(layout.stored()), "pages": [page]})
        said = self.set(pages=[page])
        self.assertEqual(checked["shown"], said["shown"])
        (shown,) = said["shown"]
        self.assertEqual(shown["page"], "Study")
        self.assertEqual([line.count("|") + 1 for line in shown["at"][0]["lines"]], [3, 1, 2])
        self.assertEqual(shown["at"][0]["lines"][1:], ["4 no name (lights slider), 1110 px",
                                                       "5 Heating (climate), 351 px | 6 no name (cover) over 7 no name (sensor), 731 px"])
        self.assertEqual([line.count("|") + 1 for line in shown["at"][1]["lines"]], [2, 1, 1, 1, 1])
        self.assertEqual(len(shown["at"][2]["lines"]), 6)
        got = claude.page(self.page("study"), self.things())["sections"]
        self.assertEqual([(s["row"], s["column"]) for s in got], [(1, 1), (1, 2), (1, 3), (2, 1), (3, 1), (3, 2), (3, 2)])      # kept in their order
        self.assertIn("like that already", self.refused(pages=[{"id": "study", "sections": got}]))
        history.turn(said["version"], True)
        self.assertNotIn("sections", self.page("study"))

    def test_rows_and_columns_that_say_nothing_clear(self):
        s = lambda **more: {"blocks": [], **more}  # noqa: E731
        for secs, why in (([s(row=0, column=1)], "row is a whole number, 1–24"), ([s(row=1, column=7)], "column is a whole number, 1–6"),
                          ([s(row=1, column=1, share="2")], "share is a whole number, 1–4"), ([s(row=True, column=1)], "row is a whole number"),
                          ([s(column=2)], "give its row too"), ([s(row=1, column=1), s(row=1)], "give its column"),
                          ([s(row=1, column=1, share=1), s(row=1, column=1, share=2)], "two shares")):
            self.assertIn(why, self.refused(pages=[{"id": "study", "sections": secs}]))
        rooms = layout.stored()                      # a newer Home's, given back as it came
        rooms[1]["sections"][0].update(row=1, column=9, share=12)
        layout.save(rooms)
        hall = claude.page(self.page("hall"), self.things())
        hall["sections"][0]["title"] = "Ways in"
        self.set(pages=[hall])
        self.assertEqual([self.page("hall")["sections"][0][k] for k in ("row", "column", "share")], [1, 9, 12])

    def test_limits(self):
        many = [{"type": "lock", "entity": "lock.front_door"}] * (sections.MAX_BLOCKS + 1)
        self.assertIn("at most 40 blocks", self.refused(pages=[{"id": "study", "sections": [{"blocks": many}]}]))
        self.assertIn("at most 24 sections", self.refused(pages=[{"id": "study", "sections": [{"blocks": []}] * 25}]))
        self.assertIn("at most 60 pages", self.refused(pages=[{"name": f"P{i}"} for i in range(60)]))

    def test_before_anything_is_saved(self):
        layout.ndsettings.update("home", {"rooms": None})
        shown = self.run_("show")
        self.assertTrue(shown["suggested"])
        self.assertIsNone(layout.stored())
        first = shown["rooms"][0]
        self.run_("set", stdin={"rev": shown["rev"], "pages": [{"id": first["id"], "name": "First"}]})
        self.assertEqual((self.names()[0], len(self.names())), ("First", len(shown["rooms"])))


class Presence(Base):
    limited = True

    def test_not_listed(self):
        for search in ("", "hall", "eye", "phone", "someone", "sensor"):
            said = json.dumps(claude.devices(self.things(), search))
            for s in SECRET:
                self.assertNotIn(s, said, search)
        found = claude.devices(self.things(), "back door")["areas"][0]["devices"]
        self.assertEqual(found, [{"id": "binary_sensor.back_door", "name": "Back door", "type": "sensor"}])
        self.assertNotIn("sensor.outdoor", json.dumps(claude.devices(self.things())))          # sensors by search alone
        with mock.patch.dict(os.environ, NIGHTDRIVE_MCP_OPTIONS='{"presence": true}'):
            self.assertIn("hall_eye", json.dumps(claude.devices(self.things(), "eye")))

    def test_options_that_cant_be_read_allow_nothing(self):
        for options in ("", "[]", "{", '{"presence": "yes"}'):
            with mock.patch.dict(os.environ, NIGHTDRIVE_MCP_OPTIONS=options):
                self.assertNotIn("hall_eye", json.dumps(claude.devices(self.things(), "eye")), options)

    def test_not_shown_on_a_page(self):
        sections.add_block("study", "", "sensor", ["sensor.washer"])
        sections.set_field("study", self.page("study")["sections"][0]["blocks"][0]["id"], "name", "Someone washing")
        sections.add_block("study", "", "sensor", ["binary_sensor.long_gone"])
        said = self.run_("show")
        for s in (*SECRET, "washer", "washing", "long_gone"):
            self.assertNotIn(s, json.dumps(said))
        hall = next(r for r in said["rooms"] if r["id"] == "hall")
        self.assertEqual(hall["sections"][0]["blocks"][2], {"id": "m1", "type": "sensor", "kept": claude.HIDDEN})

    def test_not_added_nor_told_apart(self):
        def add(eid, kind="sensor"):
            return self.refused(pages=[{"id": "study", "sections": [{"blocks": [{"type": kind, "entity": eid}]}]}]).replace(eid, "X")
        none = add("binary_sensor.nothing")
        self.assertEqual({add("binary_sensor.hall_eye"), add("sensor.phone_ssid"), add("input_boolean.someone_in", "switch")}, {none})

    def test_a_name_that_would_hide_it(self):
        self.assertIn("Give it another", self.refused(pages=[{"id": "study", "sections": [{"blocks": [
            {"type": "sensor", "entity": "binary_sensor.back_door", "name": "Home back door"}]}]}]))

    def test_undone_in_the_window_first(self):
        self.set(pages=[{"id": "kitchen", "name": "K"}])
        vid = history.made[0]
        history.turn(None, True)
        before = layout.stored()
        self.assertEqual(self.run_("back", str(vid))["turned"]["id"], vid)      # the notification's Undo: no failure
        self.assertEqual(layout.stored(), before)

    def test_moved_whole_or_left(self):
        self.assertIn("must stay", self.refused(pages=[{"id": "hall", "sections": [{"blocks": [{"id": "x1", "type": "hologram"}]}]}]))
        self.set(pages=[{"id": "hall", "sections": [{"blocks": [{"id": "x1", "type": "hologram"}]}]},
                        {"id": "study", "sections": [{"blocks": [{"id": "m1", "type": "sensor"}]}]}])
        self.assertEqual(self.page("study")["sections"][0]["blocks"], [MOTION])
        self.assertEqual(history.listed()[0]["by"], "claude")


class Tools(Base):
    """mcp.json's tools as config/mcp/run.py runs them: bin/nighthome in a process of its own, which has no Home Assistant
    here (a plain address asks for a home network), so only what needs none"""

    def setUp(self):
        super().setUp()
        sys.path.insert(0, str(HERE.parents[1] / "config/mcp"))
        import registry
        self.registry = registry
        self.tools = {t.name: t for t in registry.read_file(HERE / "mcp.json", HERE, "home")[0]}

    def call(self, name, options=None, **arguments):
        tool = self.tools[name]
        tool.options = options or {}
        self.registry.run.check(tool, arguments)
        return self.registry.run.run(tool, arguments)

    def test_listed(self):
        self.assertEqual({n: (t.cls, t.right, t.area) for n, t in self.tools.items()},
                         {"home_devices": ("read", "read", "home-assistant"), "home_layout": ("read", "read", "home-assistant"),
                          "home_layout_set": ("change", "modify", "home-assistant")})

    def test_the_undo_is_the_changes_own(self):
        layout.remove_room("hall")               # what would need Home Assistant to judge, so none is asked
        with mock.patch.dict(os.environ, NIGHTDRIVE_MCP_OPTIONS=""):
            rev = self.call("home_layout")["structuredContent"]["rev"]
        set_ = self.tools["home_layout_set"]
        argv = self.registry.run.undo_argv(set_, {"rev": rev}, {"structuredContent": {"version": 17}})
        self.assertEqual(argv, ["nighthome", "layout", "back", "17"])
        layout.rename_room("study", "Office")
        done = subprocess.run([str(HERE / "bin/nighthome"), "layout", "back", str(history.made[-1])], capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.names(), ["Kitchen", "Study"])


if __name__ == "__main__":
    unittest.main()
