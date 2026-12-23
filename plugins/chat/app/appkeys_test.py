#!/usr/bin/env python3
"""The shared keys in Chat's window (kit/appkeys_case.py, #5667), in its demo: made-up channels and people (Fake.js), and
no network, as a program that only waits stands in for chatd."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Chat(appkeys_case.Case):
    APP, FOLDER = "chat", "plugins/chat/app"
    # The rest of the window is a field to write in, where a letter is a letter
    PLACES = {"sidebar": ["j"], "narrow sidebar": ["j"]}
    STAND_INS = {"plugins/chat/backend/chatd.py": "import sys\nsys.stdin.read()\n"}
    STAYS = ("chatd.py",)

    def ready(self, s):
        return bool(s["focus"])

    def fresh(self):
        app = super().fresh()
        app.call("chat", "demo", "aurora")
        app.until(lambda s: s["nav"])
        return app

    def same(self, a, b):
        # The conversation's own words change a moment after it opens (what was new is seen); no key is about them
        return {**a, "texts": 0} == {**b, "texts": 0}

    def count(self, s):
        return len(s["nav"])        # d leaves the picked row

    def test_field(self):
        """Tab and Ctrl ↑ ↓ from the field, beside the sidebar and in one pane."""
        for place in ("sidebar", "narrow sidebar"):
            with self.subTest(place):
                app, a = self.go(place)
                b = app.press("Tab")
                self.assertTrue(b["field"])
                c = app.press("ctrl+Down")
                self.assertTrue(c["field"])
                d = app.press("shift+Tab")
                self.assertTrue(self.side(d))
                self.assertEqual(self.nav(d), self.nav(a) + 1)

    def test_someone_not_here(self):
        """Ctrl ↓ from a field on to someone not here, who has none: the keys go on working (#5667)."""
        app, a = self.go("sidebar")
        app.press("Home")
        s, gone = app.press("Tab"), 0
        for i in range(1, len(a["nav"])):
            s = app.press("ctrl+Down", quiet=300)
            self.assertEqual(self.nav(s), i)
            gone += not s["field"]
        self.assertTrue(gone, "everyone in the demo is here")


if __name__ == "__main__":
    appkeys_case.main()
