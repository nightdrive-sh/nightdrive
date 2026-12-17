#!/usr/bin/env python3
"""gamepad-home's buttons (#4589): `.github/ci/check.py --test config/hypr/scripts/gamepad_home_test.py`. Y (Games'
Game Mode) by the controller's maker, and nothing sent while Games isn't open. evdev is a stand-in with the kernel's
codes, so it runs without python3-evdev and reads no controller."""

import importlib.machinery
import importlib.util
import os
import sys
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
XBOX, SONY = 0x045E, 0x054C
# linux/input-event-codes.h
CODES = {"EV_KEY": 1, "EV_ABS": 3, "BTN_SOUTH": 0x130, "BTN_EAST": 0x131, "BTN_NORTH": 0x133, "BTN_WEST": 0x134,
         "BTN_TL": 0x136, "BTN_TR": 0x137, "BTN_MODE": 0x13C, "KEY_HOMEPAGE": 172, "BTN_DPAD_UP": 0x220,
         "BTN_DPAD_DOWN": 0x221, "BTN_DPAD_LEFT": 0x222, "BTN_DPAD_RIGHT": 0x223, "ABS_X": 0, "ABS_Y": 1,
         "ABS_HAT0X": 16, "ABS_HAT0Y": 17}


def load():
    evdev = types.ModuleType("evdev")
    evdev.ecodes = types.SimpleNamespace(**CODES)
    loader = importlib.machinery.SourceFileLoader("gamepad_home", os.path.join(HERE, "gamepad-home"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("gamepad_home", loader))
    with mock.patch.dict(sys.modules, {"evdev": evdev}):
        loader.exec_module(module)
    return module


class Buttons(unittest.TestCase):
    def setUp(self):
        gh = load()
        self.pads = gh.Pads()
        self.sent = []

        def ipc(_app, *args):
            self.sent.append(args)
            return "ok"
        gh.ipc = ipc

    def press(self, name, vendor):
        dev = types.SimpleNamespace(info=types.SimpleNamespace(vendor=vendor))
        self.pads.event(dev, types.SimpleNamespace(type=CODES["EV_KEY"], code=CODES[name], value=1))

    def test_y_by_the_maker(self):
        self.pads.armed = True
        self.press("BTN_WEST", XBOX)        # Y
        self.press("BTN_NORTH", XBOX)       # X: nothing
        self.press("BTN_NORTH", SONY)       # triangle, in Y's place
        self.press("BTN_WEST", SONY)        # square: nothing
        self.assertEqual(self.sent, [("pad", "y"), ("pad", "y")])

    def test_the_others_as_before(self):
        self.pads.armed = True
        for name in ("BTN_SOUTH", "BTN_EAST", "BTN_TL", "BTN_TR"):
            self.press(name, XBOX)
        self.assertEqual(self.sent, [("pad", b) for b in ("a", "b", "lb", "rb")])

    def test_nothing_while_games_is_closed(self):
        self.press("BTN_WEST", XBOX)
        self.press("BTN_SOUTH", XBOX)
        self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
