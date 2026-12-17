#!/usr/bin/env python3
"""A model's picture: a PNG with the model in the middle and clear around it, without specks (#4468): `.github/ci/check.py --test plugins/forge/lib/render_test.py`."""
import os
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render  # noqa: E402
import shapes  # noqa: E402


class Render(unittest.TestCase):
    def test_a_box(self):
        p = render.draw(shapes.box(20, 20, 20).on_bed(), 128)
        alpha = p[:, :, 3]
        self.assertEqual((alpha[0].max(), alpha[-1].max(), alpha[:, 0].max()), (0, 0, 0))
        self.assertTrue((alpha[44:84, 44:84] == 255).all())
        # Its three sides in sight have each their shade
        self.assertGreaterEqual(len(set(p[30:98, 64, 0].tolist()) | set(p[70, 30:98, 0].tolist())), 3)

    def test_the_file_and_nothing_half_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "new", "a.png")
            render.picture(shapes.ball(10), path)
            with open(path, "rb") as f:
                head = f.read(24)
            self.assertEqual(head[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(struct.unpack(">II", head[16:]), (render.SIZE, render.SIZE))
            self.assertEqual(os.listdir(os.path.dirname(path)), ["a.png"])


if __name__ == "__main__":
    unittest.main()
