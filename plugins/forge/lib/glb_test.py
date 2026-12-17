#!/usr/bin/env python3
"""The 3D view's .glb: whole, and smooth only where the model is (#4469): `.github/ci/check.py --test plugins/forge/lib/glb_test.py`."""
import json
import os
import struct
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glb  # noqa: E402
import shapes  # noqa: E402


class Glb(unittest.TestCase):
    def test_the_file(self):
        box = shapes.box(30, 20, 10).on_bed()
        b = glb.data(box)
        magic, version, size = struct.unpack("<4sII", b[:12])
        self.assertEqual((magic, version, size), (b"glTF", 2, len(b)))
        n, kind = struct.unpack("<I4s", b[12:20])
        doc = json.loads(b[20:20 + n])
        self.assertEqual((kind, n % 4), (b"JSON", 0))
        self.assertEqual(doc["buffers"][0]["byteLength"], len(b) - 28 - n)
        self.assertEqual((doc["accessors"][0]["min"], doc["accessors"][0]["max"]), ([-15, -10, 0], [15, 10, 10]))
        self.assertEqual(doc["accessors"][0]["count"], 3 * len(box.f))

    def test_a_box_has_edges_and_a_ball_has_none(self):
        self.assertTrue(np.allclose(np.abs(glb.normals(shapes.box(30, 20, 10))).max(axis=2), 1))
        # A long side beside short ones stays as flat as it is
        hook = shapes.profile([(0, 0), (62, 0), (62, 22), (52, 22), (52, 10), (10, 10), (10, 40), (0, 40)], 18)
        self.assertTrue(np.allclose(np.abs(glb.normals(hook)).max(axis=2), 1))
        ball = shapes.ball(10)
        out = ball.corners() - [0, 0, 10]
        out /= np.linalg.norm(out, axis=2)[:, :, None]
        # Not at the poles: the test's ball has its points many times over there
        side = np.abs(out[:, :, 2]).max(axis=1) < 0.9
        self.assertGreater(np.einsum("ijk,ijk->ij", glb.normals(ball), out)[side].min(), 0.99)


if __name__ == "__main__":
    unittest.main()
