"""compare.py's output folder and its check (#5512): it writes only into a new or empty folder or one it made before,
never emptying a folder of the user's named by mistake, and it names every picture a side didn't draw.

    .github/ci/check.py --test config/companion/kit/compare_test.py
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compare  # noqa: E402


class CompareOutTest(unittest.TestCase):
    def test_refuses_a_folder_it_did_not_make(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "window"))
            keep = os.path.join(tmp, "window", "holiday.jpg")
            open(keep, "w").close()
            with self.assertRaises(SystemExit):
                compare.prepare_out(tmp)
            self.assertTrue(os.path.exists(keep))

    def test_new_and_its_own_folders_are_made_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "out")
            compare.prepare_out(out)                  # new
            old = os.path.join(out, "phone", "desk-frame.png")
            open(old, "w").close()
            compare.prepare_out(out)                  # its own, drawn anew
            self.assertFalse(os.path.exists(old))
            self.assertTrue(all(os.path.isdir(os.path.join(out, n)) for n, _, _ in compare.WIDTHS))

    def test_missing_pictures_named(self):
        with tempfile.TemporaryDirectory() as tmp:
            compare.prepare_out(tmp)
            for n, _, _ in compare.WIDTHS:
                for part, _ in compare.PARTS:
                    for side in ("desk", "web"):
                        open(os.path.join(tmp, n, f"{side}-{part}.png"), "w").close()
            self.assertEqual(compare.missing(tmp), [])
            os.remove(os.path.join(tmp, "tablet", "web-search.png"))
            self.assertEqual(compare.missing(tmp), ["tablet/web-search.png"])


if __name__ == "__main__":
    unittest.main()
