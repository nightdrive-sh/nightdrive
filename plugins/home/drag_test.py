#!/usr/bin/env python3
"""Blocks dragged (#5095, #5096): `.github/ci/check.py --test plugins/home/drag_test.py`.
- `block send`: a block to another room's page, a light's place among the rooms' lights with it, one undo for both.
- The whole window (app/shell.qml) offscreen with QtTest's mouse: a light to another place among rows and among cards,
  into another section, onto a closed one's heading, onto a room in the sidebar; a click is still a click, Esc lets go,
  and a slider keeps its own drag.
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

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "lib"))
import edits  # noqa: E402
import history  # noqa: E402
import layout  # noqa: E402


def light(bid, eid, **more):
    return {"id": bid, "type": "light", "entity": eid, **more}


def lights(*ids):
    return [{"id": "light." + i} for i in ids]


ROOMS = [
    {"id": "rows", "name": "Rows", "lights": [{"id": "light.a", "name": "Window"}, *lights("b", "c")]},
    {"id": "cards", "name": "Cards", "lights": lights("d", "e", "f", "g"), "sections": [
        {"id": "s1", "view": "cards", "blocks": [light("d1", "light.d"), light("e1", "light.e", glyph="lamp"), light("f1", "light.f")]},
        {"id": "s2", "title": "More", "blocks": [light("g1", "light.g"), {"id": "all", "type": "lights"}]},
        {"id": "s3", "title": "Shut", "closed": True, "blocks": [{"id": "l1", "type": "lock", "entity": "lock.front"}]}]},
    {"id": "hall", "name": "Hall", "lights": lights("h")},
]


def put_rooms():
    layout.save(json.loads(json.dumps(ROOMS)))


def page(rid):
    return next(r for r in layout.stored() if r["id"] == rid)


def own(rid):
    return [li["id"][6:] for li in page(rid)["lights"]]


def blocks_of(rid):
    return [[b.get("entity", b["type"]).split(".")[-1] for b in s["blocks"]] for s in page(rid)["sections"]]


class Send(unittest.TestCase):
    def setUp(self):
        put_rooms()

    def send(self, *args):
        before = layout.stored()
        edits.block(["send", *args])
        after = layout.stored()
        history.turn(None, True)
        self.assertEqual(layout.stored(), before)          # one undo, both rooms
        history.turn(None, False)
        self.assertEqual(layout.stored(), after)

    def test_between_pages_of_lights(self):
        self.send("rows", "light.a", "hall")
        self.assertEqual((own("rows"), page("hall")["lights"]), (["b", "c"], [{"id": "light.h"}, {"id": "light.a", "name": "Window"}]))
        self.assertNotIn("sections", page("rows"))
        self.assertNotIn("sections", page("hall"))

    def test_into_sections_and_out(self):
        self.send("rows", "light.a", "cards")
        self.assertEqual(blocks_of("cards")[2], ["front", "a"])
        self.assertEqual((own("rows"), own("cards")), (["b", "c"], ["d", "e", "f", "g", "a"]))
        self.assertEqual(page("cards")["sections"][2]["blocks"][1]["name"], "Window")
        self.send("cards", "d1", "hall")
        self.assertEqual((own("cards"), own("hall")), (["e", "f", "g", "a"], ["h", "d"]))

    def test_an_icon_goes_along(self):
        self.send("cards", "e1", "hall")
        self.assertEqual(blocks_of("hall"), [["h", "e"]])
        self.assertEqual(page("hall")["sections"][0]["blocks"][1]["glyph"], "lamp")

    def test_what_else_it_says_goes_along(self):
        sections = json.loads(json.dumps(ROOMS))
        sections[1]["sections"][0]["blocks"][0].update(width=3, future="x")
        layout.save(sections)
        self.send("cards", "d1", "hall")
        block = page("hall")["sections"][0]["blocks"][1]
        self.assertEqual((block["width"], block["future"], own("hall")), (3, "x", ["h", "d"]))

    def test_what_isnt_a_light(self):
        self.send("cards", "l1", "hall")
        self.assertEqual((blocks_of("cards")[2], blocks_of("hall"), own("hall")), ([], [["h", "front"]], ["h"]))

    def test_there_already(self):
        edits.block(["add", "cards", "s1", "light", "light.h"])            # the hall's, only shown here
        shown = page("cards")["sections"][0]["blocks"][-1]["id"]
        self.send("cards", shown, "rows")                                  # stays the hall's
        self.assertEqual((own("hall"), own("rows"), blocks_of("rows")), (["h"], ["a", "b", "c"], [["a", "b", "c", "h"]]))
        edits.block(["add", "cards", "s1", "light", "light.a"])
        self.send("rows", page("rows")["sections"][0]["blocks"][0]["id"], "cards")       # isn't shown there twice
        self.assertEqual((sum(s.count("a") for s in blocks_of("cards")), own("rows")), (1, ["b", "c"]))
        self.assertIn("a", own("cards"))

    def test_refused(self):
        before = layout.stored()
        for args in (["cards", "all", "hall"], ["cards", "d1", "cards"], ["cards", "d1", "nowhere"], ["rows", "light.z", "hall"], ["cards", "d1"]):
            with self.assertRaises(layout.Refused, msg=args):
                edits.block(["send", *args])
        self.assertEqual(layout.stored(), before)


DRIVER = r"""
    Timer { running: true; interval: 100; onTriggered: tc.go() }
    TestCase {
        id: tc; when: false; name: "drag"; parent: content.parent
        property var out: ({})
        property point last
        // Every step waits for what it needs, never for a time: on a busy machine any time is too short (#5686). What
        // doesn't come ends the run there, named, or each step after it would wait its time out too
        function until(f, what) {
            for (const end = Date.now() + 30000; !f(); wait(30)) if (Date.now() > end) throw new Error("never came: " + (what ? what() : "see the line"))
        }
        // The edits done, the file read again after them, and the page still for a while (a block's height glides 120 ms)
        function calm() {
            let was = "", same = 0
            until(() => {
                const now = JSON.stringify([page.laidOut(), page.chipsLaidOut(), page.key, page.view.contentY])
                same = now === was && store.loaded && !store.caller.running && !store.queue.length && !store.reread.running ? same + 1 : 0
                was = now
                return same >= 5
            }, () => "a page that is still")
        }
        function menuGone() { until(() => !edits.asking && keys.activeFocus, () => "the menu closed") }
        function names() { return page.sections.map(s => s.blocks.map(b => (b.entity || b.type).split(".").pop()).join(" ")).join(" | ") }
        // The blocks are made anew after a change: laid out before the next drag
        function is(want) { until(() => names() === want, () => want + ", but " + names()); calm(); return names() }
        function to(x, y) { last = Qt.point(x, y); mouseMove(parent, x, y, 20, Qt.LeftButton) }
        function face(key) { return page.faceOf(page.places.find(p => p.key === key)) }
        // A point of an item, as shares of its width and height
        function spot(item, x, y) { return item.mapToItem(parent, item.width * x, item.height * y) }
        function grab(key) {
            const p = spot(face(key), 0.2, 0.5)
            mousePress(parent, p.x, p.y)
            to(p.x + 8, p.y + 2); to(p.x + 16, p.y + 4); to(p.x + 24, p.y + 4)
        }
        function drop() { mouseRelease(parent, last.x, last.y) }
        function drag(key, over, x, y) { grab(key); const p = spot(over, x, y); to(p.x, p.y - 3); to(p.x, p.y); const t = blockDrag.target; drop(); return t }
        function named(item, test) { if (test(item)) return item; for (const k of item.children) { const f = named(k, test); if (f) return f } return null }
        function roomRow(id) { return named(sidebar, i => i.row && i.modelData && i.modelData.id === id).row }
        function go() {
            try { steps() } catch (e) { out.error = String(e) + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        function show(id) { win.pickRoom(id); calm() }
        function steps() {
            until(() => store.loaded && page.places.length)
            show("rows")
            out.start = names()
            drag("light.a", face("light.c"), 0.2, 0.8)
            out.down = is("b c a")
            out.kept = !page.room.sections && page.key
            drag("light.a", face("light.b"), 0.2, 0.2)
            out.up = is("a b c")
            // ⌥↑ ⌥↓: the same a step at a time, a group in the sidebar too (#5136: ⌘ + an arrow is the desktop's)
            page.goTo("light.a"); keys.forceActiveFocus(); win.inPage = true
            keyClick(Qt.Key_Down, Qt.AltModifier); out.keyDown = is("b a c")
            keyClick(Qt.Key_Up, Qt.AltModifier); out.keyUp = is("a b c")
            keyClick(Qt.Key_Down, Qt.MetaModifier); calm(); out.keyDesk = names()
            const order = () => store.rooms.map(r => r.id).join(" "), was = order()
            win.inPage = false
            keyClick(Qt.Key_Down, Qt.AltModifier); until(() => order() !== was); out.groupDown = order()
            keyClick(Qt.Key_Up, Qt.AltModifier); until(() => order() === was); out.groupUp = order() === was
            win.inPage = true; calm()
            // Over its own place, and let go with Esc: nothing
            grab("light.b"); out.nowhere = blockDrag.target === null && blockDrag.active; drop()
            grab("light.b"); let p = spot(face("light.c"), 0.2, 0.9); to(p.x, p.y)
            out.aimed = blockDrag.target !== null && page.mark !== null
            keyClick(Qt.Key_Escape); out.letGo = !blockDrag.active && page.mark === null; drop()
            calm()
            out.still = names()
            // Let go from another field too, and no ⌘ key acts on the picked block meanwhile
            claude.visible = true; claude.focusForward(); until(() => !keys.activeFocus); calm()
            out.elsewhere = !keys.activeFocus
            grab("light.b"); p = spot(face("light.c"), 0.2, 0.9); to(p.x, p.y)
            keyClick(Qt.Key_Backspace, Qt.ControlModifier); out.held = blockDrag.active
            keyClick(Qt.Key_Escape); out.letGoThere = !blockDrag.active; drop()
            claude.visible = Qt.binding(() => win.claudeShown)
            calm()
            out.stillThere = names()
            // Onto a room
            grab("light.a"); p = spot(roomRow("cards"), 0.5, 0.5); to(p.x, p.y)
            out.over = sidebar.dropId; drop()
            out.sent = is("b c")
            out.said = toast.text
            toast.act()
            out.undone = is("a b c")
            grab("light.a"); p = spot(roomRow("rows"), 0.5, 0.5); to(p.x, p.y); out.ownRoom = blockDrag.target === null; drop()

            // A right click opens the menu at the pointer and switches nothing (#5099)
            store.lights = { "light.b": { id: "light.b", name: "B", on: false, state: "off", bright: 0, dimmable: true, members: [] } }
            calm()
            p = spot(face("light.b"), 0.1, 0.5); mouseClick(parent, p.x, p.y, Qt.RightButton)
            until(() => edits.asking)
            out.rightClick = [store.lights["light.b"].on, edits.asking, page.key].join(" ")
            keyClick(Qt.Key_Escape); menuGone()
            // With the keys in the sidebar the picked block isn't lit (#5099)
            win.inPage = false; calm()
            out.unlit = face("light.b").highlighted
            win.inPage = true

            show("cards")
            out.cards = names()
            drag("d1", face("f1"), 0.9, 0.5)
            out.right = is("e f d | g lights | front")
            drag("d1", face("e1"), 0.1, 0.5)
            out.left = is("d e f | g lights | front")
            drag("d1", face("g1"), 0.5, 0.8)
            out.section = is("e f | g d lights | front")
            out.key = page.key
            const t = drag("d1", face("s:s3"), 0.5, 0.5)
            out.framed = t && t.mark && t.mark.frame
            out.shut = is("e f | g lights | front d")
            // A row among cards has their ground (#5099)
            store.edit(["block", "look", "cards", "e1", "row"]); until(() => page.sections[0].blocks[0].look === "row"); calm()
            out.grounded = String(face("e1").color) === String(face("f1").color) && face("e1").color.a > 0
            store.edit(["block", "look", "cards", "e1"]); until(() => !page.sections[0].blocks[0].look); calm()
            // A long slider has it among rows too, a plain row none
            show("rows")
            store.edit(["block", "look", "rows", "light.a", "slider"]); until(() => page.room.sections && page.sections[0].blocks[0].look === "slider"); calm()
            const a0 = page.sections[0].blocks[0].id, b0 = page.sections[0].blocks[1].id
            win.inPage = false; calm()          // nothing picked shows
            out.slid = face(a0).color.a > 0 && face(b0).color.a === 0
            win.inPage = true
            show("cards")
            // A card picked with the keys is lit; a click on the page's free space leaves it unlit, as its frame
            win.inPage = true; page.goTo("f1"); keys.forceActiveFocus(); keyClick(Qt.Key_Left); calm()
            const keyed = page.key, lit = face(keyed).highlighted
            p = spot(page, 0.5, 0.97); mouseClick(parent, p.x, p.y); calm()
            out.freeClick = [lit, face(keyed).highlighted].join(" ")
            // A card as wide as the page has above and below, not sides
            store.edit(["block", "width", "cards", "e1", "full"]); until(() => page.sections[0].blocks[0].width === "full"); calm()
            drag("f1", face("e1"), 0.8, 0.1)
            out.above = is("f e | g lights | front d")
            drag("f1", face("e1"), 0.1, 0.9)
            out.below = is("e f | g lights | front d")
            // A group stays in its room, but moves on its page
            grab("all"); p = spot(roomRow("hall"), 0.5, 0.5); to(p.x, p.y); out.groupRoom = blockDrag.target === null; drop()
            drag("all", face("g1"), 0.5, 0.2)
            out.group = is("e f | lights g | front d")
            // A click picks, and starts no drag
            p = spot(face("g1"), 0.2, 0.5); mouseClick(parent, p.x, p.y)
            out.click = page.key + " " + blockDrag.active
            // A slider keeps its drag
            store.lights = { "light.g": { id: "light.g", name: "G", on: true, state: "on", bright: 0.2, dimmable: true, members: [] } }
            until(() => named(face("g1"), i => i.sendEvery !== undefined)); calm()
            const bar = named(face("g1"), i => i.sendEvery !== undefined)
            p = spot(bar, 0.2, 0.5); mousePress(parent, p.x, p.y)
            let moved = false
            for (let i = 1; i < 6; i++) { to(p.x + 20 * i, p.y + 8 * i); moved = moved || blockDrag.active }
            drop()
            out.slider = !moved && store.lights["light.g"].bright > 0.3
        }
    }
}
"""


PREVIEW = "import QtQuick\nItem { property var c; signal dismissed(); function open(list, i) {} }\n"


def run_window(driver, width=None, imports="", change=lambda shell: shell):
    """The whole window (app/shell.qml) offscreen with DRIVER's TestCase, WIDTH px wide (offscreen it keeps the size it
    starts with), IMPORTS among its own, its text CHANGEd, and what it printed as RESULT, with the log"""
    with tempfile.TemporaryDirectory() as tmp:
        # The app among links of its own, so its paths (the kit, ../bin/nighthome) are as in the repo
        home = Path(tmp) / "plugins/home"
        (home / "app").mkdir(parents=True)
        (Path(tmp) / "config").symlink_to(HERE.parents[1] / "config")
        for name in ("bin", "lib"):
            (home / name).symlink_to(HERE / name)
        for f in (HERE / "app").iterdir():
            if f.name not in ("shell.qml", "kit"):
                (home / "app" / f.name).symlink_to(f.resolve())
        # The big preview is a layer over the screen, which offscreen has none of
        (home / "app/kit").mkdir()
        for f in (HERE / "app/kit").resolve().iterdir():
            if f.name != "AppImagePreview.qml":
                (home / "app/kit" / f.name).symlink_to(f)
        (home / "app/kit/AppImagePreview.qml").write_text(PREVIEW)
        shell = change((HERE / "app/shell.qml").read_text()).rstrip()
        if width:
            shell = shell.replace("implicitWidth: 860", f"implicitWidth: {width}", 1)
        (home / "app/shell.qml").write_text("import QtTest\n" + imports + shell[:-1].replace("    AppReload {}\n", "") + driver)
        run = subprocess.run(["qs", "-p", str(home / "app")], env=dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1"),
                             capture_output=True, text=True, timeout=240)
    log = run.stdout + run.stderr
    found = re.search(r"RESULT (\{.*\})", log)
    return (json.loads(found.group(1)) if found else None), log


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Window(unittest.TestCase):
    def test_dragged(self):
        put_rooms()
        got, log = run_window(DRIVER)
        self.assertTrue(got, log[-4000:])
        want = {"start": "a b c", "down": "b c a", "kept": "light.a", "up": "a b c", "nowhere": True, "aimed": True, "letGo": True, "still": "a b c",
                "keyDown": "b a c", "keyUp": "a b c", "keyDesk": "a b c", "groupDown": "cards rows hall", "groupUp": True,
                "elsewhere": True, "held": True, "letGoThere": True, "stillThere": "a b c", "above": "f e | g lights | front d", "below": "e f | g lights | front d",
                "over": "cards", "sent": "b c", "said": "Window is in Cards now", "undone": "a b c", "ownRoom": True,
                "cards": "d e f | g lights | front", "right": "e f d | g lights | front", "left": "d e f | g lights | front",
                "section": "e f | g d lights | front", "key": "d1", "framed": True, "shut": "e f | g lights | front d",
                "groupRoom": True, "group": "e f | lights g | front d", "click": "g1 false", "slider": True, "rightClick": "false true light.b", "unlit": False, "grounded": True, "slid": True, "freeClick": "true false"}
        self.assertEqual(got, want, log[-1500:])


if __name__ == "__main__":
    unittest.main()
