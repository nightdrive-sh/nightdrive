#!/usr/bin/env python3
"""The shared keys in Controllers' window (kit/appkeys_case.py, #5756), on a drawn Launchkey (and a small device after it) with no service: hjkl and the
arrows go over the drawing, from the control picked to the one beside it."""
import json
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2] / "config/quickshell/kit"), str(HERE)]
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402
import fake_home  # noqa: E402

CONTROLS = [c["id"] for c in json.loads((HERE.parent / "devices/launchkey-mk3.json").read_text())["controls"]]
SIGNAL = re.compile(r"(?:launchkey|small)\.([a-z]+)(?:\.(\d+))?")


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Controllers(appkeys_case.Case):
    APP, FOLDER = "controllers", "plugins/controllers/app"
    PLACES = {"drawing": ["l"], "sidebar": ["Tab", "j"], "narrow drawing": ["l"], "narrow sidebar": ["Tab", "j"]}

    def ready(self, s):
        return "Knob 1" in s["texts"] and "Study light" in s["texts"]

    # The picked control is the one the pane is about; its rows are the actions, which no key of the drawing moves in
    def pick(self, s):
        found = next((m for t in s["texts"] if (m := SIGNAL.fullmatch(t))), None)
        return CONTROLS.index("".join(found.groups(""))) if found else -1

    def count(self, s):
        return len(CONTROLS)

    def right(self, token, a, b):
        if appkeys_case.OWNER[token] == "delete":
            return a["texts"] != b["texts"] and self.pick(a) == self.pick(b) and any(t.endswith(": No action") for t in b["texts"])
        return super().right(token, a, b)

    @classmethod
    def fill(cls, home, env):
        fake_home.fill(home)
        fake_home.devices(home, env)


if __name__ == "__main__":
    appkeys_case.main()
