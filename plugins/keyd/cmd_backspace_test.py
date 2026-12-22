#!/usr/bin/env python3
"""⌘⌫ in Nightdrive's apps (#4806) comes as Meta+Backspace, a real key from keyd (app.conf's [org-quickshell]) or
Hyprland's send_shortcut (bindings.lua), so a held one repeats: in the app's own key repeat, or for good when
send_shortcut loses the release. Each list that trashes the picked row with it spends the repeats, so a held ⌘⌫
trashes one row (or the marked ones) and not the rows after it. The apps on the kit's AppKeys have it from there: its
⌘⌫ is a Shortcut that acts once, and off while a field has the keys, whose own ⌘⌫ and ⌥⌫ go there (#5091;
kit/deleteshortcut_test.py presses them). Read from the source: the handlers run only in a Quickshell window."""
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
}
# Where each app on AppKeys has them
KIT = ("mail/app/MailKeys", "forge/app/WindowKeys", "story/app/shell", "recorder/app/shell", "garage/app/shell", "home/app/shell")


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

    def test_kit(self):
        kit = read("config/quickshell/kit/AppKeys.qml")
        self.assertIn('autoRepeat: root.ownRepeats.indexOf(does) >= 0', kit)
        self.assertIn('Cmd { does: "delete"; inField: false }', kit)
        for name in KIT:
            with self.subTest(app=name):
                src = read(f"plugins/{name}.qml")
                self.assertRegex(src, r"(?m)^\s*AppKeys \{")
                self.assertNotRegex(src, r"Key_Backspace|Meta\+Backspace")        # no handler or Shortcut of its own beside it
                for held in re.findall(r"ownRepeats: \[(.*?)\]", src):
                    self.assertNotRegex(held, r'"(delete|d|Del|⌘⌫|⌫)"')


if __name__ == "__main__":
    unittest.main()
