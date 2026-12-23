#!/usr/bin/env python3
"""A right click is an AppRightTap, never a TapHandler for the right button alone (#5824).

A touch has no button, so a TapHandler with acceptedButtons: Qt.RightButton takes every tap of a finger: in Files a tap
picked the file and opened its menu. AppRightTap leaves the touch screen out. What it does with a real touchEvent is
tested on Files' rows (plugins/files/app/hands_test.py); this finds the next handler written the old way.

Run through `.github/ci/check.py --test config/quickshell/kit/righttap_test.py`."""

# verify-scans: *.qml
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
# The handler up to its first inner block, where its own acceptedButtons is; not after //, nor AppRightTap itself
ALONE = re.compile(r"(?m)^(?:(?!//).)*?\bTapHandler\s*\{[^{}]*?\bacceptedButtons:\s*Qt\.RightButton[ \t]*(?=$|[;}])")


def lines(src):
    return [src.count("\n", 0, m.end()) + 1 for m in ALONE.finditer(src)]


class RightTap(unittest.TestCase):
    def test_no_handler_for_the_right_button_alone(self):
        found = [f"{path.relative_to(ROOT)}:{line}" for top in ("config", "plugins")
                 for path in sorted((ROOT / top).rglob("*.qml"))
                 if path.name != "AppRightTap.qml" and not path.is_symlink() for line in lines(path.read_text())]
        self.assertEqual(found, [], "make these an AppRightTap (qs.kit)")

    def test_the_part_leaves_the_touch_screen_out(self):
        src = (ROOT / "config/quickshell/kit/AppRightTap.qml").read_text()
        self.assertIn("acceptedDevices: PointerDevice.AllDevices & ~PointerDevice.TouchScreen", src)

    def test_the_pattern(self):
        self.assertEqual(lines("TapHandler { acceptedButtons: Qt.RightButton; onTapped: a() }"), [1])
        self.assertEqual(lines("Item {\n    TapHandler {\n        enabled: x\n        acceptedButtons: Qt.RightButton\n    }\n}"), [4])
        self.assertEqual(lines("TapHandler { acceptedButtons: Qt.LeftButton | Qt.RightButton; onTapped: a() }"), [])
        self.assertEqual(lines("// TapHandler { acceptedButtons: Qt.RightButton }"), [])


if __name__ == "__main__":
    unittest.main()
