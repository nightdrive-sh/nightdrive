#!/usr/bin/env python3
"""Forge's meshes: STL and OBJ read, broken files refused, holes closed, an inside-out model turned (#4468): `.github/ci/check.py --test plugins/forge/lib/mesh_test.py`."""
import os
import struct
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mesh  # noqa: E402
import shapes  # noqa: E402


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "a")

    def put(self, data):
        with open(self.path, "wb") as f:
            f.write(data)

    def test_text_stl(self):
        shapes.write_stl(self.path, shapes.box(10, 20, 30))
        m = mesh.read_stl(self.path)
        self.assertEqual(m.size().round(3).tolist(), [10, 20, 30])
        self.assertAlmostEqual(m.volume(), 6000, 2)

    def test_binary_stl_that_begins_with_solid(self):
        c = shapes.box(10, 20, 30).corners()
        self.put(b"solid".ljust(80) + struct.pack("<I", len(c))
                 + b"".join(struct.pack("<12fH", 0, 0, 0, *t.reshape(-1), 0) for t in c))
        self.assertAlmostEqual(mesh.read_stl(self.path).volume(), 6000, 2)

    def test_obj_with_quads_and_indices_from_the_end(self):
        self.put(b"v 0 0 0\nv 10 0 0\nv 10 10 0\nv 0 10 0\nvn 0 0 1\nf 1//1 2//1 3//1 4//1\nf -4 -3 -2\n")
        self.assertEqual(mesh.read_obj(self.path).f.tolist(), [[0, 1, 2], [0, 2, 3], [0, 1, 2]])

    def test_broken_files_are_told(self):
        for data, read in ((b"", mesh.read_stl), (b"not a model", mesh.read_stl), (b"vertex 1 2 3\n", mesh.read_stl),
                           (b"vertex 1 2 x\n" * 3, mesh.read_stl), (b"v 0 0 0\nf 1 2 3\n", mesh.read_obj),
                           (b"vertex nan 0 0\n" * 3, mesh.read_stl)):
            self.put(data)
            with self.subTest(data=data), self.assertRaises(mesh.ModelError):
                read(self.path)


class Repair(unittest.TestCase):
    def test_touching_triangles_share_points(self):
        m = shapes.box(10, 10, 10)
        loose = mesh.Mesh(m.corners().reshape(-1, 3), np.arange(36).reshape(-1, 3))
        fixed, told = mesh.repair(loose)
        self.assertEqual((len(fixed.v), told), (8, {"filled": 0, "flipped": False, "open": 0}))

    def test_a_hole_is_closed(self):
        for gone in ((2,), (2, 3)):
            fixed, told = mesh.repair(shapes.box(10, 10, 10, without=gone))
            self.assertEqual((told["filled"], told["open"]), (1, 0))
            self.assertAlmostEqual(fixed.volume(), 1000, 3)

    def test_inside_out_is_turned(self):
        m = shapes.box(10, 10, 10)
        fixed, told = mesh.repair(mesh.Mesh(m.v, m.f[:, ::-1]))
        self.assertTrue(told["flipped"])
        self.assertAlmostEqual(fixed.volume(), 1000, 3)

    def test_doubles_and_flat_triangles_go(self):
        m = shapes.box(10, 10, 10)
        fixed, _ = mesh.repair(mesh.Mesh(m.v, np.concatenate([m.f, m.f[:1, [1, 2, 0]], [[0, 0, 1]]])))
        self.assertEqual(len(fixed.f), 12)


if __name__ == "__main__":
    unittest.main()
