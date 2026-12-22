#!/usr/bin/env python3
"""⌘⌫ in Nightdrive's apps (#4806) comes as Meta+Backspace, a real key from keyd (app.conf's [org-quickshell]) or
Hyprland's send_shortcut (bindings.lua), so a held one repeats: in the app's own key repeat, or for good when
send_shortcut loses the release. A held ⌘⌫ trashes one row (or the marked ones) and not the rows after it. The apps have
that from the kit's AppKeys: its ⌘⌫ is a Shortcut that acts once (or, among asKeys, a key whose repeats it spends), and off while a field has the keys, whose own ⌘⌫ and ⌥⌫ go there (#5091;
kit/deleteshortcut_test.py presses them). Read from the source: the handlers run only in a Quickshell window."""
import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Where each app on AppKeys has them
KIT = ("notes/app/NoteKeys", "mail/app/MailKeys", "forge/app/WindowKeys", "story/app/shell", "recorder/app/shell", "garage/app/shell", "home/app/shell",
       "tasks/app/TaskKeys", "tasks/app/TaskWindow", "files/app/FileKeys")


def read(path):
    with open(os.path.join(REPO, path)) as f:
        return f.read()


class CmdBackspaceTest(unittest.TestCase):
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
                    # Files' ⌫ goes up a folder, and may go on
                    self.assertNotRegex(held, r'"(delete|d|Del|⌘⌫)"' if name.startswith("files") else r'"(delete|d|Del|⌘⌫|⌫)"')


if __name__ == "__main__":
    unittest.main()
