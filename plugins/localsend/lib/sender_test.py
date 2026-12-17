"""Sending a folder (#4807): only its regular files go, and what is left out (a broken link, a FIFO) is told in a
notification, as from Files there is no window."""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sender  # noqa: E402


class Folder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.trip = os.path.join(self.tmp, "Trip")
        os.mkdir(self.trip)
        with open(os.path.join(self.trip, "a.jpg"), "wb") as f:
            f.write(b"abc")
        os.symlink(os.path.join(self.tmp, "gone"), os.path.join(self.trip, "broken"))
        os.mkfifo(os.path.join(self.trip, "pipe"))

    def test_only_regular_files(self):
        skipped = []
        items = sender.file_items([self.trip], skipped)
        self.assertEqual([(i["name"], i["size"]) for i in items], [("Trip/a.jpg", 3)])
        self.assertEqual(sorted(skipped), ["Trip/broken", "Trip/pipe"])

    def test_skipped_is_told(self):
        with mock.patch.object(sender, "notify") as notify, mock.patch.object(sender, "pick_device", return_value=None):
            self.assertEqual(sender.send_files([os.path.join(self.trip, "broken")], None), 1)
        self.assertEqual(notify.call_count, 1)
        self.assertIn("can't be sent", notify.call_args.args[0])
        self.assertIn("broken", notify.call_args.args[1])


if __name__ == "__main__":
    unittest.main()
