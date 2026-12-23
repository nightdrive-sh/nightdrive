#!/usr/bin/env python3
"""The shared keys in Settings (kit/appkeys_case.py, #5667): it has no key code of its own, kit/AppKeys.qml does them."""
# verify-scans: config/settings/*.qml config/settings/*.js
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402

FOLDER = "config/settings"


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Settings(appkeys_case.Case):
    APP, FOLDER = "settings", FOLDER
    PLACES = {"list": ["j"], "sidebar": ["Tab", "j"], "narrow list": ["j"], "narrow sidebar": ["Tab", "j"]}

    def ready(self, s):
        return len(s["rows"]) > 3 and len(s["nav"]) > 3

    def test_no_key_code(self):
        for f in (ROOT / FOLDER).glob("*.qml"):
            self.assertIsNone(re.search(r"Keys\.on|Qt\.Key_|Shortcut\s*\{", f.read_text()), f.name)


if __name__ == "__main__":
    appkeys_case.main()
