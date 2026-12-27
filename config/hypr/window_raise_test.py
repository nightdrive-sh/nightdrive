#!/usr/bin/env python3
"""Whatever brings a window up does it with NIGHTDRIVE_RAISE (window-raise.lua, #6158): a bare hl.dsp.focus on a window
leaves a floating one under the others. A new bare one fails here until it is changed, or listed below with its reason."""

import os
import re
import subprocess
import unittest

REPO = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../.."))
BARE = re.compile(r"dsp\.focus\(\{\{?\s*window\b")
# file: (how many, why the drawing order is left alone)
ALLOWED = {
    "config/hypr/window-raise.lua": (1, "the function itself"),
    "config/hypr/bindings.lua": (1, "NIGHTDRIVE_PLACE: the tiled window to split"),
    "config/hypr/monitor-focus.lua": (1, "the arrows: they move the focus, as Hyprland's own do"),
    "config/hypr/welcome.lua": (1, "a window that just opened, on top already"),
    "config/hypr/window-groups.lua": (3, "tabs moved in the tiling"),
    "config/hypr/scripts/reopen": (1, "the browser, only for the key that reopens its window"),
    "config/hypr/scripts/windows": (1, "close --focus: gives back the focus an undo took"),
    "config/quickshell/PolkitWatch.qml": (1, "a prompt that just opened, on top already"),
    "plugins/files/lib/pickrun.py": (1, "a picker that just opened, on top already"),
}


class Raise(unittest.TestCase):
    def test_no_bare_focus(self):
        listed = subprocess.run(["git", "-C", REPO, "ls-files", "-z", "--", "bin", "config", "plugins"],
                                capture_output=True, text=True, check=True).stdout.split("\0")
        found = {}
        for name in listed:
            path = os.path.join(REPO, name)
            if not name or name.endswith(("_test.py", ".md")) or os.path.islink(path) or not os.path.isfile(path):
                continue
            with open(path, encoding="utf-8", errors="ignore") as f:
                n = len(BARE.findall(f.read()))
            if n:
                found[name] = n
        self.assertEqual(found, {name: n for name, (n, _) in ALLOWED.items()},
                         "bring a window up with NIGHTDRIVE_RAISE (config/hypr/window-raise.lua)")


if __name__ == "__main__":
    unittest.main()
