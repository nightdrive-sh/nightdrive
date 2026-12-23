#!/usr/bin/env python3
"""⌥ + a letter in a list (NameJump.qml in AppKeys, #5748): the first name with it, the next, a longer start, and with a Mac
layout's ⌥, whose letters come as other characters with no Alt (AppOption.qml)."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import appkeys  # noqa: E402

FOLDER = "config/quickshell/kit-example"
NAMES = ["Älä", "apple", "Banana", "readme", "Report", "reports", "Öljy", "a\u0308iti", ".hidden", "Åbo", "zoo"]
# play: a Mac layout's keys, "place:text" (nativeScanCode and what it types), "+" and "-" ⌥ pressed and released
SHELL = """import QtQuick
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 800; implicitHeight: 300
        AppTestKeys {}
        AppLook { id: c }
        readonly property QtObject look: c
        readonly property var names: %s
        property int at: -1
        property int turn: 0
        property var went: []
        function play(line) {
            for (const w of line.split(" ")) {
                const alt = w === "+" || w === "-", e = { key: alt ? Qt.Key_AltGr : Qt.Key_unknown, modifiers: 0, accepted: false,
                    text: alt ? "" : w.slice(3), nativeScanCode: alt ? 64 : Number(w.slice(0, 2)), isAutoRepeat: false }
                if (w === "-") keys.option.released(e); else keys.pressed(e)
            }
        }
        Item {
            anchors.fill: parent
            AppKeys {
                id: keys
                app: "example"; c: win.look; list: list; view: null; count: win.names.length; index: win.at
                nameAt: win.named ? i => win.names[i] : null
                onPicked: i => { win.at = i; win.went = win.went.concat([i]) }
                own: ({ "0": () => { win.at = -1; win.went = [] }, w: () => field.forceActiveFocus(), q: () => win.named = false,
                        y: () => win.play("+ 27:¶ 26:€ 33:þ -"), t: () => win.play("+ 34: 47:ø -"), u: () => win.play("+ 44: -"),
                        e: () => win.play("+ 47:;"), z: () => win.play("+ 48:æ 48:æ -") })
            }
            Item { id: list; focus: true }
            TextInput { id: field; y: 40; width: 100; height: 20 }
            Text { text: "went:" + win.went.join(",") }
        }
        property bool named: true
    }
}
"""


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class NameJump(unittest.TestCase):
    def setUp(self):
        self.app = appkeys.App(FOLDER, stand_ins={FOLDER + "/shell.qml": SHELL % json.dumps(NAMES)})
        self.addCleanup(self.app.close)
        self.app.state(200)

    def went(self, *keys, wait=900):
        """The rows gone to by the keys, from no row picked and past the last start's time."""
        self.app.state(wait)
        s = self.app.press("0", *keys)
        return [NAMES[int(i)] for t in s["texts"] if t.startswith("went:") for i in t[5:].split(",") if i]

    def test_first_and_next(self):
        self.assertEqual(self.went("alt+r"), ["readme"])
        self.assertEqual(self.went(*["alt+r"] * 4), ["readme", "Report", "reports", "readme"])
        self.assertEqual(self.went("alt+z", "alt+z", "alt+x"), ["zoo"])

    def test_letters_in_a_row(self):
        self.assertEqual(self.went("alt+r", "alt+e", "alt+p"), ["readme", "Report"])
        self.assertEqual(self.went("alt+r", "alt+r", "alt+b"), ["readme", "Report", "Banana"])     # after stepping, a start of its own
        self.assertEqual(self.went("alt+r", "j", "alt+a"), ["readme", "Report", "apple"])   # moved between
        self.app.state(900)
        self.app.press("0", "alt+r")
        self.app.state(900)                 # too late for a longer start
        s = self.app.press("alt+a")
        self.assertIn("went:3,1", s["texts"])

    def test_a_mac_layouts_option(self):
        self.assertEqual(self.went("y"), ["readme", "Report"])
        self.assertEqual(self.went("t"), ["Åbo"])               # å's is a dead key there: no text; no name with åö
        self.assertEqual(self.went("u"), [])
        self.assertEqual(self.went("e"), [])                    # a US ; with a release missed: no ⌥ is down
        self.assertEqual(self.went("z"), ["Älä", NAMES[7]])     # ä written as a and its dots too

    def test_only_where_asked_and_not_in_a_field(self):
        self.assertEqual(self.went("w", "alt+r"), [])
        self.app.press("Escape")
        self.assertEqual(self.went("q", "alt+r"), [])


if __name__ == "__main__":
    unittest.main()
