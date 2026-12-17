#!/usr/bin/env python3
"""testwin's guards on a picture (#4241): `.github/ci/check.py --test config/hypr/scripts/testwin_shot_test.py`.
A picture all of one colour (the black one under the login screen) is caught, one with anything else in it isn't,
and the lock is looked for only among this session's processes, as presence.py does. A layer over the test screen
(the screensaver's, #4897) is named."""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testwin_shot as tw  # noqa: E402


def ppm(w, h, pixels):
    return f"P6\n{w} {h}\n255\n".encode() + bytes(pixels)


class OneColour(unittest.TestCase):
    def test_black(self):
        self.assertEqual(tw.one_colour(ppm(1400, 900, [0, 0, 0] * 1400 * 900)), "#000000")

    def test_any_one_colour(self):
        self.assertEqual(tw.one_colour(ppm(3, 2, [0x22, 0x22, 0x33] * 6)), "#222233")

    def test_one_pixel_apart(self):
        px = [0, 0, 0] * 1400 * 900
        px[-1] = 1                    # the last pixel's blue: a window drawn black all but a corner
        self.assertIsNone(tw.one_colour(ppm(1400, 900, px)))

    def test_channels_not_bytes(self):
        # Grey levels that repeat as bytes but not as pixels (0x10 0x10 0x20 …) aren't one colour
        self.assertIsNone(tw.one_colour(ppm(2, 1, [0x10, 0x10, 0x20, 0x10, 0x20, 0x10])))

    def test_header_whitespace(self):
        self.assertEqual(tw.one_colour(b"P6 2 1 255\n" + bytes([9, 9, 9] * 2)), "#090909")

    def test_not_a_ppm(self):
        for bad in (b"", b"\x89PNG\r\n", b"P6\n2 2\n255\n\0\0\0", b"P6\n1 1\n65535\n\0\0\0\0\0\0"):
            with self.assertRaises(ValueError):
                tw.one_colour(bad)

    def test_blank_without_grim(self):
        with mock.patch.object(tw.subprocess, "run", side_effect=FileNotFoundError):
            self.assertIsNone(tw.blank("0,0 10x10"))


class Locked(unittest.TestCase):
    def runs(self, found):
        """subprocess.run answering pgrep: a pid for the patterns in found."""
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            return mock.Mock(stdout="123\n" if cmd[-1] in found else "")
        return calls, run

    def test_own_lock(self):
        calls, run = self.runs({"[q]s -p .*/greeter/lock\\.qml"})
        with mock.patch.object(tw.subprocess, "run", run):
            self.assertTrue(tw.locked())
        # This session's only: a sandbox container's lock runs as the same user
        self.assertIn("--ns", calls[0])

    def test_hyprlock(self):
        with mock.patch.object(tw.subprocess, "run", self.runs({"hyprlock"})[1]):
            self.assertTrue(tw.locked())

    def test_unlocked(self):
        with mock.patch.object(tw.subprocess, "run", self.runs(set())[1]):
            self.assertFalse(tw.locked())

    def test_no_pgrep(self):
        with mock.patch.object(tw.subprocess, "run", side_effect=FileNotFoundError):
            self.assertFalse(tw.locked())


def layer(ns, x, y, w, h, pid=1):
    return {"namespace": ns, "x": x, "y": y, "w": w, "h": h, "pid": pid}


class Covering(unittest.TestCase):
    """The layers named when a picture is all one colour (#4897): the screensaver's black window over the test screen,
    as `hyprctl -j layers` gave it then."""
    SLOT = (-40000, -40000, 1400, 900)

    def layers(self, **levels):
        return {"HEADLESS-AGENT-X100": {"levels": {"0": [layer("wallpaper", -40000, -40000, 3840, 2160)], **levels}},
                "HDMI-A-1": {"levels": {"3": [layer("nightdrive-bar", 2560, 0, 2560, 36)]}}}

    def test_screensaver(self):
        got = tw.covering(self.layers(**{"3": [layer("nightdrive-clock", -40000, -40000, 3840, 2160)]}),
                          "HEADLESS-AGENT-X100", self.SLOT, lambda pid: False)
        self.assertEqual(got, ["nightdrive-clock"])

    def test_background_and_other_screens_not(self):
        # The wallpaper is under the windows, the bar on another screen
        self.assertEqual(tw.covering(self.layers(), "HEADLESS-AGENT-X100", self.SLOT, lambda pid: False), [])

    def test_beside_the_slot_not(self):
        beside = layer("osd", -40000 + 1400, -40000, 200, 100)
        self.assertEqual(tw.covering(self.layers(**{"2": [beside]}), "HEADLESS-AGENT-X100", self.SLOT,
                                     lambda pid: False), [])

    def test_test_programs_own(self):
        own = layer("quicklook", -39900, -39900, 400, 300, pid=77)
        self.assertEqual(tw.covering(self.layers(**{"3": [own]}), "HEADLESS-AGENT-X100", self.SLOT,
                                     lambda pid: pid == 77), [])

    def test_no_screen_or_no_json(self):
        self.assertEqual(tw.covering(self.layers(), "HEADLESS-AGENT-X200", self.SLOT, lambda pid: False), [])
        self.assertEqual(tw.covering([], "HEADLESS-AGENT-X100", self.SLOT, lambda pid: False), [])


if __name__ == "__main__":
    unittest.main()
