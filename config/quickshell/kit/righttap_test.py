#!/usr/bin/env python3
"""A TapHandler that doesn't take the left button leaves the touch screen out (#5824).

A touch has no button, so a TapHandler for the right button alone takes every tap of a finger: in Files a tap picked the
file and opened its menu, and the mouse's back and forward (AppMouseNav) took it as forward. A right click is the kit's
AppRightTap. What they do with a real touchEvent is tested on Files' rows (plugins/files/app/hands_test.py); this finds
the next handler written the old way.

Run through `.github/ci/check.py --test config/quickshell/kit/righttap_test.py`."""

# verify-scans: *.qml
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
# The handler up to its first inner block, where its own properties are; not after //
HANDLER = re.compile(r"(?m)^(?:(?!//).)*?\bTapHandler\s*\{([^{}]*)")
BUTTONS = re.compile(r"\bacceptedButtons:([^;\n]*)")


def lines(src):
    """The lines of the TapHandlers without the left button that take a touch"""
    out = []
    for m in HANDLER.finditer(src):
        buttons = BUTTONS.search(m.group(1))
        if buttons and not re.search("LeftButton|AllButtons", buttons.group(1)) and "~PointerDevice.TouchScreen" not in m.group(1):
            out.append(src.count("\n", 0, m.start(1)) + 1)
    return out


class RightTap(unittest.TestCase):
    def test_no_such_handler_takes_a_touch(self):
        found = [f"{path.relative_to(ROOT)}:{line}" for top in ("config", "plugins")
                 for path in sorted((ROOT / top).rglob("*.qml"))
                 if not path.is_symlink() for line in lines(path.read_text())]
        self.assertEqual(found, [], "make a right click an AppRightTap (qs.kit), another button's acceptedDevices as there")

    def test_the_pattern(self):
        self.assertEqual(lines("TapHandler { acceptedButtons: Qt.RightButton; onTapped: a() }"), [1])
        self.assertEqual(lines("Item {\n    TapHandler {\n        enabled: x\n        acceptedButtons: Qt.BackButton\n    }\n}"), [2])
        self.assertEqual(lines("TapHandler { acceptedButtons: Qt.LeftButton | Qt.RightButton; onTapped: a() }"), [])
        self.assertEqual(lines("TapHandler { acceptedButtons: Qt.RightButton\n"
                               "acceptedDevices: PointerDevice.AllDevices & ~PointerDevice.TouchScreen }"), [])
        self.assertEqual(lines("TapHandler {\n    acceptedButtons: Qt.AllButtons\n}"), [])       # PressGuard
        self.assertEqual(lines("// TapHandler { acceptedButtons: Qt.RightButton }"), [])


if __name__ == "__main__":
    unittest.main()
