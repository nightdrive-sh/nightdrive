#!/usr/bin/env python3
"""No app's AppMenu has a property or function of its own under a name AppMenu uses itself: that one hides AppMenu's, and the
menu fails without a word (Maps' `place` over place(): a right click opened nothing, #6000)."""
# verify-scans-text: AppMenu
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
NAME = r"(?:readonly |required )*(?:property [\w<>]+|function|signal) (\w+)"


def clashes(text, own):
    """The names of AppMenu's own that a file's menus declare again"""
    return [n for m in re.finditer(r"^( *)(?:component \w+: )?AppMenu \{\n(.*?)^\1\}", text, re.M | re.S)
            for n in re.findall("^" + m[1] + "    " + NAME, m[2], re.M) if n in own]


class Names(unittest.TestCase):
    OWN = set(re.findall("^    " + NAME, (ROOT / "config/quickshell/kit/AppMenu.qml").read_text(), re.M))

    def test_a_clash_is_seen(self):
        self.assertIn("place", self.OWN)
        self.assertEqual(clashes("    AppMenu {\n        property var place: null\n        property var row\n    }\n", self.OWN), ["place"])

    def test_no_menu_hides_appmenus_own(self):
        files = [f for top in ("plugins", "config") for f in (ROOT / top).rglob("*.qml") if "AppMenu {" in f.read_text()]
        self.assertGreater(len(files), 10)
        self.assertEqual([(str(f.relative_to(ROOT)), n) for f in files for n in clashes(f.read_text(), self.OWN)], [])


if __name__ == "__main__":
    unittest.main()
