#!/usr/bin/env python3
"""The sure rules: too big, a small base, overhangs; and the copies' places on the bed (#4468): `.github/ci/check.py --test plugins/forge/lib/rules_test.py`."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plate  # noqa: E402
import rules  # noqa: E402
import shapes  # noqa: E402

BED = (220, 220, 250)
# (x, z) from the front: a shelf out of a wall, a gate, a lip
SHELF = [(0, 0), (20, 0), (20, 30), (50, 30), (50, 35), (0, 35)]


def gate(span):
    return [(0, 0), (20, 0), (20, 30), (20 + span, 30), (20 + span, 0), (40 + span, 0), (40 + span, 35), (0, 35)]


class Fit(unittest.TestCase):
    def test_what_fits_is_left_alone(self):
        m = shapes.box(215, 100, 240)
        self.assertEqual(rules.fit(m, BED), (m, []))

    def test_a_long_one_goes_across_the_bed(self):
        m, lines = rules.fit(shapes.box(270, 20, 10), BED)
        self.assertLessEqual(m.size()[:2].max(), 218)
        self.assertAlmostEqual(m.volume(), 54000, 1)
        self.assertEqual(len(lines), 1)

    def test_a_tall_one_is_laid_down(self):
        m, lines = rules.fit(shapes.box(30, 30, 270), BED)
        self.assertAlmostEqual(m.size()[2], 30, 5)
        self.assertIn("another side", lines[0])

    def test_one_too_big_every_way_is_made_smaller(self):
        m, lines = rules.fit(shapes.box(436, 436, 436), BED)
        self.assertTrue((m.size() <= [218.001, 218.001, 250]).all())
        self.assertIn("50 %", lines[0])


class Overhangs(unittest.TestCase):
    def hangs(self, points):
        return rules.hanging(shapes.profile(points, 20).on_bed()) > 0

    def test_a_shelf_hangs_and_a_gate_is_bridged(self):
        self.assertTrue(self.hangs(SHELF))
        self.assertFalse(self.hangs(gate(15)))
        self.assertTrue(self.hangs(gate(60)))

    def test_a_lip_and_a_slope_print_as_they_are(self):
        self.assertFalse(self.hangs([(0, 0), (20, 0), (20, 30), (21.5, 30), (21.5, 35), (0, 35)]))
        self.assertFalse(self.hangs([(0, 0), (20, 0), (40, 30), (0, 30)]))

    def test_a_rounded_bottom(self):
        def rounded(r):
            side = [(40 - r + r * np.sin(a), r - r * np.cos(a)) for a in np.radians(range(0, 91, 10))]
            return side + [(40, 40), (0, 40)] + [(40 - x, z) for x, z in reversed(side)]
        self.assertFalse(self.hangs(rounded(2)))
        self.assertTrue(self.hangs(rounded(15)))

    def test_a_ball_gets_supports_and_a_brim(self):
        chosen, lines = rules.settings(shapes.ball(15).on_bed(), BED, {})
        self.assertEqual(chosen, {"support_material": "1", "brim_width": "5"})
        self.assertEqual(len(lines), 2)


class Settings(unittest.TestCase):
    def test_a_plain_box_gets_nothing(self):
        self.assertEqual(rules.settings(shapes.box(20, 20, 20).on_bed(), BED, {}), ({}, []))

    def test_a_tall_thin_one_gets_a_brim(self):
        self.assertIn("brim_width", rules.settings(shapes.box(8, 8, 100).on_bed(), BED, {})[0])

    def test_the_designers_choices_win(self):
        mine = {"support_material": "0", "brim_width": "0"}
        self.assertEqual(rules.settings(shapes.ball(15).on_bed(), BED, mine), (mine, []))

    def test_no_skirt_where_there_is_no_room(self):
        self.assertEqual(rules.settings(shapes.box(215, 50, 10).on_bed(), BED, {})[0], {"skirts": "0"})


class Plate(unittest.TestCase):
    def test_copies_are_on_the_bed_and_apart(self):
        size = (50, 30, 10)
        for brim in (0, 5):
            for n in range(1, plate.most(size, BED, brim) + 1):
                p = np.array(plate.places(n, size, BED, brim))
                self.assertEqual(len(p), n)
                self.assertTrue((p - np.array(size[:2]) / 2 - brim >= 0).all() and (p + np.array(size[:2]) / 2 + brim <= 220).all())
                for i in range(n):
                    gaps = np.abs(p[i] - np.delete(p, i, axis=0)) - np.array(size[:2])
                    self.assertTrue((gaps.max(axis=1) >= plate.GAP + 2 * brim - 1e-6).all())

    def test_one_is_in_the_middle_and_too_many_are_none(self):
        self.assertEqual(plate.places(1, (50, 30, 10), BED), [(110, 110)])
        self.assertEqual(plate.most((218, 218, 10), BED), 1)
        for n in (0, -1, plate.most((50, 30, 10), BED) + 1):
            self.assertIsNone(plate.places(n, (50, 30, 10), BED))


if __name__ == "__main__":
    unittest.main()
