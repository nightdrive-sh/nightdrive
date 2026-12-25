"""For the tests of Photos Cloud when things break (cloud_faults*_test.py): some photos, and the run after a fault"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloud_case import Case  # noqa: E402


class Broken(Case):
    def begin(self, n=4):
        for i in range(n):
            self.add(f"A/{i}.jpg")
        self.set_up()

    def whole(self, **more):
        """The next run mends it, and there is nothing left for the one after"""
        got = self.photos("upload")
        self.assertEqual((got["failed"], got["error"]), ([], None))
        for k, n in more.items():
            self.assertEqual(got[k], n, k)
        self.assertMirrored()
        got = self.photos("upload")
        self.assertEqual((got["uploaded"], got["moved"], got["trashed"]), (0, 0, 0))
        self.assertIsNone(self.photos("status")["last_error"])
