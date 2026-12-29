"""Photos' window with Photos Cloud (a folder, by rclone): opening an original that is only there fetches it, one that can't come
is said, and it can be moved, deleted and kept here (#5860)"""
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cloud_window_case  # noqa: E402


@unittest.skipUnless(shutil.which("rclone"), "needs rclone")
class Cloud(cloud_window_case.Freed):
    def test_opening_one_fetches_it(self):
        self.assertFalse((self.top / "2021.jpg").exists())
        s = self.show("2021.jpg")
        self.assertEqual((s["read"], s["failed"]), ([80, 60], False))
        self.assertTrue((self.top / "2021.jpg").exists())
        (self.app.home / "box").rename(self.app.home / "away")
        self.assertTrue(self.show("2020.jpg")["failed"])
        said = "This photo can’t be downloaded from the cloud now"
        self.assertIn(said, self.app.until(lambda s: said in s["texts"])["texts"])
        (self.app.home / "away").rename(self.app.home / "box")
        self.show("2021.jpg")
        self.app.call("photos", "open", "2020.jpg")         # asked again
        self.until(lambda s: s["open"] == "2020.jpg" and s["whole"])

    def test_what_is_wrong_is_listed(self):
        (self.app.home / "box/2021.jpg").write_bytes(b"rotten")
        self.app.call("photos", "open", "2021.jpg")
        self.stands("Damaged in the cloud")
        self.app.press("Escape")
        self.app.call("photos", "openCloud")
        self.says("2021.jpg", "Its copy in the cloud is damaged or missing.")

    def test_moved_and_deleted_without_fetching(self):
        """The cloud is out of reach, and it is done and undone all the same"""
        self.stands("Up to date")
        box = self.app.home / "box"
        box.rename(self.app.home / "away")
        self.app.press("Home")
        first = self.state()["file"]
        self.app.press("d")
        s = self.until(lambda s: s["count"] == 2 and s["trash"] == 1 and not s["busy"])
        self.assertIn("1 photo moved to Trash", s["toast"])
        self.stands("1 to upload")
        self.app.press("ctrl+z")
        self.until(lambda s: s["count"] == 3 and s["trash"] == 0 and not s["busy"])
        self.app.press("Home", "d")
        self.until(lambda s: s["trash"] == 1 and not s["busy"])
        self.app.call("photos", "view", "/trash")
        self.until(lambda s: s["file"] == f".photos-trash/files/{first}")
        (self.app.home / "away").rename(box)
        self.assertEqual(self.cloud("upload")["moved"], 1)
        self.assertTrue((box / ".photos-trash/files" / first).exists())
        self.assertFalse(list(self.top.rglob("*.jpg")))

    def test_kept_on_this_computer(self):
        self.stands("Up to date")
        self.app.press("Home")
        first = self.state()["file"]
        self.app.press("shift+F10")
        self.says("Keep on This Computer")
        self.app.press("Down", "Down", "Down", "Down", "Down", "Return")
        self.becomes(lambda s: s["kept"] == 1)
        self.assertEqual([p.name for p in self.top.glob("*.jpg")], [first])


if __name__ == "__main__":
    unittest.main()
