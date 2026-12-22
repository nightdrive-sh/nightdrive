#!/usr/bin/env python3
"""The shared keys in Displays (kit/appkeys_case.py, #5667), with three made-up screens: stand-ins answer for
hypr/scripts/arrange and display, so no key reaches a real one."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402

SIZES = [(1000, 700), (1100, 700), (1200, 700)]
SCREENS = [{"id": "TEST-%d" % i, "key": "TEST-%d" % i, "name": "Screen %d" % i, "kind": "external", "w": w, "h": h,
            "x": 1500 * i, "y": 0, "on": True, "note": "", "away": False, "main": i == 0} for i, (w, h) in enumerate(SIZES)]
# A step puts the screen that way, so the window has something to show of it
ARRANGE = """#!/usr/bin/python3
import json, sys
state = __file__ + ".json"
with open(state) as f:
    screens = json.load(f)
if sys.argv[2:3] == ["step"]:
    s = next(s for s in screens if s["id"] == sys.argv[3])
    dx, dy = {"left": (-1, 0), "right": (1, 0), "above": (0, -1), "below": (0, 1)}[sys.argv[4]]
    s["x"], s["y"] = s["x"] + dx * 1500, s["y"] + dy * 800
    with open(state, "w") as f:
        json.dump(screens, f)
print(json.dumps({"screens": screens}))
"""


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Displays(appkeys_case.Case):
    APP, FOLDER = "displays", "config/displays"
    PLACES = {"screens": ["Tab"]}
    STUBS = {"hyprctl": "#!/bin/sh\nexit 1\n"}

    def ready(self, s):
        return self.pick(s) >= 0

    def pick(self, s):
        # The panel says the size of the picked screen, and each has its own
        return next((i for i, (w, h) in enumerate(SIZES) if any(t.endswith("looks like %d × %d" % (w, h)) for t in s["texts"])), -1)

    def count(self, s):
        return len(SIZES)

    @classmethod
    def fill(cls, home, env):
        # A link to the checkout's own in testwin's home: a folder of links in its place, so the stand-ins stay here
        scripts = home / ".config/hypr/scripts"
        scripts.unlink()
        scripts.mkdir()
        for f in (ROOT / "config/hypr/scripts").iterdir():
            if f.name not in ("arrange", "display"):
                (scripts / f.name).symlink_to(f)
        (scripts / "arrange.json").write_text(json.dumps(SCREENS))
        for name, text in (("arrange", ARRANGE), ("display", "#!/bin/sh\nexit 0\n")):
            (scripts / name).write_text(text)
            (scripts / name).chmod(0o755)


if __name__ == "__main__":
    appkeys_case.main()
