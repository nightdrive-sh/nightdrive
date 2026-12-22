#!/usr/bin/env python3
"""The shared keys in the kit's example app (kit/appkeys_case.py, #5667): it has no key code of its own, so what is pressed
here is kit/AppKeys.qml (#5668), which a new app takes as it is."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402

FOLDER = "config/quickshell/kit-example"


def names(s):
    return [r["text"] for r in s["rows"]]


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Example(appkeys_case.Case):
    APP, FOLDER = "example", FOLDER
    PLACES = {"list": ["j"], "sidebar": ["Tab", "j"], "narrow list": ["j"], "narrow sidebar": ["Tab", "j"]}

    def ready(self, s):
        return len(s["rows"]) == 4 and len(s["nav"]) == 3

    def test_no_key_code(self):
        for f in (ROOT / FOLDER).glob("*.qml"):
            self.assertIsNone(re.search(r"Keys\.on|Qt\.Key_|Shortcut\s*\{", f.read_text()), f.name)

    def test_marks_cut_paste_undo(self):
        app = self.fresh()
        s = app.press("s", "s")
        self.assertEqual((appkeys_case.checked(s), appkeys_case.row_pick(s)), (2, 2))
        self.assertEqual(appkeys_case.checked(app.press("Escape")), 0)
        s = app.press("Home", "shift+Down", "x", "2", "v")
        self.assertEqual(names(s), ["Thing 2", "Thing 5", "Thing 8", "Thing 11", "Thing 1", "Thing 4"])
        self.assertEqual(len(names(app.press("ctrl+z"))), 4)
        s = app.press("Home", "c", "p")
        self.assertEqual(names(s)[-1], "Thing 2")
        s = app.press("ctrl+a", "d")
        self.assertEqual(names(s), [])
        self.assertEqual(len(names(app.press("ctrl+z"))), 5)

    def test_copy_paste_as_hyprland_sends_them(self):
        # ⌘C and ⌘V reach a window as Ctrl+Insert and Shift+Insert (hypr/bindings.lua, #5718)
        for copy, paste in (("ctrl+Insert", "shift+Insert"), ("ctrl+c", "ctrl+v")):
            app = self.fresh()
            self.assertEqual(names(app.press("Home", copy, "2", paste))[-1], "Thing 1", copy)
            count = len(names(app.state()))
            for key in (copy, paste):           # closes the sheet and does nothing under it
                self.assertTrue(app.press("?")["sheet"], key)
                s = app.press(key)
                self.assertEqual((s["sheet"], len(names(s))), (False, count), key)
            app.press("/")
            self.assertEqual(len(names(app.press(paste))), count, "the field's own")
        s = app.press("Escape", "?", "Insert", "ctrl+shift+Insert", "alt+Insert")      # no keys of an app's
        self.assertTrue(s["sheet"])

    def test_sidebar_leaves_the_list_alone(self):
        app = self.fresh()
        app.press("Tab")
        for key in ("d", "Delete", "ctrl+BackSpace", "r", "x", "s", "ctrl+a"):
            s = app.press(key)
            self.assertEqual((len(names(s)), s["field"], appkeys_case.checked(s)), (4, False, 0), key)

    def test_sheet_open(self):
        app = self.fresh()
        for key in ("ctrl+BackSpace", "ctrl+x", "d"):       # closes the sheet and does nothing under it
            self.assertTrue(app.press("?")["sheet"], key)
            s = app.press(key)
            self.assertEqual((s["sheet"], len(names(s)), "Cut Thing 1" in s["texts"]), (False, 4, False), key)

    def test_sheet_open_over_the_field(self):
        app = self.fresh()
        app.press("/", "1")
        for key in ("0", "BackSpace", "Return", "Escape", "Tab", "Down", "Left", "ctrl+BackSpace", "ctrl+n", "?"):
            self.assertTrue(app.press("ctrl+?")["sheet"], key)
            s = app.press(key)          # closes the sheet; the field keeps its text and the keys
            self.assertEqual((s["sheet"], s["field"], s["typed"], s["panels"]), (False, True, "1", []), key)
        self.assertEqual(app.press("0")["typed"], "10")         # and is written in again
        s = app.press("Escape")
        self.assertEqual((s["field"], len(names(s))), (False, 4))

    def test_cut_then_changed(self):
        app = self.fresh()
        app.press("x", "r", "A", "Return")
        self.assertEqual(names(app.press("2", "v"))[-1], "A")
        app.press("x", "d")
        self.assertEqual(len(names(app.press("v"))), 4)

    def test_from_the_field(self):
        app = self.fresh()
        s = app.press("/", "Down")
        self.assertFalse(s["field"])
        self.assertTrue(appkeys_case.in_sidebar(app.press("/", "Tab")))
        self.assertTrue(app.press("l", "/", "ctrl+?")["sheet"])

    def test_search_and_new(self):
        app = self.fresh()
        s = app.press("/", "1", "0")
        self.assertTrue(s["field"])
        self.assertEqual(names(s), ["Thing 10"])
        s = app.press("Return")
        self.assertEqual((s["field"], names(s)), (False, ["Thing 10"]))
        self.assertEqual(len(names(app.press("Escape"))), 4)
        s = app.press("n", "j", "d", "ctrl+b", "Return")        # letters are the panel's field's, ⌘B isn't the window's
        self.assertEqual((names(s)[-1], len(s["nav"])), ("jd", 3))


OWN = """import QtQuick
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 800; implicitHeight: 300
        AppTestKeys {}
        AppLook { id: c }
        property string did: ""
        property int at: 1
        Item {
            id: content
            anchors.fill: parent
            AppKeys {
                app: "mail"; c: win.contentLook; list: list; view: null; count: 5; index: win.at
                marking: ({ count: 2, rows: () => ["a", "b"], toggle: () => {}, set: () => {}, all: () => win.did += " all", clear: () => {} })
                onPicked: i => win.at = i
                does: ({ rename: () => win.did += " rename", nonsense: () => {}, "delete": rows => win.did += " " + rows.join("+") })
                own: ({ r: () => win.did += " reply", n: () => win.did += " stolen", "\\u21e7C": () => win.did += " own", "Ctrl D": () => win.did += " done",
                        f: () => "pass", w: () => words.forceActiveFocus() })
            }
            Item { id: list; focus: true }
            TextEdit { id: words; y: 40; readOnly: true; selectByMouse: true; text: "to read"; onSelectedTextChanged: win.did += " " + selectedText }
            Text { text: "did:" + win.did + " at " + win.at }
        }
        readonly property QtObject contentLook: c
    }
}
"""


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Own(unittest.TestCase):
    """A shared key goes to the app's own only by an exception (Mail's r); without one it keeps its meaning, and says so."""

    def test_exceptions(self):
        with appkeys.App(FOLDER, stand_ins={FOLDER + "/shell.qml": OWN}) as app:
            app.state(200)
            said = lambda s: [t for t in s["texts"] if t.startswith("did:")]
            s = app.press("r", "F2", "n", "shift+c", "ctrl+d", "f", "j")
            self.assertEqual(said(s), ["did: reply rename own done at 2"])
            self.assertEqual(said(app.press("End", "g", "g")), ["did: reply rename own done at 0"])
            self.assertEqual(said(app.press("d")), ["did: reply rename own done a+b at 0"])     # the app's own marks
            s = app.press("ctrl+a", "w", "ctrl+a")       # every row; in a text to read, all of the text
            self.assertEqual(said(s), ["did: reply rename own done a+b all to read at 0"])
            self.assertIn("mail takes n, the shared key of new", app.output())
            self.assertIn("no shared key nonsense", app.output())
            self.assertNotIn("mail takes r", app.output())


if __name__ == "__main__":
    appkeys_case.main()
