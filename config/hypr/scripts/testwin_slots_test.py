#!/usr/bin/env python3
"""testwin's slots on its one test screen (#4213): `.github/ci/check.py --test config/hypr/scripts/testwin_slots_test.py`.
Windows of the screenshot widths go side by side without overlapping, a window waits when there's no room, and the
slot files that sessions share read back as written."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testwin_slots as ts  # noqa: E402

SW, SH = ts.screen_size(1.0)


def slot(x, y, w, h):
    return {"x": x, "y": y, "w": w, "h": h}


def apart(a, b):
    """Two slots don't overlap, a GAP at least between them."""
    return (a["x"] + a["w"] + ts.GAP <= b["x"] or b["x"] + b["w"] + ts.GAP <= a["x"] or
            a["y"] + a["h"] + ts.GAP <= b["y"] or b["y"] + b["h"] + ts.GAP <= a["y"])


def fill(sizes):
    taken = []
    for w, h in sizes:
        spot = ts.free_spot(taken, w, h, SW, SH)
        if spot is None:
            break
        taken.append(slot(spot[0], spot[1], w, h))
    return taken


class FreeSpot(unittest.TestCase):
    def test_first_in_the_corner(self):
        self.assertEqual(ts.free_spot([], 1400, 900, SW, SH), (0, 0))

    def test_four_default_windows_fit_apart(self):
        taken = fill([(1400, 900)] * 4)
        self.assertEqual(len(taken), 4)
        for i, a in enumerate(taken):
            self.assertTrue(a["x"] + a["w"] <= SW and a["y"] + a["h"] <= SH)
            for b in taken[i + 1:]:
                self.assertTrue(apart(a, b), (a, b))

    def test_the_screenshot_widths_side_by_side(self):
        taken = fill([(1400, 900), (720, 900), (560, 900), (420, 900)])
        self.assertEqual(len(taken), 4)
        self.assertEqual({t["y"] for t in taken}, {0})   # one row: 3100 px with the gaps

    def test_none_when_full(self):
        taken = fill([(1400, 900)] * 4)
        self.assertIsNone(ts.free_spot(taken, 1400, 900, SW, SH))
        self.assertIsNotNone(ts.free_spot(taken, 400, 300, SW, SH))   # a small one still fits beside them

    def test_a_freed_slot_is_used_again(self):
        taken = fill([(1400, 900)] * 3)
        first = taken.pop(0)
        self.assertEqual(ts.free_spot(taken, 1400, 900, SW, SH), (first["x"], first["y"]))

    def test_too_big(self):
        self.assertIsNone(ts.free_spot([], SW + 1, 100, SW, SH))

    def test_scale_keeps_the_pixels(self):
        self.assertEqual(ts.screen_size(2.0), (SW // 2, SH // 2))
        self.assertEqual(ts.screen_name(1.0), "HEADLESS-AGENT-X100")
        self.assertEqual(ts.screen_name(1.5), "HEADLESS-AGENT-X150")


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.was = ts.DIR, ts.WIN_DIR
        ts.DIR = self.tmp.name
        ts.WIN_DIR = os.path.join(self.tmp.name, "win")

    def tearDown(self):
        ts.DIR, ts.WIN_DIR = self.was
        self.tmp.cleanup()

    def test_round_trip(self):
        d = {"output": "HEADLESS-AGENT-X200", "x": 20, "y": 940, "w": 420, "h": 300, "scale": 2.0, "pid": 1234}
        with ts.Lock():
            ts.write_slot("TESTWIN-1", d)
        self.assertEqual(ts.read_slot("TESTWIN-1"), d)
        self.assertEqual(ts.slots(), {"TESTWIN-1": d})

    def test_owner_and_kept_round_trip(self):
        """testwin's own pid and --keep, so stale() can close a window whose testwin was killed (#4750)."""
        d = {"output": "O", "x": 0, "y": 0, "w": 1, "h": 1, "scale": 1.0, "pid": 7, "owner": 6, "kept": True, "software": True}
        with ts.Lock():
            ts.write_slot("TESTWIN-1", d)
        self.assertEqual(ts.read_slot("TESTWIN-1"), d)

    def test_logs_and_others_arent_slots(self):
        with ts.Lock():
            ts.write_slot("TESTWIN-1", {"output": "O", "x": 0, "y": 0, "w": 1, "h": 1, "scale": 1, "pid": 1})
        for junk in ("TESTWIN-1.tmp", "HEADLESS-AGENT-5", "TESTWIN-2"):
            open(os.path.join(ts.WIN_DIR, junk), "w").close()   # TESTWIN-2 empty: unreadable
        self.assertEqual(list(ts.slots()), ["TESTWIN-1"])

    def test_no_dir(self):
        self.assertEqual(ts.slots(), {})


if __name__ == "__main__":
    unittest.main()
