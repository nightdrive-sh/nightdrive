#!/usr/bin/env python3
"""The chips under a page's title (#5128): `.github/ci/check.py --test plugins/home/chips_test.py`.
- The row in home.json: what a chip may be, a newer Home's kept whole, the edits and their undo.
- Claude's tools: a chip read and changed as the pages are, and nothing that tells whether anyone is home without
  Access's Presence choice, the alarm panel (armed away) among it.
- What a chip says and which need a look (app/Chips.js), and the lines they make, run in Quickshell.
- The whole window offscreen (drag_test's): the row centred, the keys to it, along it and back, a drag, a click that
  switches nothing.
The settings live in a throwaway home; nothing reaches a real Home Assistant."""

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
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "lib"))
import blocks  # noqa: E402
import chips  # noqa: E402
import claude  # noqa: E402
import edits  # noqa: E402
import ha  # noqa: E402
import history  # noqa: E402
import layout  # noqa: E402
import layout_test  # noqa: E402
from drag_test import run_window  # noqa: E402
from layout import Refused  # noqa: E402

NEWER = [{"id": "n1", "entity": "weather.home", "depth": 3}, {"id": "n2", "template": "{{ 1 }}"}]


class Edits(layout_test.Base):
    def row(self, rid="study"):
        return self.page(rid).get("chips")

    def test_the_words(self):
        start = layout.stored()
        _, a = edits.chip(["add", "study", "sensor.outdoor"])
        _, b = edits.chip(["add", "study", "alarm_control_panel.house"])
        _, c = edits.chip(["add", "study", "lock.front_door"])
        edits.chip(["rename", "study", a, "  Out  side "])
        edits.chip(["glyph", "study", c, "key"])
        edits.chip(["move", "study", c, "0"])
        self.assertEqual(self.row(), [{"id": c, "entity": "lock.front_door", "glyph": "key"},
                                      {"id": a, "entity": "sensor.outdoor", "name": "Out side"}, {"id": b, "entity": "alarm_control_panel.house"}])
        edits.chip(["rename", "study", a])
        edits.chip(["glyph", "study", c, ""])
        self.assertEqual([set(x) for x in self.row()], [{"id", "entity"}] * 3)
        edits.chip(["remove", "study", a])
        self.assertEqual([x["id"] for x in self.row()], [c, b])
        history.turn(None, True)
        self.assertEqual([x["id"] for x in self.row()], [c, a, b])
        for cid in (a, b, c):
            edits.chip(["remove", "study", cid])
        self.assertEqual(layout.stored(), start)           # none left: no key either

    def test_refused(self):
        edits.chip(["add", "study", "lock.front_door"])
        cid, before = self.row()[0]["id"], layout.stored()
        for args in (["add", "study", "light.hall"], ["add", "study", "lock.a b"], ["add", "nowhere", "lock.a"], ["add", "study"], [],
                     ["rename", "study", "nope", "x"], ["glyph", "study", cid, "<b>"], ["move", "study", cid, "x"], ["remove", "hall", cid]):
            with self.assertRaises(Refused, msg=args):
                edits.chip(args)
        self.assertEqual(layout.stored(), before)

    def test_limit_refuses_and_never_cuts(self):
        layout.save([{"id": "r", "name": "R", "chips": [{"entity": f"sensor.s{i}"} for i in range(chips.MAX_CHIPS + 3)]}])
        self.assertEqual(len(self.row("r")), chips.MAX_CHIPS + 3)
        with self.assertRaises(Refused):
            edits.chip(["add", "r", "sensor.more"])

    def test_kept_as_it_came(self):
        layout.ndsettings.update("home", {"rooms": [
            {"id": "r", "name": "R", "chips": [*NEWER, {"entity": "lock.a", "glyph": 4, "name": " ", "later": 1}, {"id": "n1", "entity": "lock.a"}, "no"]},
            {"id": "q", "name": "Q", "chips": []}, {"id": "p", "name": "P", "chips": "no"}]})
        row = self.row("r")
        self.assertEqual(row[:2], NEWER)
        self.assertEqual({k: v for k, v in row[2].items() if k != "id"}, {"entity": "lock.a", "later": 1})
        self.assertEqual(len({c["id"] for c in row}), 4)
        self.assertEqual(row, self.row("r"))               # ids worked out the same each time
        self.assertEqual([self.row("q"), self.row("p")], [None, None])
        edits.chip(["add", "r", "lock.b"])
        self.assertEqual(self.row("r")[:4], row)

    def test_the_other_edits_leave_it(self):
        edits.chip(["add", "kitchen", "lock.front_door"])
        row = self.row("kitchen")
        edits.section(["add", "kitchen", "Doors"])
        edits.light(["remove", "kitchen", "light.kitchen_window"])
        edits.room(["rename", "kitchen", "K"])
        self.assertEqual(self.row("kitchen"), row)

    def test_listed_to_add(self):
        kinds = {d["id"]: d["type"] for d in ha.devices(self.things().connect())}
        self.assertEqual((kinds["alarm_control_panel.house"], kinds["lock.front_door"]), ("chip", "lock"))
        self.assertNotIn("chip", blocks.TYPES)


