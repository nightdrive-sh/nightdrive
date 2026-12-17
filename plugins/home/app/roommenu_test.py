#!/usr/bin/env python3
"""The room's menu in Home's sidebar (PageEdits, #5101): `.github/ci/check.py --test plugins/home/app/roommenu_test.py`.
Its rows say what they do in a word or two, under the room's name as their heading ("Icon…", not "The room's icon…"),
and have no Move up / Move down: a drag and ⌥↑ ⌥↓ move a room, and ⌥↑ ⌥↓ (PageEdits.move) still ask the store for
the step RoomOrder.js gives. Icon… sets the icon and its colour in one edit, and leaves a colour it doesn't know
(#5127). Offscreen, with made-up rooms in the store's place."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

RUNNER = """
import QtQuick
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 600; implicitHeight: 500
        AppLook { id: look }
        QtObject {
            id: store
            property var rooms: [["kitchen", "Kitchen", "Down"], ["hall", "Hall", "Down"], ["study", "Study", "Up"]]
                .map(r => ({ id: r[0], name: r[1], group: r[2], lights: [] }))
            property var asked: []
            property var types: ({})
            property var looks: ({})
            property var palette: [{ name: "red", color: "#ff0000" }, { name: "teal", color: "#00ffff" }]
            function tintOf(r) { const p = palette.find(p => p.name === r.colour); return p ? p.color : "" }
            property QtObject things: QtObject { property var trusted: [] }
            function edit(args, done) { asked = asked.concat([args]) }
            function nameOf(room, thing) { return thing.name || thing.id }
        }
        Item {
            id: page
            property var room: store.rooms[1]
            property var place: null
            property var sections: []
            property Item face: page
            property Item menuButton: page
        }
        AppPrompt { id: prompt; c: look }
        AppToast { id: toast; c: look }
        IconPanel { id: icons; c: look }
        RoomLook { id: roomLook; c: look; store: store }
        ColourPanel { id: colours; c: look; store: store }
        PageEdits {
            id: edits
            anchors.fill: parent
            c: look; store: store; page: page; prompt: prompt; icons: icons; roomLook: roomLook; colours: colours; toast: toast
        }
        Timer {
            running: true; interval: 200
            onTriggered: {
                const out = {}
                try {
                    out.rows = edits.rows().map(r => [r.section, r.text, r.keys || ""])
                    store.asked = []; edits.move(-1); out.up = store.asked
                    store.asked = []; edits.move(1); out.down = store.asked
                    // Icon…: both in one edit, each only when another was picked
                    const look = pick => {
                        edits.rows().find(r => r.text === "Icon…").run()
                        const opened = [roomLook.title, roomLook.icon, roomLook.color, roomLook.visible]
                        store.asked = []; pick(); roomLook.answer()
                        return [opened, store.asked, roomLook.visible]
                    }
                    const room = colour => { page.room = Object.assign({}, store.rooms[1], { colour: colour, glyph: "sofa" }) }
                    room("teal"); out.recoloured = look(() => { roomLook.color = "#ff0000" })
                    out.cleared = look(() => { roomLook.color = "" })
                    out.both = look(() => { roomLook.icon = "lamp"; roomLook.color = "#ff0000" })
                    out.neither = look(() => {})
                    room("neon"); out.unknown = look(() => { roomLook.icon = "lamp" })
                    page.room = store.rooms[0]
                    store.asked = []; edits.move(-1); out.top = store.asked
                } catch (e) { out.error = String(e) + e.stack }
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class RoomMenu(unittest.TestCase):
    def test_menu_and_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            for f in HERE.iterdir():
                if f.name != "shell.qml" and not f.name.endswith("_test.py"):
                    (Path(tmp) / f.name).symlink_to(f.resolve())
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=40)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        self.assertIsNotNone(found, log[-3000:])
        self.maxDiff = None
        self.assertEqual(json.loads(found.group(1)), {
            "rows": [["Hall", "Add…", "n"], ["Hall", "Chip…", ""], ["Hall", "New section…", ""], ["Hall", "Rename…", "r"], ["Hall", "Icon…", ""],
                     ["Hall", "Heading in the sidebar…", ""], ["Hall", "Remove…", "d"]],
            # ⌥↑ ⌥↓: a step in the sidebar, under the heading of the place it comes to: the last of its heading's goes
            # first under the next one, the first out from under its own
            "up": [["room", "move", "hall", "0", "Down"]],
            "down": [["room", "move", "hall", "1", "Up"]],
            "recoloured": [["Hall", "sofa", "#00ffff", True], [["room", "colour", "hall", "red"]], False],
            "cleared": [["Hall", "sofa", "#00ffff", True], [["room", "colour", "hall", ""]], False],
            "both": [["Hall", "sofa", "#00ffff", True], [["room", "glyph", "hall", "lamp", "red"]], False],
            "neither": [["Hall", "sofa", "#00ffff", True], [], False],
            # Shown as none, and not written over by a new icon alone
            "unknown": [["Hall", "sofa", "", True], [["room", "glyph", "hall", "lamp"]], False],
            "top": [["room", "move", "kitchen", "0", ""]],
        })
        self.assertNotRegex(log, r"TypeError|ReferenceError")


if __name__ == "__main__":
    unittest.main()
