#!/usr/bin/env python3
"""Settings' Other displays (#5877): Screen Mirroring with its code, and VNC Display's devices, each changed, added and
removed. The scripts behind them are made up (testdevices.py): nothing is connected."""
# verify-scans: config/settings/*.qml config/settings/*.js config/settings/testdevices.py config/settings/pages/*.json config/quickshell/prefs/*
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from backup_test import names  # noqa: E402
from devices_test import LAST, Devices  # noqa: E402
from moved_test import appkeys  # noqa: E402


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class OtherDisplays(Devices):
    def test_mirroring_and_its_code(self):
        w = self.window("displays", "other-displays")
        s = self.open(w, "Living Room")
        self.assertNotIn("Kitchen", names(s))           # a speaker
        self.to(w, "Living Room")
        w.app.press("Return")
        w.says(LAST, "mirroring connect 192.0.2.30 --code-in-settings")
        self.row(w, "Type the code on Living Room…")
        w.shows("Living Room")
        self.assertEqual(w.sh("grep -c launcher ~/called 2>/dev/null"), "0" if (w.app.home / "called").exists() else "")
        self.to(w, "Type the code")
        w.app.press("Return", quiet=300)
        self.type(w, "1234")
        w.app.press("Return")
        w.says(LAST, "mirroring pin 1234")
        self.row(w, "Living Room", "Mirroring")
        self.to(w, "Living Room")
        w.app.press("Return")
        w.says(LAST, "mirroring stop")

    def device(self, w):
        self.open(w, "iPad")
        self.to(w, "iPad")
        return self.open(w, "Address")

    def test_a_device(self):
        w = self.window("displays", "other-displays")
        w.shows("iPad, iPhone")
        s = self.device(w)
        self.assertEqual(names(s), ["Display", "Workspace", "Place", "Size", "Scale", "Name", "Show QR code", "Address", "IP address", "User", "Password", "macOS Screen Sharing", "Remove iPad"])
        self.assertNotIn("made-up-word", str(s))
        w.app.press("Return")
        w.says(LAST, "vnc-display off ipad")
        self.row(w, "Display", "Off")
        self.choose(w, "Workspace", "Down")
        w.says(LAST, "vnc-display workspace ipad 8")
        self.row(w, "Workspace", "Workspace 8")
        self.to(w, "Size")
        w.app.press("Return", quiet=300)
        self.type(w, "9x9")
        s = w.app.press("Return", quiet=300)
        self.assertTrue(s["panels"], "a size that can't be is asked again")
        w.app.press("ctrl+a")
        self.type(w, "2560x1600")
        w.app.press("Return")
        w.says(LAST, "vnc-display size ipad 2560x1600@2")
        self.row(w, "Size", "2560 × 1600")
        self.to(w, "Address")
        w.app.press("Return")
        w.says("cat ~/copied", "desk:5900")
        self.to(w, "Password")
        w.app.press("Return")
        self.row(w, "Password", "made-up-word")
        w.app.press("Return")
        w.says("cat ~/copied", "made-up-word")
        w.app.press("Escape", quiet=300)                # left and back: out of sight again
        self.assertNotIn("made-up-word", str(self.open(w, "Address")))
        self.to(w, "Show QR code")
        w.app.press("Return")
        w.says("grep card ~/called", "ipc call vnc-display card ipad")
        self.to(w, "Name")
        w.app.press("Return", quiet=300)
        self.type(w, "iphone")
        s = w.app.press("Return", quiet=300)
        self.assertIn("Another device has that name", s["texts"])
        w.app.press("ctrl+a")
        self.type(w, "desk-two")
        w.app.press("Return")
        w.says(LAST, "vnc-display rename ipad desk-two")
        self.row(w, "User", "desk-two")                 # the page follows it to its new name
        self.to(w, "Remove Desk-two")
        w.app.press("Return", "Return", quiet=300)
        w.says(LAST, "vnc-display remove desk-two")
        self.row(w, "iPhone")
        self.assertNotIn("Desk-two", names(w.app.state()))

    def test_its_place_is_in_arrange_displays(self):
        w = self.window("displays", "other-displays")
        self.device(w)
        self.to(w, "Place")
        s = w.app.press("Return", quiet=500)
        self.assertIn("Arrange displays", s["texts"])
        w.app.press("Escape", quiet=300)
        w.shows("Place")

    def test_adding(self):
        w = self.window("displays", "other-displays")
        self.open(w, "Add a display…")
        self.to(w, "Also on the home Wi-Fi")
        w.app.press("Return")
        self.choose(w, "Add a display")
        w.says(LAST, "vnc-display add ipad ipad2 --home")
        self.row(w, "iPad2")
        w.sh("touch ~/refuse")
        self.to(w, "Add another size")
        w.app.press("Return", quiet=300)
        self.type(w, "1080 2400")
        w.app.press("Return")
        w.says(LAST, "vnc-display add 1080x2400@2.5 phone --home")
        self.row(w, "Add a display…", "it is not possible now")


if __name__ == "__main__":
    unittest.main()