class Claudes(layout_test.Base):
    def test_read_and_changed(self):
        edits.chip(["add", "study", "sensor.outdoor"])
        edits.chip(["add", "hall", "lock.front_door"])
        cid = self.page("study")["chips"][0]["id"]
        shown = self.run_("show")
        self.assertEqual(next(r for r in shown["rooms"] if r["id"] == "study")["chips"], [{"id": cid, "entity": "sensor.outdoor"}])
        self.assertEqual(shown["chips"]["takes"], chips.DOMAINS)
        before = layout.stored()
        self.set(pages=[{"id": "study", "chips": [{"entity": "alarm_control_panel.house", "name": "Alarm", "glyph": "shield"}, {"id": cid, "entity": "sensor.outdoor"}]}])
        self.assertEqual([c["entity"] for c in self.page("study")["chips"]], ["alarm_control_panel.house", "sensor.outdoor"])
        self.assertEqual(self.page("hall"), before[1])
        history.turn(None, True)
        self.assertEqual(layout.stored(), before)
        self.set(pages=[{"id": "study", "name": "Office"}])                  # a key left out stays
        self.assertEqual(len(self.page("study")["chips"]), 1)
        self.set(pages=[{"id": "study", "chips": None}])
        self.assertNotIn("chips", self.page("study"))

    def test_refused_with_every_problem(self):
        edits.chip(["add", "hall", "lock.front_door"])
        other = self.page("hall")["chips"][0]["id"]
        said = self.refused(pages=[{"id": "study", "chips": [
            {"entity": "light.hall"}, {"entity": "sensor.nothing"}, {"entity": "lock.front_door", "glyph": "no-such"},
            {"id": other, "entity": "lock.front_door"}, {"entity": "lock.front_door", "width": 2}, 7]}])
        for part in ("chip 1: a chip takes one entity", "no sensor.nothing", "no icon 'no-such'", f"no chip '{other}'", "no key 'width'", "chip 6: a chip is an object"):
            self.assertIn(part, said)
        self.assertIn("chips is a list", self.refused(pages=[{"id": "study", "chips": "x"}]))
        self.assertIn("at most", self.refused(pages=[{"id": "study", "chips": [{"entity": "lock.front_door"}] * 21}]))

    def test_a_newer_homes_stays(self):
        rooms = layout.stored()
        rooms[2]["chips"] = [NEWER[0], {"id": "c1", "entity": "lock.front_door", "later": 2}]
        layout.save(rooms)
        kept = {"id": "n1", "kept": claude.NEWER}
        self.assertEqual(next(r for r in self.run_("show")["rooms"] if r["id"] == "study")["chips"][0], kept)
        self.assertIn("must stay", self.refused(pages=[{"id": "study", "chips": []}]))
        self.assertIn("must stay", self.refused(pages=[{"id": "study", "chips": None}]))
        self.assertIn("only the user", self.refused(remove=["study"]))
        self.assertIn("not changed", self.refused(pages=[{"id": "study", "chips": [{**kept, "name": "x"}]}]))
        self.set(pages=[{"id": "study", "chips": [{"id": "c1", "entity": "lock.front_door", "name": "Front"}, kept]}])
        self.assertEqual(self.page("study")["chips"], [{"id": "c1", "entity": "lock.front_door", "name": "Front", "later": 2}, NEWER[0]])


