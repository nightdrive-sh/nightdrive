#!/usr/bin/env python3
"""Which way up a model prints: turned only when that is clearly better (#4468): `.github/ci/check.py --test plugins/forge/lib/orient_test.py`."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import orient  # noqa: E402
import shapes  # noqa: E402

T = [(0, 0), (10, 0), (10, 30), (40, 30), (40, 35), (-30, 35), (-30, 30), (0, 30)]


class Orient(unittest.TestCase):
    def test_a_good_way_up_is_kept(self):
        for m in (shapes.box(20, 20, 20), shapes.box(100, 50, 5), shapes.ball(15)):
            self.assertIsNone(orient.best(m))

    def test_a_t_is_laid_down(self):
        m = orient.best(shapes.profile(T, 10))
        self.assertAlmostEqual(m.size()[2], 10, 5)
        self.assertGreater(m.volume(), 0)

    def test_a_tilted_box_is_put_on_its_face(self):
        a = np.radians(33)
        tilt = [[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]]
        m = orient.best(shapes.box(40, 30, 10).turned(tilt))
        self.assertAlmostEqual(m.size()[2], 10, 5)

    def test_turn_is_a_rotation_to_straight_down(self):
        for d in ((0, 0, -1), (0, 0, 1), (1, 0, 0), (0.6, 0, 0.8), (0.36, 0.48, -0.8)):
            r = orient.turn(d)
            np.testing.assert_allclose(r @ np.array(d, dtype=float), [0, 0, -1], atol=1e-12)
            self.assertAlmostEqual(np.linalg.det(r), 1)


if __name__ == "__main__":
    unittest.main()
