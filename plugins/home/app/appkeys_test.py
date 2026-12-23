#!/usr/bin/env python3
"""The shared keys in Home's window (kit/appkeys_case.py, #5667), on four made-up groups of four lights each. No Home
Assistant is set up in the test's home, so the pages show and no key can switch anything."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Home(appkeys_case.Case):
    APP, FOLDER = "home", "plugins/home/app"
    PLACES = {"groups": ["j"], "page": ["l", "j"], "narrow groups": ["j"], "narrow page": ["l", "j"]}
    STAYS = ("cli.py watch",)

    def ready(self, s):
        return any(n["label"] == "Group 0" for n in s["nav"])

    def right(self, token, a, b):
        # The sidebar's groups, without New group at its foot; a key that moves a group isn't one that picks another
        a, b = ({**s, "nav": [n for n in s["nav"] if n["label"].startswith("Group")]} for s in (a, b))
        moved = [n["label"] for n in b["nav"]] not in ([], sorted(n["label"] for n in b["nav"]))
        return not moved and super().right(token, a, b)

    @classmethod
    def fill(cls, home, env):
        rooms = [{"id": "group%d" % r, "name": "Group %d" % r,
                  "lights": [{"id": "light.lamp_%d_%d" % (r, i), "name": "Lamp %d" % i} for i in range(4)]} for r in range(4)]
        path = home / ".config/nightdrive/settings/home.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)            # testwin's home has the user's own, for the look
        path.write_text(json.dumps({"rooms": rooms}))


if __name__ == "__main__":
    appkeys_case.main()