class Presence(layout_test.Base):
    limited = True

    def test_the_alarm_and_the_eye_are_kept(self):
        for eid in ("alarm_control_panel.house", "binary_sensor.hall_eye", "lock.front_door"):
            edits.chip(["add", "study", eid])
        edits.chip(["rename", "study", self.page("study")["chips"][0]["id"], "Armed away"])
        row = next(r for r in self.run_("show")["rooms"] if r["id"] == "study")["chips"]
        ids = [c["id"] for c in self.page("study")["chips"]]
        self.assertEqual(row, [{"id": ids[0], "kept": claude.HIDDEN}, {"id": ids[1], "kept": claude.HIDDEN}, {"id": ids[2], "entity": "lock.front_door"}])
        self.assertNotIn("alarm", json.dumps(claude.devices(self.things(), "house")))
        self.assertIn("must stay", self.refused(pages=[{"id": "study", "chips": [row[2]]}]))
        before = self.page("study")["chips"]
        self.set(pages=[{"id": "study", "chips": [row[2], row[0], row[1]]}])
        self.assertEqual(self.page("study")["chips"], [before[2], before[0], before[1]])

    def test_not_added_nor_told_apart(self):
        def add(eid, **more):
            return self.refused(pages=[{"id": "hall", "chips": [{"entity": eid, **more}]}]).replace(eid, "X")
        self.assertEqual({add("alarm_control_panel.house"), add("binary_sensor.hall_eye"), add("alarm_control_panel.none")}, {add("binary_sensor.none")})
        self.assertIn("Give it another", add("binary_sensor.back_door", name="Someone home"))

    def test_with_the_choice_it_shows(self):
        edits.chip(["add", "study", "alarm_control_panel.house"])
        os.environ["NIGHTDRIVE_MCP_OPTIONS"] = '{"presence": true}'          # Base's patch puts it back
        self.assertIn("alarm_control_panel.house", json.dumps(self.run_("show")))
        self.assertIn('"type": "chip"', json.dumps(claude.devices(self.things(), "alarm")))


WORDS_QML = """
import QtQuick
import Quickshell
import "%(app)s/Chips.js" as Chips
import "%(app)s/Page.js" as Page
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const t = (domain, state, more) => Object.assign({ domain: domain, state: state, ok: true }, more)
            const seen = {}
            const all = %(things)s
            for (const k in all) { const x = all[k]; seen[k] = [Chips.value(x), Chips.cares(x), Chips.glyph(x, x ? x.domain : "lock")] }
            const room = { id: "r", lights: [], chips: [{ id: "a", entity: "lock.a" }, { id: "b", entity: "weather.b" }, { id: "c" }],
                           sections: [{ id: "s", blocks: [{ id: "a", type: "lock", entity: "lock.x" }] }] }
            const types = { lock: { domains: ["lock"] } }
            console.warn("RESULT " + JSON.stringify({ seen: seen, followed: Page.followed(types, [room], ["lock"]),
                places: Page.places(types, room, {}).map(p => p.key),
                lines: [Chips.lines([50, 50], 200, 30, 8), Chips.lines([90, 90, 40], 200, 30, 8), Chips.lines([300], 200, 30, 8), Chips.lines([], 200, 30, 8)]
                    .map(l => l.map(p => p.x + "," + p.y).join(" ")) }))
            Qt.quit()
        }
    }
}
"""


