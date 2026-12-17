#!/usr/bin/env python3
"""The layer being printed, counted once per G-code and then from where the last status was, a LAYER across two chunks
counted once (#4792): `.github/ci/check.py --test plugins/forge/lib/layers_test.py`."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import layers  # noqa: E402


class Layers(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "plate.gcode")
        # Uneven lines, so a LAYER falls across the small chunks below at different places
        self.data = b"".join(b";LAYER_CHANGE\n" + b"G1 X%d\n" % i * (i % 7 + 1) for i in range(200))
        with open(self.path, "wb") as f:
            f.write(self.data)
        self.size = len(self.data)

    def want(self, position):
        return self.data.count(layers.LAYER, 0, position), self.data.count(layers.LAYER)

    def test_every_position_as_the_whole_file_says(self):
        with mock.patch.object(layers, "CHUNK", 5):
            for position in [0, 1, 13, 14, 15, 100, 101, 1000, 1001, self.size - 1, self.size, self.size + 5]:
                with self.subTest(position=position):
                    self.assertEqual(layers.layer(self.path, position, self.size), self.want(position))
            # Back to the start, as a print begun again
            self.assertEqual(layers.layer(self.path, 50, self.size), self.want(50))
            for position in range(0, self.size, 37):
                self.assertEqual(layers.layer(self.path, position, self.size), self.want(position))

    def test_the_whole_file_is_counted_once(self):
        layers.layer(self.path, 100, self.size)
        read = []
        real = layers.count
        with mock.patch.object(layers, "count", side_effect=lambda f, a, b: read.append(b - a) or real(f, a, b)):
            self.assertEqual(layers.layer(self.path, 500, self.size), self.want(500))
        self.assertEqual(read, [500 - 100 + len(layers.LAYER) - 1])

    def test_another_file_or_none(self):
        self.assertEqual(layers.layer(self.path, 10, self.size + 1), (None, None))
        self.assertEqual(layers.layer(self.path, None, self.size), (None, None))
        self.assertEqual(layers.layer(self.path + ".none", 10, self.size), (None, None))
        layers.layer(self.path, self.size, self.size)
        # Sliced again to the same size: its time tells it apart
        with open(self.path, "wb") as f:
            f.write(b"x" * self.size)
        os.utime(self.path, ns=(1, 1))
        self.assertEqual(layers.layer(self.path, self.size, self.size), (0, 0))

    def test_a_broken_memo_is_counted_again(self):
        layers.layer(self.path, 10, self.size)
        with open(layers.memo_path(self.path), "w", encoding="utf-8") as f:
            f.write("{")
        self.assertEqual(layers.layer(self.path, 600, self.size), self.want(600))
        self.assertEqual(sorted(os.listdir(self.tmp.name)), [".plate.gcode.layers", "plate.gcode"])


if __name__ == "__main__":
    unittest.main()
