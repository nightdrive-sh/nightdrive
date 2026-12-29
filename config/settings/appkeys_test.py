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
INSTRUCTIONS = ["8", *["j"] * 7]      # Claude's eighth row


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Settings(appkeys_case.Case):
    APP, FOLDER = "settings", FOLDER
    # The third page is Sound, whose first row is a slider; Background is Appearance's third row,
    # where the keys start on the picture in use, first on the second row, and k l leads to the home's own, which d may delete
    PLACES = {"list": ["j"], "sidebar": ["Tab", "j"], "slider": ["3"], "grid": ["j", "j", "Return", "k", "l"],
              # Arrange displays, and Claude's access on its second area
              "displays": ["2", "j", "j", "j", "Return"],
              # Claude › Your instructions, on the second of those in use, which d may remove
              "instructions": [*INSTRUCTIONS, "Return", "Home", "j"], "access": ["8", "Return", "j"],
              "narrow list": ["j"], "narrow sidebar": ["Tab", "j"]}
    STUBS = testhome.STUBS
    STAND_INS = testhome.STAND_INS

    @classmethod
    def fill(cls, home, env):
        testhome.fill(home, env)
        own = home / ".config/nightdrive/settings/claude/write.txt"
        own.parent.mkdir()
        own.write_text("Be brief.\nNo exclamation marks.\nWrite British English.\n")

    def go(self, place):
        if place == "instructions":
            # They are read as the page opens, and the pick goes down with the row it was on if they come after it: by Home,
            # as without it the place was the last row in one run and the second in another
            app = self.fresh()
            app.press(*self.PLACES[place][:-2])
            app.until(lambda s: len(s["rows"]) == 5)
            return app, app.press(*self.PLACES[place][-2:])
        if place != "grid":
            return super().go(place)
        app = self.fresh()                      # the pictures are read first: l on the one tile there is goes nowhere
        app.press(*self.PLACES[place][:-2])
        app.until(lambda s: len(s["rows"]) == 4)
        return app, app.press(*self.PLACES[place][-2:])

    # More areas or settings than show at once, so the list says itself where the pick is
    def listed(self, s):
        return s["lists"][0] if s["lists"] and ("AccessView" in s["focus"] or s["lists"][0]["type"] == "ListView") else None

    def pick(self, s):
        return self.listed(s)["current"] if self.listed(s) else super().pick(s)

    def count(self, s):
        return self.listed(s)["count"] if self.listed(s) else super().count(s)

    def ready(self, s):
        return len(s["rows"]) > 3 and len(s["nav"]) > 3

    def test_no_key_code(self):
        for f in (ROOT / FOLDER).glob("*.qml"):
            self.assertIsNone(re.search(r"Keys\.on|Qt\.Key_|Shortcut\s*\{", f.read_text()), f.name)


if __name__ == "__main__":
    appkeys_case.main()