def thing(eid, state, **attrs):
    import things
    return things.thing(eid, state, attrs)


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Words(unittest.TestCase):
    def test_what_they_say_and_which_need_a_look(self):
        def binary(kind, state="on"):
            return thing("binary_sensor.a", state, device_class=kind)
        all_ = {
            "warm": (thing("sensor.a", "21.44", unit_of_measurement="°C"), ["21.4°", False]),
            "damp": (thing("sensor.a", "41", unit_of_measurement="%"), ["41 %", False]),
            "battery low": (thing("sensor.a", "15", unit_of_measurement="%", device_class="battery"), ["15 %", True]),
            "battery": (thing("sensor.a", "16", unit_of_measurement="%", device_class="battery"), ["16 %", False]),
            "heating": (thing("climate.a", "heat", current_temperature=20.6), ["20.6°", False, "thermometer"]),
            "heating blind": (thing("climate.a", "off"), ["Off", False]),
            "locked": (thing("lock.a", "locked"), ["Locked", False, "lock"]),
            "unlocked": (thing("lock.a", "unlocked"), ["Unlocked", True, "lock-open"]),
            "jammed": (thing("lock.a", "jammed"), ["Jammed", True]),
            "lock away": (thing("lock.a", "unavailable"), ["Unavailable", False]),
            "lock unknown": (thing("lock.a", "unknown"), ["Unknown", False]),
            "not come": (None, ["…", False]),
            "garage": (thing("cover.a", "open", device_class="garage"), ["Open", True]),
            "garage shut": (thing("cover.a", "closed", device_class="garage"), ["Closed", False]),
            "blinds": (thing("cover.a", "open", device_class="blind", current_position=60), ["60 % open", False]),
            "a gate by its name": (thing("cover.back_gate", "open"), ["Open", True]),
            "no class": (thing("cover.a", "open"), ["Open", False]),
            "door": (binary("door"), ["Open", True, "door-open"]), "door shut": (binary("door", "off"), ["Closed", False, "door-closed"]),
            "smoke": (binary("smoke"), ["Smoke", True]), "leak": (binary("moisture"), ["Wet", True]), "dry": (binary("moisture", "off"), ["Dry", False]),
            "motion": (binary("motion"), ["Motion", False]), "online": (binary("connectivity"), ["Connected", False]),
            "disarmed": (thing("alarm_control_panel.a", "disarmed"), ["Disarmed", False, "shield"]),
            "armed": (thing("alarm_control_panel.a", "armed_away"), ["Armed away", False, "shield-check"]),
            "alarm": (thing("alarm_control_panel.a", "triggered"), ["Alarm", True, "siren"]),
        }
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(WORDS_QML % {"app": (HERE / "app").as_uri(), "things": json.dumps({k: v[0] for k, v in all_.items()})})
            run = subprocess.run(["qs", "-p", str(shell)], env=dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1"),
                                 capture_output=True, text=True, timeout=30)
        found = re.search(r"RESULT (\{.*\})", run.stdout + run.stderr)
        self.assertTrue(found, run.stdout + run.stderr)
        got = json.loads(found.group(1))
        for k, (_, want) in all_.items():
            self.assertEqual(got["seen"][k][:len(want)], want, k)
        self.assertEqual(got["followed"], ["lock.a", "lock.x"])
        self.assertEqual(got["places"], ["c:a", "c:b", "c:c", "a"])          # a block of the same id is another place
        self.assertEqual(got["lines"], ["46,0 104,0", "6,0 104,0 80,38", "0,0", ""])


ROOMS = [
    {"id": "home", "name": "Home", "lights": [{"id": "light.a"}], "chips": [
        {"id": "h1", "entity": "sensor.t"}, {"id": "h2", "entity": "lock.front"}, {"id": "h3", "entity": "lock.back", "name": "Back"}]},
    {"id": "bare", "name": "Bare", "lights": [{"id": "light.a"}]},
    {"id": "alone", "name": "Alone", "lights": [], "chips": [{"id": "h1", "entity": "lock.front"}]},
]

