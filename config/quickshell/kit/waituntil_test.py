#!/usr/bin/env python3
"""The tests' shared wait (waituntil.py): `.github/ci/check.py --test config/quickshell/kit/waituntil_test.py`."""
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import waituntil  # noqa: E402


class Wait(unittest.TestCase):
    def after(self, looks, value="there"):
        """A state that comes at that many looks"""
        left = [looks]

        def check():
            left[0] -= 1
            return value if left[0] <= 0 else ""
        return check

    def test_what_came(self):
        self.assertEqual(waituntil.until(self.after(3), every=0), "there")
        self.assertEqual(waituntil.seen(self.after(3), every=0), "there")

    def test_what_never_came_is_said(self):
        with self.assertRaisesRegex(AssertionError, r"(?s)never came in 0 s: the list \(last: \[\]\).*the log"):
            waituntil.until(lambda: [], "the list", seconds=0, said=lambda: "the log")
        self.assertEqual(waituntil.seen(lambda: [], seconds=0), [])

    def test_one_that_has_ended_fails_at_once(self):
        def ended():
            raise AssertionError("killed by SIGSEGV")
        began = time.monotonic()
        with self.assertRaisesRegex(AssertionError, "SIGSEGV"):
            waituntil.until(lambda: False, alive=ended)
        self.assertLess(time.monotonic() - began, waituntil.HANG / 2)

    def test_held_up_past_the_ceiling_it_looks_once_more(self):
        """A machine that stops the test between two looks: the state came meanwhile."""
        clock = [0]

        def stopped(_seconds):
            clock[0] += 1000
        with mock.patch.object(waituntil, "time", mock.Mock(monotonic=lambda: clock[0], sleep=stopped)):
            self.assertEqual(waituntil.until(lambda: clock[0] and "there"), "there")


if __name__ == "__main__":
    unittest.main()
