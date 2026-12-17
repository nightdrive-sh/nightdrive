#!/usr/bin/env python3
"""view.py's clipboard rules (#5059): `.github/ci/check.py --test config/connect/clipsync_test.py`."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
from clipsync import ClipSync  # noqa: E402


class Clip(unittest.TestCase):
    def test_nothing_before_the_handshake(self):
        c = ClipSync()
        self.assertIsNone(c.to_send("here"))   # GTK's first owner-change, the connection not up yet
        c.ready()
        self.assertEqual(c.to_send("here"), "here")   # sent once it is (initialized() asks for it)

    def test_the_far_copy_isnt_sent_back_but_a_copy_here_again_is(self):
        c = ClipSync()
        c.ready()
        c.from_server("foo")
        self.assertIsNone(c.to_send("foo"))   # our clipboard set from there: its owner changed
        self.assertEqual(c.to_send("bar"), "bar")
        self.assertEqual(c.to_send("foo"), "foo")   # copied here again: the other side has "bar" now
        self.assertIsNone(c.to_send("foo"))
        self.assertIsNone(c.to_send(""))


if __name__ == "__main__":
    unittest.main()
