#!/usr/bin/env python3
"""Home's ⌘K (#5819, app/RoomJump.qml on the kit's AppGoTo): `.github/ci/check.py --test plugins/home/jump_test.py`.
The whole window offscreen: ⌘K and Ctrl+K open the menu from the groups, from a page and from Claude's field; a few
letters and ⏎ go to the group, the keys on its page; what is on the pages comes with the letters alone, one in a closed
section opened for it; ⌘K again and Esc close it, the keys back where they were."""
import shutil
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from drag_test import put_rooms, run_window  # noqa: E402

DRIVER = r"""
    Timer { running: true; interval: 100; onTriggered: tc.go() }
    TestCase {
        id: tc; when: false; name: "jump"; parent: content.parent
        function until(f, what) { for (const end = Date.now() + 30000; !f(); wait(30)) if (Date.now() > end) throw new Error("never came: " + what) }
        function type(s) { for (const k of s) keyClick(k) }
        function rows() { return jump.shownItems.map(r => r.text).join(" ") }
        function at() { return win.room.id + (win.inPage ? " page" : " groups") + (jump.shown ? " menu" : "") }
        function go() {
            const out = {}
            try {
                until(() => store.loaded && page.places.length, "a page")
                keys.forceActiveFocus()
                keyClick(Qt.Key_K, Qt.MetaModifier)
                out.open = [at(), rows()]
                type("hal")
                out.typed = rows()
                keyClick(Qt.Key_Return)
                wait(50)
                out.went = [at(), keys.activeFocus]
                // From the page, with Ctrl; ⌘K again closes it, and so does Esc
                keyClick(Qt.Key_K, Qt.ControlModifier)
                out.ctrl = at()
                keyClick(Qt.Key_K, Qt.ControlModifier)
                wait(50)
                out.again = [at(), keys.activeFocus]
                // While it is open the window's keys are the menu's: ⌘⌫ takes nothing off the page
                keyClick(Qt.Key_K, Qt.ControlModifier)
                keyClick(Qt.Key_Backspace, Qt.MetaModifier)
                out.kept = [at(), store.rooms.length, win.room.lights.length]
                // A thing in a closed section of another group's page
                type("fro")
                out.thing = rows()
                keyClick(Qt.Key_Return)
                wait(50)
                out.shown = [at(), page.key]
                // From Claude's field, its text kept
                win.claudeShown = true; claude.focusForward()
                until(() => TextKeys.typing(keys.Window.activeFocusItem), "Claude's field")
                type("ab")
                const field = keys.Window.activeFocusItem
                field.cursorPosition = 0
                keyClick(Qt.Key_K, Qt.ControlModifier)
                out.field = [at(), claude.draft]
                keyClick(Qt.Key_Escape)
                wait(50)
                out.back = [at(), field.activeFocus, claude.draft]
                keyClick(Qt.Key_K, Qt.MetaModifier)
                type("row"); keyClick(Qt.Key_Return)
                wait(50)
                out.left = [at(), keys.activeFocus, win.claudeShown]
            } catch (e) { out.error = String(e) + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Jump(unittest.TestCase):
    def test_jump(self):
        self.maxDiff = None
        put_rooms()
        got, log = run_window(DRIVER)
        self.assertTrue(got, log[-4000:])
        self.assertEqual(got, {
            "open": ["rows groups menu", "Rows Cards Hall"], "typed": "Hall", "went": ["hall page", True],
            "ctrl": "hall page menu", "again": ["hall page", True], "kept": ["hall page menu", 3, 1],
            "thing": "front", "shown": ["cards page", "l1"],
            "field": ["cards page menu", "ab"], "back": ["cards page", True, "ab"],
            "left": ["rows page", True, True]}, log[-2000:])

    def test_covered(self):
        # In one pane Claude covers the page: it makes way for the group picked
        put_rooms()
        got, log = run_window(DRIVER.replace("""keyClick(Qt.Key_K, Qt.MetaModifier)
                type("row")""", """out.covered = win.covered
                keyClick(Qt.Key_K, Qt.MetaModifier)
                type("row")"""), width=560)
        self.assertTrue(got, log[-4000:])
        self.assertTrue(got.get("covered"), got)
        self.assertEqual(got["left"], ["rows page", True, False])


if __name__ == "__main__":
    unittest.main()
