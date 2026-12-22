#!/usr/bin/env python3
"""What the keys do in an Ask Claude window beside appkeys_test's (#5704): its key sheet over the field, and ⌘Q, which must
not quit the shell the window is in (the desktop's own)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(Path(__file__).resolve().parent)]
import appkeys  # noqa: E402
import askclaude_appkeys_test as base  # noqa: E402


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class OwnKeys(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = appkeys.App("config/quickshell", base.AskClaude.fill, stand_ins=base.AskClaude.STAND_INS,
                              stays=base.AskClaude.STAYS)
        cls.addClassCleanup(cls.app.close)
        cls.app.until(lambda s: s["field"])

    def test_sheet(self):
        for key in ("F1", "ctrl+/", "ctrl+shift+/", "ctrl+?"):
            self.assertTrue(self.app.press(key)["sheet"], key)
            self.assertFalse(self.app.press(key)["sheet"], key)

    def test_sheet_takes_the_key(self):
        for key in ("j", "Return", "Escape"):
            self.assertTrue(self.app.press("F1")["sheet"], key)
            s = self.app.press(key)
            self.assertEqual((s["sheet"], s["typed"], s["field"]), (False, "", True), key)

    def test_quit_leaves_the_shell(self):
        self.assertTrue(self.app.press("ctrl+q").get("field"))
        self.assertTrue(self.app.running())


if __name__ == "__main__":
    unittest.main()
