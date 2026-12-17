#!/usr/bin/env python3
"""Home's rooms and its watch (#5064): `.github/ci/check.py --test plugins/home/home_test.py`.
- The first rooms come from Home Assistant's areas: an area's lights in it, a light without an area in the room its
  name begins with (as a whole word), one Home Assistant can't reach left out, a group named as the room first; the
  same areas give the same ids, so the suggestion shown is the one saved; it is saved only while no rooms are (a sync's
  that came meanwhile, or none chosen, stay).
- The rooms are the user's from then on, in the shared settings' home.json beside the pinned devices, which no edit
  touches: add, rename, remove and move a room; add (at a place too, for an undo), take out, rename and move a light.
- The watch rebuilds each light from Home Assistant's compressed messages and prints one only when what the window
  shows of it changed; a light group (group_entities, entity_id) is told apart, and its lights are followed
  too, in a room or not.
- A group shows the average of its lights that are on, whatever Home Assistant says of the group (app/Groups.js, run in
  Quickshell): one lamp dimmed doesn't take the group to its brightness (#5066).
The settings live in a throwaway home; nothing reaches Home Assistant."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import edits  # noqa: E402
import ha  # noqa: E402
import history  # noqa: E402
import layout  # noqa: E402
import watch  # noqa: E402

LIGHTS = [
    {"id": "light.keittio", "name": "Keittiö", "area": "", "state": "on"},
    {"id": "light.keittio_ikkuna", "name": "Keittiö Ikkuna", "area": "", "state": "off"},
    {"id": "light.saareke", "name": "Saareke", "area": "Keittiö", "state": "on"},
    {"id": "light.keittiot", "name": "Keittiöt", "area": "", "state": "on"},          # not "Keittiö" as a word
    {"id": "light.olohuone_spotti", "name": "Spotti", "area": "Olohuone", "state": "off"},
    {"id": "light.vanha", "name": "Olohuone vanha", "area": "Olohuone", "state": "unavailable"},
    {"id": "light.u6_led", "name": "U6 Extender LED", "area": "", "state": "on"},
]


class Suggest(unittest.TestCase):
    def test_areas_with_their_lights(self):
        rooms = layout.suggest(LIGHTS)
        self.assertEqual([r["name"] for r in rooms], ["Keittiö", "Olohuone"])
        self.assertEqual([li["id"] for li in rooms[0]["lights"]], ["light.keittio", "light.keittio_ikkuna", "light.saareke"])
        self.assertEqual([li["id"] for li in rooms[1]["lights"]], ["light.olohuone_spotti"])

    def test_same_areas_same_ids(self):
        self.assertEqual([r["id"] for r in layout.suggest(LIGHTS)], [r["id"] for r in layout.suggest(list(reversed(LIGHTS)))])

    def test_no_areas_no_rooms(self):
        self.assertEqual(layout.suggest([{"id": "light.a", "name": "A", "area": "", "state": "on"}]), [])


class Edits(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.environ.get("HOME")
        os.environ["HOME"] = self.tmp.name
        layout.ndsettings.update("home", {"favorites": ["switch.kahvinkeitin"]})

    def tearDown(self):
        os.environ["HOME"] = self.home
        self.tmp.cleanup()

    def file(self):
        return json.loads(Path(self.tmp.name, ".config/nightdrive/settings/home.json").read_text())

    def test_nothing_saved_until_kept(self):
        self.assertIsNone(layout.stored())
        layout.save(layout.suggest(LIGHTS))
        self.assertEqual(len(layout.stored()), 2)
        self.assertEqual(self.file()["favorites"], ["switch.kahvinkeitin"])     # the plugin's pins stay

    def test_keep_never_writes_over_rooms_that_came_meanwhile(self):
        rooms, kept = layout.keep(layout.suggest(LIGHTS))
        self.assertTrue(kept)
        self.assertEqual(len(rooms), 2)
        layout.save([{"id": "r1", "name": "Synced", "lights": []}])        # another machine's, through sync
        rooms, kept = layout.keep(layout.suggest(LIGHTS))
        self.assertFalse(kept)
        self.assertEqual([r["name"] for r in rooms], ["Synced"])
        layout.save([])                                                      # none, chosen: stays none
        self.assertEqual(layout.keep(layout.suggest(LIGHTS)), ([], False))

    def test_rooms(self):
        rooms, rid = layout.add_room("  Työhuone  ")
        self.assertEqual(rooms[-1], {"id": rid, "name": "Työhuone", "glyph": "house", "lights": []})
        layout.add_room("Sauna")
        self.assertEqual(layout.rename_room(rid, "Studio")[0]["name"], "Studio")
        self.assertEqual([r["name"] for r in layout.move_room(rid, 5)], ["Sauna", "Studio"])
        self.assertEqual([r["name"] for r in layout.remove_room(rid)], ["Sauna"])
        with self.assertRaises(layout.Refused):
            layout.rename_room(rid, "Gone")
        with self.assertRaises(layout.Refused):
            layout.add_room("   ")

    def test_a_rooms_colour(self):
        _, rid = layout.add_room("Keittiö")
        colour = lambda: layout.stored()[0].get("colour")  # noqa: E731
        edits.room(["colour", rid, "teal"])
        self.assertEqual(colour(), "teal")
        edits.room(["glyph", rid, "lamp"])                     # the icon alone leaves it
        self.assertEqual((colour(), layout.stored()[0]["glyph"]), ("teal", "lamp"))
        edits.room(["glyph", rid, "sofa", "red"])              # both in one change: one undo
        self.assertEqual((colour(), layout.stored()[0]["glyph"]), ("red", "sofa"))
        history.turn(None, True)
        self.assertEqual((colour(), layout.stored()[0]["glyph"]), ("teal", "lamp"))
        for args in (["colour", rid, "neon"], ["glyph", rid, "sofa", "#ff0000"]):
            with self.assertRaisesRegex(layout.Refused, "graphite"):
                edits.room(args)
        edits.room(["colour", rid])
        self.assertNotIn("colour", layout.stored()[0])

    def test_a_newer_homes_colour_stays(self):
        layout.save([{"id": "r1", "name": "Hall", "colour": "neon", "lights": []}])
        edits.room(["glyph", "r1", "sofa"])
        edits.room(["rename", "r1", "Aula"])
        self.assertEqual(layout.stored()[0]["colour"], "neon")

    def test_lights(self):
        _, rid = layout.add_room("Keittiö")
        layout.add_light(rid, "light.a")
        layout.add_light(rid, "light.b")
        layout.add_light(rid, "light.a")                       # already there: once
        ids = lambda rooms: [li["id"] for li in rooms[0]["lights"]]  # noqa: E731
        self.assertEqual(ids(layout.stored()), ["light.a", "light.b"])
        self.assertEqual(ids(layout.remove_light(rid, "light.a")), ["light.b"])
        self.assertEqual(ids(layout.add_light(rid, "light.a", 0)), ["light.a", "light.b"])     # the undo's place
        self.assertEqual(ids(layout.move_light(rid, "light.a", 1)), ["light.b", "light.a"])
        self.assertEqual(layout.rename_light(rid, "light.a", " Ikkuna ")[0]["lights"][1], {"id": "light.a", "name": "Ikkuna"})
        self.assertEqual(layout.rename_light(rid, "light.a", "")[0]["lights"][1], {"id": "light.a"})
        with self.assertRaises(layout.Refused):
            layout.add_light(rid, "switch.kahvinkeitin")         # lights only
        with self.assertRaises(layout.Refused):
            layout.rename_light(rid, "light.c", "C")

    def test_a_hand_edited_file_is_read_as_far_as_it_makes_sense(self):
        layout.ndsettings.update("home", {"rooms": [
            {"id": "r1", "name": "", "lights": [{"id": "light.a"}, {"id": "light.a"}, {"id": "switch.x"}, "light.b"]},
            {"id": "r1", "name": "Twice"}, "nonsense", {"name": "No id"}]})
        self.assertEqual(layout.stored(), [{"id": "r1", "name": "Group", "glyph": "house", "lights": [{"id": "light.a"}]}])


class Watch(unittest.TestCase):
    def test_whole_then_changes(self):
        w = watch.States()
        got = w.apply({"a": {"light.a": {"s": "on", "a": {"friendly_name": "A", "brightness": 255,
                                                          "supported_color_modes": ["brightness"]}}}})
        self.assertEqual(got, [{"type": "light", "id": "light.a", "name": "A", "state": "on", "on": True, "bright": 1.0,
                                "dimmable": True, "group": False, "members": [], "warm": None, "warmth": None,
                                "coloured": False, "rgb": None}])
        self.assertEqual(w.apply({"c": {"light.a": {"+": {"a": {"brightness": 128}}}}})[0]["bright"], 0.502)
        self.assertEqual(w.apply({"c": {"light.a": {"+": {"lc": 1.0, "a": {"effect": "none"}}}}}), [])   # unseen
        off = w.apply({"c": {"light.a": {"+": {"s": "off"}, "-": {"a": ["brightness"]}}}})[0]
        self.assertEqual((off["on"], off["bright"]), (False, 0.0))
        self.assertEqual(w.apply({"r": ["light.a"]}), [{"type": "gone", "id": "light.a"}])

    def test_groups_and_switches(self):
        self.assertTrue(ha.light("light.g", "on", {"group_entities": ["light.a"]})["group"])
        self.assertTrue(ha.light("light.g", "on", {"entity_id": ["light.a"]})["group"])
        self.assertFalse(ha.light("light.s", "on", {"supported_color_modes": ["onoff"]})["dimmable"])

    def test_a_groups_lights_are_followed(self):
        class Conn:
            sent, msgs = [], [
                {"id": 1, "type": "event", "event": {"a": {"light.g": {"s": "on", "a": {
                    "brightness": 176, "group_entities": ["light.a", "light.b", "switch.x"]}}, "light.a": {"s": "on"}}}},
                {"id": 2, "type": "event", "event": {"a": {"light.b": {"s": "on", "a": {"brightness": 255}}}}}]

            def send(self, m):
                self.sent.append(m)

            def recv(self):
                if not self.msgs:
                    raise watch.ws.Closed("end")
                return self.msgs.pop(0)

            def close(self):
                pass
        printed, conn = [], Conn()
        with mock.patch.object(watch, "connect", lambda: conn), mock.patch.object(watch, "out", printed.append):
            with self.assertRaises(watch.ws.Closed):
                watch.session(["light.a", "light.g"])
        self.assertEqual([m["entity_ids"] for m in conn.sent], [["light.a", "light.g"], ["light.b"]])
        self.assertEqual([m["id"] for m in conn.sent], [1, 2])
        self.assertIn("light.b", [m.get("id") for m in printed])


GROUPS_QML = """
import QtQuick
import Quickshell
import "%s" as Groups
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const l = (on, bright, more) => Object.assign({ on: on, state: on ? "on" : "off", bright: bright, dimmable: true, members: [] }, more)
            const lights = { globe: l(true, 0.6), lamp: l(true, 1), ceiling: l(false, 0), away: l(false, 0, { state: "unavailable" }),
                plug: l(true, 1, { dimmable: false }),
                room: l(true, 0.6, { members: ["globe", "lamp", "ceiling", "away", "plug", "unknown"] }),
                off: l(true, 0.6, { members: ["ceiling"] }), blind: l(true, 0.3, { members: ["unknown"] }),
                house: l(true, 0.1, { members: ["room", "lamp"] }), loop: l(true, 0.2, { members: ["loop"] }) }
            const b = id => { const s = Groups.shown(lights, id); return [s.on, Math.round(s.bright * 100)] }
            console.warn("RESULT " + JSON.stringify({ globe: b("globe"), room: b("room"), off: b("off"), blind: b("blind"),
                house: b("house"), loop: b("loop"), none: Groups.shown(lights, "nope"), reached: Groups.reached(lights, ["off", "globe"]) }))
            Qt.quit()
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Groups(unittest.TestCase):
    def test_shown(self):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(GROUPS_QML % (Path(__file__).resolve().parent / "app/Groups.js").as_uri())
            run = subprocess.run(["qs", "-p", str(shell)], env=dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1"),
                                 capture_output=True, text=True, timeout=30)
        found = re.search(r"RESULT (\{.*\})", run.stdout + run.stderr)
        self.assertTrue(found, run.stdout + run.stderr)
        self.assertEqual(json.loads(found.group(1)), {
            "globe": [True, 60], "room": [True, 80], "off": [False, 0], "blind": [True, 30],     # blind: Home Assistant's
            "house": [True, 80], "loop": [True, 20], "none": None, "reached": ["off", "ceiling", "globe"]})


if __name__ == "__main__":
    unittest.main()
