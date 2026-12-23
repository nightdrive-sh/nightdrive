#!/usr/bin/env python3
"""Photos' window with originals that are only in the cloud (a folder, by rclone): opening one fetches it, and one that can't
come is said (#5860)"""
import contextlib
import json
import shutil
import sqlite3
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import window_test  # noqa: E402

PHOTOS = str(Path(__file__).resolve().parents[1] / "bin/photos")


@unittest.skipUnless(shutil.which("rclone"), "needs rclone")
class Cloud(window_test.Window):
    def setUp(self):
        def fill(home, env):
            for y in (2020, 2021, 2022):
                self.add(home, f"{y}.jpg", taken=f"{y}:01:01 12:00:00")
            def cloud(*args):
                return json.loads(subprocess.run([PHOTOS, "cloud", *args, "--json"], env=env, capture_output=True, check=True).stdout)
            cloud("setup", str(home / "box"))
            cloud("upload")
            cloud("verify")
            cloud("free", "on", "--limit", "0.0001mb")
            with contextlib.closing(sqlite3.connect(next((home / ".local/state/nightdrive/photos").glob("cloud-*.db")))) as db, db:
                db.execute("UPDATE photos SET sent = 1")        # what was sent today stays
            self.assertEqual(cloud("free")["removed"], 3)
        self.app = window_test.appkeys.App("plugins/photos/app", fill)
        self.addCleanup(self.app.close)
        self.top = self.app.home / "Pictures"
        self.until(lambda s: s["count"] == 3)

    def test_opening_one_fetches_it(self):
        self.assertFalse((self.top / "2021.jpg").exists())
        s = self.show("2021.jpg")
        self.assertEqual((s["read"], s["failed"]), ([80, 60], False))
        self.assertTrue((self.top / "2021.jpg").exists())
        (self.app.home / "box").rename(self.app.home / "away")
        self.assertTrue(self.show("2020.jpg")["failed"])
        said = "This photo can’t be fetched from the cloud now"
        self.assertIn(said, self.app.until(lambda s: said in s["texts"])["texts"])
        (self.app.home / "away").rename(self.app.home / "box")
        self.show("2021.jpg")
        self.app.call("photos", "open", "2020.jpg")         # asked again
        self.until(lambda s: s["open"] == "2020.jpg" and s["whole"])


# Its own tests alone, not those of the class it is built on
for name in [n for n in dir(window_test.Window) if n.startswith("test_") and n not in vars(Cloud)]:
    setattr(Cloud, name, None)


if __name__ == "__main__":
    unittest.main()
