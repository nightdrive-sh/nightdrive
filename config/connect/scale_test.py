#!/usr/bin/env python3
"""nightdrive connect's window scale (#5065): `.github/ci/check.py --test config/connect/scale_test.py`. The zoom each
choice gives (in GTK's logical pixels per pixel of the other screen), − and +, the user's words, and the choice kept per
computer in a throwaway state folder."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import scale  # noqa: E402


class Zoom(unittest.TestCase):
    def test_auto_shows_its_apps_as_large_as_here(self):
        # A PC at 1.25 from a laptop at 2: 2 / 1.25 = 1.6 real pixels each, which is 0.8 of GTK's (2 real ones)
        self.assertAlmostEqual(scale.zoom("auto", 1.25, 2) * 2, 1.6)
        self.assertAlmostEqual(scale.zoom("auto", 1.25, 1), 0.8)   # whatever the scale here
        self.assertAlmostEqual(scale.zoom("auto", 1, 1), 1)

    def test_a_number_is_a_display_scale_here(self):
        self.assertAlmostEqual(scale.zoom("2", 1.25, 2), scale.zoom("auto", 1.25, 2))
        self.assertAlmostEqual(scale.zoom("1", 1, 2), 0.5)   # pixel for pixel on the real screen

    def test_fit_and_unknown_scales(self):
        self.assertIsNone(scale.zoom("fit", 1.25, 2))
        self.assertAlmostEqual(scale.zoom("auto", 0, None), 1)

    def test_steps(self):
        self.assertEqual(scale.step("auto", 2, True), "2.5")
        self.assertEqual(scale.step("auto", 1.25, False), "1")
        self.assertEqual(scale.step("1.3", 1, True), "1.5")
        self.assertEqual(scale.step("3", 1, True), "3")
        self.assertEqual(scale.step("0.5", 1, False), "0.5")

    def test_parse(self):
        self.assertEqual(scale.parse(" Auto "), "auto")
        self.assertEqual(scale.parse("1.50"), "1.5")
        for bad in ("big", "0", "9", "", "nan"):
            with self.assertRaises(ValueError, msg=bad):
                scale.parse(bad)


class Remember(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.environ.get("XDG_STATE_HOME")
        os.environ["XDG_STATE_HOME"] = self.tmp.name

    def tearDown(self):
        if self.old is None:
            os.environ.pop("XDG_STATE_HOME", None)
        else:
            os.environ["XDG_STATE_HOME"] = self.old
        self.tmp.cleanup()

    def test_kept_per_computer(self):
        self.assertEqual(scale.remembered("pc"), "auto")
        scale.remember("pc", "1.5")
        scale.remember("mini", "fit")
        self.assertEqual(scale.remembered("pc"), "1.5")
        self.assertEqual(scale.remembered("mini"), "fit")
        scale.remember("pc", "auto")   # the default: forgotten
        self.assertEqual(scale.remembered("pc"), "auto")
        with open(scale.path()) as f:
            self.assertNotIn("pc", f.read())

    def test_bad_names_and_a_broken_file(self):
        scale.remember("-x", "2")
        self.assertFalse(os.path.exists(scale.path()))
        os.makedirs(os.path.dirname(scale.path()))
        with open(scale.path(), "w") as f:
            f.write('{"pc": "lots"')
        self.assertEqual(scale.remembered("pc"), "auto")


class Screen(unittest.TestCase):
    """The screen made on the other computer for the window (#5071)."""

    def test_one_of_its_pixels_is_one_of_the_windows(self):
        self.assertEqual(scale.screen(1200, 800, 2, "auto"), "2400x1600@2")
        self.assertEqual(scale.screen(1200, 800, 2, "fit"), "2400x1600@2")    # it always fits
        self.assertEqual(scale.screen(1200, 800, 2, "1"), "2400x1600@1")      # its apps half as large, twice the room
        self.assertEqual(scale.screen(1200, 800, 1, "2"), "1200x800@2")

    def test_the_scale_divides_the_size_into_whole_pixels(self):
        for here in (1, 1.066667, 1.25, 1.333333, 1.5, 1.6, 1.666667, 1.875, 2, 3):
            for choice in ("auto", "0.5", "1.75", "2.5"):
                for w, h in ((1002, 554), (1499, 971), (640, 417)):
                    size = scale.screen(w, h, here, choice)
                    (pw, ph), s = scale.pixels(size), float(size.split("@")[1])
                    for px, side, least in ((pw, w, 480), (ph, h, 300)):
                        self.assertAlmostEqual(px / s, round(px / s), 2, size)
                        # never past the window, unless the window is smaller than the least screen
                        self.assertTrue(px <= side * here + 1 or px / s < least + 120, (size, here, choice, side))
                    import farscreen
                    self.assertIsNotNone(farscreen.parse(size), size)

    def test_a_small_and_a_huge_window(self):
        self.assertEqual(scale.screen(100, 80, 1, "auto"), "480x300@1")
        self.assertEqual(scale.pixels(scale.screen(20000, 9000, 1, "auto")), (8192, 8192))


if __name__ == "__main__":
    unittest.main()
