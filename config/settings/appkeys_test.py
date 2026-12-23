#!/usr/bin/env python3
"""The shared keys in Settings (kit/appkeys_case.py, #5667): it has no key code of its own, kit/AppKeys.qml does them."""
# verify-scans: config/settings/*.qml config/settings/*.js
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "config/settings")]
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402
import testhome  # noqa: E402

FOLDER = "config/settings"


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Settings(appkeys_case.Case):
    APP, FOLDER = "settings", FOLDER
    # The third page is Sound, whose first row is a slider; Background is Appearance's third row,
    # where the keys start on the picture in use, the last, and h h leads to the home's own, which d may delete
    PLACES = {"list": ["j"], "sidebar": ["Tab", "j"], "slider": ["3"], "grid": ["j", "j", "Return", "h", "h"],
              "narrow list": ["j"], "narrow sidebar": ["Tab", "j"]}
    STUBS = testhome.STUBS

    @classmethod
    def fill(cls, home, env):
        testhome.fill(home, env)

    def go(self, place):
        if place != "grid":
            return super().go(place)
        app = self.fresh()                      # the pictures are read first: h on the one tile there is goes back
        app.press(*self.PLACES[place][:-2])
        app.until(lambda s: len(s["rows"]) == 4)
        return app, app.press(*self.PLACES[place][-2:])

    def ready(self, s):
        return len(s["rows"]) > 3 and len(s["nav"]) > 3

    def test_no_key_code(self):
        for f in (ROOT / FOLDER).glob("*.qml"):
            self.assertIsNone(re.search(r"Keys\.on|Qt\.Key_|Shortcut\s*\{", f.read_text()), f.name)


if __name__ == "__main__":
    appkeys_case.main()
