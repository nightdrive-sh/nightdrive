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

    def test_sidebar_leaves_the_list_alone(self):
        app = self.fresh()
        app.press("Tab")
        for key in ("d", "Delete", "ctrl+BackSpace", "r", "x", "s", "ctrl+a"):
            s = app.press(key)
            self.assertEqual((len(names(s)), s["field"], appkeys_case.checked(s)), (4, False, 0), key)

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
                onPicked: i => win.at = i
                does: ({ rename: () => win.did += " rename", nonsense: () => {} })
                own: ({ r: () => win.did += " reply", n: () => win.did += " stolen", "\\u21e7C": () => win.did += " own", "Ctrl D": () => win.did += " done",
                        f: () => "pass" })
            }
            Item { id: list; focus: true }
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
            s = app.press("r", "F2", "n", "shift+c", "ctrl+d", "f", "j")
            self.assertEqual(s["texts"], ["did: reply rename own done at 2"])
            self.assertEqual(app.press("End", "g", "g")["texts"], ["did: reply rename own done at 0"])
            self.assertIn("mail takes n, the shared key of new", app.output())
            self.assertIn("no shared key nonsense", app.output())
            self.assertNotIn("mail takes r", app.output())


if __name__ == "__main__":
    appkeys_case.main()
