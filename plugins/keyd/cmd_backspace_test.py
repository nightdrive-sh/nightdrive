#!/usr/bin/env python3
"""⌘⌫ in Nightdrive's apps (#4806) comes as Meta+Backspace, a real key from keyd (app.conf's [org-quickshell]) or
Hyprland's send_shortcut (bindings.lua), so a held one repeats: in the app's own key repeat, or for good when
send_shortcut loses the release. Each list that trashes the picked row with it spends the repeats, so a held ⌘⌫
trashes one row (or the marked ones) and not the rows after it; Recorder spends every repeat but the arrows'. Garage
and Home read ⌘⌫ with a Shortcut, which fires before a field's keys: it acts once, and is off while a field has the keys,
whose own ⌘⌫ and ⌥⌫ go there (#5091; kit/deleteshortcut_test.py presses them). Read from the source: the handlers run
only in a Quickshell window."""
import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# The file of each list's key handler, and the line that spends a held ⌘⌫ there
GUARDS = {
    "plugins/notes/app/NoteKeys.qml": "if (ctrl && k === Qt.Key_Backspace && e.isAutoRepeat) return true",
    "plugins/tasks/app/TaskKeys.qml": "if (ctrl && (k === Qt.Key_Backspace || k === Qt.Key_Delete) && e.isAutoRepeat) return true",
    "plugins/tasks/app/TaskWindow.qml": "if (ctrl && (k === Qt.Key_Backspace || k === Qt.Key_Delete) && e.isAutoRepeat) return true",
    "plugins/files/app/FileKeys.qml": "if (ctrl && (k === Qt.Key_Backspace || k === Qt.Key_Delete) && e.isAutoRepeat) return true",
    "plugins/mail/app/ListKeys.qml": "if ((ctrl || e.modifiers & Qt.MetaModifier) && k === Qt.Key_Backspace && e.isAutoRepeat) { e.accepted = true; return }",
    "plugins/forge/app/WindowKeys.qml": "if (ctrl && k === Qt.Key_Backspace && e.isAutoRepeat) { e.accepted = true; return }",
    "plugins/story/app/shell.qml": "if (ctrl && k === Qt.Key_Backspace && e.isAutoRepeat) { e.accepted = true; return }",
}


def read(path):
    with open(os.path.join(REPO, path)) as f:
        return f.read()


class CmdBackspaceTest(unittest.TestCase):
    def test_held_key_trashes_once(self):
        for path, guard in GUARDS.items():
            src = read(path)
            self.assertIn(guard, src, path)
            # Before the handler's ⌘⌫ branch
            branch = re.search(r"else if \([^\n]*Key_Backspace", src)
            self.assertIsNotNone(branch, path)
            self.assertLess(src.index(guard), branch.start(), path)

    def test_recorder_spends_repeats(self):
        self.assertIn("if (e.isAutoRepeat && [Qt.Key_Down, Qt.Key_Up, Qt.Key_J, Qt.Key_K, Qt.Key_Left, Qt.Key_Right].indexOf(k) < 0)",
                      read("plugins/recorder/app/shell.qml"))

    def test_window_shortcut(self):
        # The app, the item with its window's keys, and what its ⌘⌫ deletes
        apps = {
            "garage": ("page", "page.deleteKey()"),
            "home": ("keys", "edits.remove()"),
        }
        for app, (keys, action) in apps.items():
            with self.subTest(app=app):
                src = read(f"plugins/{app}/app/shell.qml")
                found = [b for b in re.findall(r"^        Shortcut \{\n.*?^        \}\n", src, re.M | re.S)
                         if '"Meta+Backspace"' in b]
                self.assertEqual(len(found), 1, "one Shortcut on ⌘⌫ (Meta+Backspace)")
                block = found[0]
                self.assertIn("autoRepeat: false", block)     # held, it acts once
                self.assertIn(f"enabled: !TextKeys.typing({keys}.Window.activeFocusItem)", block)
                self.assertIn(action, block)

if __name__ == "__main__":
    unittest.main()
