#!/usr/bin/env python3
"""gamepad-home's buttons (#4589): `.github/ci/check.py --test config/hypr/scripts/gamepad_home_test.py`. Y (Games'
Game Mode) and X (a game's page) by the controller's maker, nothing sent while Games isn't open, and Steam's notice before a
game answered with A or B, once Steam has had the time to hear them itself (#5940). evdev is a stand-in with the kernel's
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
        gh = self.gh = load()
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
        self.press("BTN_NORTH", XBOX)       # X
        self.press("BTN_NORTH", SONY)       # triangle, in Y's place
        self.press("BTN_WEST", SONY)        # square, in X's
        self.assertEqual(self.sent, [("pad", b) for b in "yxyx"])

    def test_the_others_as_before(self):
        self.pads.armed = True
        for name in ("BTN_SOUTH", "BTN_EAST", "BTN_TL", "BTN_TR"):
            self.press(name, XBOX)
        self.assertEqual(self.sent, [("pad", b) for b in ("a", "b", "lb", "rb")])

    def test_nothing_while_games_is_closed(self):
        self.press("BTN_WEST", XBOX)
        self.press("BTN_SOUTH", XBOX)
        self.assertEqual(self.sent, [])


class Notice(Buttons):
    """What holds the start is a stand-in; games_notices_test.py has Steam's log and window"""
    test_y_by_the_maker = test_the_others_as_before = test_nothing_while_games_is_closed = None

    def setUp(self):
        super().setUp()
        self.now, self.held, self.answers, self.told = 100.0, "42", [], []
        self.pads.devs = {"/dev/input/event9": types.SimpleNamespace()}
        self.pads.notices = types.SimpleNamespace(read=lambda: self.held)
        self.running, self.skips = "", []
        for target, name, new in (
                (self.gh.time, "monotonic", lambda: self.now), (self.gh, "tell", lambda *a: self.told.append(a)),
                (self.gh.games_library, "steam_game_running", lambda: self.running),
                (self.gh.games_library, "steam_games", lambda: [{"id": "steam:42", "name": "Tape to Tape"}]),
                (self.gh.games_notices, "answer", self.answers.append),
                (self.gh.games_notices, "skip_recommended", lambda: self.skips.append(1) or len(self.skips) > 1)):
            p = mock.patch.object(target, name, new)
            p.start()
            self.addCleanup(p.stop)

    def later(self, seconds):
        self.now += seconds
        self.pads.tick()

    def test_a_goes_on_and_b_cancels_when_steam_didnt_hear(self):
        self.pads.look_at_steam()
        self.assertIn("Tape to Tape", self.told[0][0])
        for button, yes in (("BTN_SOUTH", True), ("BTN_EAST", False)):
            self.answers.clear()
            self.press(button, XBOX)
            self.assertLess(self.pads.timeout(), 1, "it wakes for it")
            self.later(0.1)
            self.assertEqual(self.answers, [])
            self.later(1)
            self.later(1)
            self.assertEqual(self.answers, [yes])
        self.assertEqual((self.sent, len(self.told)), ([], 1))

    def test_steam_took_the_press_itself(self):
        self.pads.look_at_steam()
        self.press("BTN_SOUTH", XBOX)
        self.held = ""
        self.later(1)
        self.held = "42"
        self.press("BTN_SOUTH", XBOX)
        self.running = "7"                          # a game started meanwhile
        self.later(1)
        self.assertEqual(self.answers, [])

    def test_no_notice_no_answer(self):
        self.held = ""
        self.pads.look_at_steam()
        self.press("BTN_SOUTH", XBOX)
        self.later(1)
        self.held, self.running = "42", "7"         # another game has the controller
        self.pads.look_at_steam()
        self.press("BTN_SOUTH", XBOX)
        self.later(1)
        self.running, self.pads.devs = "", {}       # no controller here
        self.pads.look_at_steam()
        self.assertEqual((self.answers, self.told), ([], []))

    def test_games_open_over_it_has_the_buttons(self):
        self.pads.look_at_steam()
        self.pads.armed = True
        self.press("BTN_SOUTH", XBOX)
        self.assertEqual((self.sent, self.pads.reply), ([("pad", "a")], None))

    def test_the_other_notice_is_turned_off_once_steam_is_away(self):
        for _ in range(3):
            self.pads.look_at_steam()
        self.assertEqual(len(self.skips), 1, "Steam runs: not asked all the time")
        for _ in range(3):
            self.now += self.gh.SKIP_EVERY
            self.pads.look_at_steam()
        self.assertEqual(len(self.skips), 2, "done")


if __name__ == "__main__":
    unittest.main()
