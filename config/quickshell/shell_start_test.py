#!/usr/bin/env python3
"""What shell.qml makes after the bar's first frame stays out of what it loads before it (#6051): a type named in
shell.qml is compiled at the start even inside a loader that isn't active, so these go by their files only."""

import re
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
LATER = ("ShellLauncher", "ShellCards", "ShellDialogs")


def code(name):
    return re.sub(r"//.*", "", (HERE / f"{name}.qml").read_text())


def types(text):
    return set(re.findall(r"\b([A-Z]\w+)\s*\{", text))


class Later(unittest.TestCase):
    def test_their_parts_are_not_in_the_shell(self):
        parts = {t for f in LATER for t in types(code(f)) if (HERE / f"{t}.qml").exists()} - {"OutsideClick"}
        self.assertIn("Launcher", parts)
        self.assertEqual((parts | set(LATER)) & types(code("shell")), set())

    def test_the_shell_makes_each_of_them(self):
        for f in LATER:
            self.assertIn(f'Part, "{f}.qml"', code("shell"))
        # a loader compiles its file as soon as it has one, active or not
        self.assertNotRegex(code("shell"), r"LazyLoader \{[^}]*source:")


if __name__ == "__main__":
    unittest.main()
