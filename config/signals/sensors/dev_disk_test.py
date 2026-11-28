"""dev_disk.py's disk.low: told once when a disk goes low, again only after it had room (#3773)."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import dev_disk  # noqa: E402

GB = 10 ** 9


class DisksTest(unittest.TestCase):
    def setUp(self):
        self.sent, self.free = [], {"/": 50 * GB}
        self.d = dev_disk.Disks(lambda t, data: self.sent.append((t, data)), lambda: list(self.free),
                                lambda m: (self.free[m], 500 * GB))

    def test_once_until_room_again(self):
        self.d.check()
        self.assertEqual(self.sent, [])
        self.free["/"] = 8 * GB
        self.d.check()
        self.d.check()
        self.assertEqual(len(self.sent), 1)
        topic, data = self.sent[0]
        self.assertEqual((topic, data["mount"], data["free"], data["free_text"]), ("disk.low", "/", 8 * GB, "8.0 GB"))
        self.free["/"] = 12 * GB          # above the line but not 1.5 times it: still the same low
        self.d.check()
        self.free["/"] = 9 * GB
        self.d.check()
        self.assertEqual(len(self.sent), 1)
        self.free["/"] = 20 * GB
        self.d.check()
        self.free["/"] = 5 * GB
        self.d.check()
        self.assertEqual(len(self.sent), 2)

    def test_small_disk_by_share(self):
        d = dev_disk.Disks(lambda t, data: self.sent.append(data), lambda: ["/x"], lambda m: (8 * GB, 64 * GB))
        d.check()
        self.assertEqual(self.sent, [])      # 8 GB of 64: over 10%, not low
        d = dev_disk.Disks(lambda t, data: self.sent.append(data), lambda: ["/x"], lambda m: (6 * GB, 70 * GB))
        d.check()
        self.assertEqual(len(self.sent), 1)  # 6 GB of 70: under 10% and under 10 GB

    def test_unreadable_skipped(self):
        d = dev_disk.Disks(lambda t, data: self.sent.append(data), lambda: ["/gone"], lambda m: None)
        d.check()
        self.assertEqual(self.sent, [])

    def test_mounts_has_root(self):
        self.assertEqual(dev_disk.mounts()[0], "/")


if __name__ == "__main__":
    unittest.main()
