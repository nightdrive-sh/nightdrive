#!/usr/bin/env python3
"""The shared keys in Claude's access (kit/appkeys_case.py, #5667): the areas as they are before anything is chosen, in a
home of the test's own, where a key may change them."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class ClaudeAccess(appkeys_case.Case):
    APP, FOLDER = "claude-access", "config/claude-access"
    PLACES = {"areas": ["j"]}

    # More areas than show at once, so the list says itself where the pick is
    def pick(self, s):
        return s["lists"][0]["current"]

    def count(self, s):
        return s["lists"][0]["count"]


if __name__ == "__main__":
    appkeys_case.main()