DRIVER = r"""
    Timer { running: true; interval: 100; onTriggered: tc.go() }
    TestCase {
        id: tc; when: false; name: "chips"; parent: content.parent
        property var out: ({})
        property point last
        function until(f) { for (let i = 0; i < 200 && !f(); i++) wait(30); return !!f() }
        function go() {
            try { steps() } catch (e) { out.error = String(e) + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        function row() { return (page.room.chips || []).map(c => c.id).join(" ") }
        function is(want) { until(() => row() === want); wait(150); return row() }
        function face(id) { return page.placed["c:" + id] }
        function to(x, y) { last = Qt.point(x, y); mouseMove(parent, x, y, 20, Qt.LeftButton) }
        function grab(id) { const f = face(id), p = f.mapToItem(parent, 10, 15); mousePress(parent, p.x, p.y); to(p.x + 10, p.y + 1); to(p.x + 22, p.y + 2) }
        function key(k, mods) { keyClick(k, mods || Qt.NoModifier); wait(60); return page.key }
        function steps() {
            until(() => store.loaded && page.places.length)
            win.pickRoom("home"); wait(200)
            const th = (id, state) => ({ id: id, domain: id.split(".")[0], name: id, state: state, ok: true, careful: false, value: 21.4, unit: "°C" })
            store.things.states = { "sensor.t": th("sensor.t", "21.4"), "lock.front": th("lock.front", "locked"), "lock.back": th("lock.back", "unlocked") }
            wait(150)
            out.first = page.key                                      // the page comes with its first block picked
            const left = face("h1").mapToItem(page, 0, 0).x, end = face("h3").mapToItem(page, face("h3").width, 0).x
            out.centred = Math.abs((left + end) / 2 - page.width / 2) <= 1
            out.values = ["h1", "h2", "h3"].map(id => face(id).value + (face(id).cares ? "!" : "")).join(" ")
            keys.forceActiveFocus(); win.inPage = true
            page.goTo("light.a")
            out.up = key(Qt.Key_Up)
            page.goTo("c:h1")
            out.along = [key(Qt.Key_Right), key(Qt.Key_Right), key(Qt.Key_Right), key(Qt.Key_Left)].join(" ")
            key(Qt.Key_Return); key(Qt.Key_Space); key(Qt.Key_Right, Qt.ShiftModifier)
            out.pressed = store.things.queue.length + " " + Object.keys(store.things.busy).length
            page.goTo("c:h2")
            key(Qt.Key_Left, Qt.AltModifier); out.moved = is("h2 h1 h3"); out.movedKey = page.key
            out.down = key(Qt.Key_Down)
            // The menus: a chip has no section, and no card's width
            page.goTo("c:h2")
            out.menu = edits.rows().map(r => r.text).slice(0, 4).join(" ")
            edits.widen(null); out.wide = edits.asking
            key(Qt.Key_D); out.removed = is("h1 h3")
            keyClick(Qt.Key_Z, Qt.ControlModifier); out.undone = is("h2 h1 h3"); out.backTo = page.key
            // The mouse: a click picks and does nothing, a drag moves, far from the row it doesn't
            let p = face("h3").mapToItem(parent, 10, 15); mouseClick(parent, p.x, p.y); wait(60)
            out.click = page.key + " " + store.things.queue.length + " " + blockDrag.active
            grab("h3"); p = face("h2").mapToItem(parent, 3, 15); to(p.x + 2, p.y); to(p.x, p.y)
            out.mark = page.mark !== null && !page.mark.frame
            mouseRelease(parent, last.x, last.y); out.dragged = is("h3 h2 h1")
            grab("h3"); to(last.x, last.y + 150); out.far = blockDrag.target === null; mouseRelease(parent, last.x, last.y); wait(200)
            out.still = row()
            grab("h1"); keyClick(Qt.Key_Escape); out.letGo = !blockDrag.active; mouseRelease(parent, last.x, last.y)
            const top = () => page.placed[Page.sectionKey(page.sections[0])].mapToItem(page.ground, 0, 0).y
            out.room = top()
            win.pickRoom("bare"); wait(200); out.bare = top()
            win.pickRoom("alone"); wait(200); out.alone = page.key + " " + page.places.length
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Window(unittest.TestCase):
    def test_keys_and_mouse(self):
        layout.save(json.loads(json.dumps(ROOMS)))
        got, log = run_window(DRIVER)
        self.assertTrue(got, log[-4000:])
        up = got.pop("up")
        self.assertIn(up, ("c:h1", "c:h2", "c:h3"))                           # the nearest over the block's middle
        self.assertEqual(got, {
            "first": "light.a", "centred": True, "values": "21.4° Locked Unlocked!", "along": "c:h2 c:h3 c:h3 c:h2", "pressed": "0 0",
            "moved": "h2 h1 h3", "movedKey": "c:h2", "down": "light.a", "menu": "Name… Icon… Remove Add…", "wide": False, "removed": "h1 h3",
            "undone": "h2 h1 h3", "backTo": "c:h2", "click": "c:h3 0 false", "mark": True, "dragged": "h3 h2 h1", "far": True, "still": "h3 h2 h1",
            "letGo": True, "room": 46, "bare": 0, "alone": "c:h1 1"}, log[-2000:])


if __name__ == "__main__":
    unittest.main()
