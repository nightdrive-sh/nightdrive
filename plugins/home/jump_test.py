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
                keys.Window.activeFocusItem.clear()       // the other test's draft, kept on disk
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
                // A light in a group of them, the group opened for it
                keys.forceActiveFocus(); jump.show()
                const e = jump.items.find(r => r.key === "all/light.e")
                win.goPlace(e); jump.close(); wait(50)
                out.member = [at(), page.key]
                // Far down a closed section of a long page: opened and in sight
                const many = (p, n) => Array.from({ length: n }, (_, i) => ({ id: p + i, type: "light", entity: "light." + p + i }))
                store.rooms = store.rooms.concat([{ id: "long", name: "Long", lights: [], sections: [
                    { id: "l1", blocks: many("x", 20) }, { id: "l2", title: "Deep", closed: true, blocks: many("y", 30) }] }])
                win.inPage = false
                jump.show(); type("y29"); keyClick(Qt.Key_Return)
                wait(400)
                const y = page.face.mapToItem(page.view, 0, 0).y
                out.far = [at(), page.key, y >= 0 && y + page.face.height <= page.view.height]
                // Gone while the menu was open: nothing else gets the keys
                win.pickRoom("rows"); win.inPage = false
                jump.show(); type("y29")
                store.rooms = store.rooms.filter(r => r.id !== "long")
                keyClick(Qt.Key_Return)
                out.gone = at()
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
            "left": ["rows page", True, True],
            "member": ["cards page", "all/light.e"], "far": ["long page", "y29", True], "gone": "rows groups"}, log[-2000:])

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
        self.assertEqual((got["far"], got["gone"]), (["long page", "y29", True], "rows groups"))


if __name__ == "__main__":
    unittest.main()
