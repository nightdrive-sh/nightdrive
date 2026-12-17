#!/usr/bin/env python3
"""The screen the screensaver's face goes on (#4062): the Main display when it is on, else an external one, never a
virtual screen."""

import importlib.machinery
import importlib.util
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
_loader = importlib.machinery.SourceFileLoader("main_screen", os.path.join(HERE, "main-screen"))
_spec = importlib.util.spec_from_loader("main_screen", _loader)
ms = importlib.util.module_from_spec(_spec)
_loader.exec_module(ms)


def scr(sid, kind, on=True, main=False):
    return {"id": sid, "kind": kind, "on": on, "main": main}


class Pick(unittest.TestCase):
    def test_main_display(self):
        self.assertEqual(ms.pick([scr("eDP-1", "builtin"), scr("DP-1", "external"),
                                  scr("HDMI-A-1", "external", main=True)]), "HDMI-A-1")

    def test_builtin_as_main(self):
        self.assertEqual(ms.pick([scr("eDP-1", "builtin", main=True), scr("DP-1", "external")]), "eDP-1")

    def test_main_off_gives_an_external(self):
        # The lid closed on a laptop chosen as the Main display
        self.assertEqual(ms.pick([scr("eDP-1", "builtin", on=False, main=True), scr("DP-1", "external")]), "DP-1")

    def test_never_virtual(self):
        self.assertEqual(ms.pick([scr("HEADLESS-IPAD", "virtual"), scr("eDP-1", "builtin")]), "eDP-1")

    def test_none(self):
        self.assertEqual(ms.pick([]), "")
        self.assertEqual(ms.pick([scr("HEADLESS-IPAD", "virtual")]), "")


if __name__ == "__main__":
    unittest.main()
