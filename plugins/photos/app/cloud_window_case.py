"""For the tests of Photos' window with Photos Cloud (cloud_*window_test.py): what the window says and what `photos cloud` does, and a
library whose originals are only in the cloud (a folder, by rclone)"""
import contextlib
import json
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import window_test  # noqa: E402

PHOTOS = str(Path(__file__).resolve().parents[1] / "bin/photos")


class Base(window_test.Window):
    def cloud(self, *args, env=None):
        r = subprocess.run([PHOTOS, "cloud", *args, "--json"], env=env or self.app.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def says(self, *words, seconds=25):
        """The window's words, once all of these are among them"""
        s = self.app.until(lambda s: all(any(w in t for t in s["texts"]) for w in words), seconds)
        for w in words:
            self.assertTrue(any(w in t for t in s["texts"]), f"{w!r} isn't in {s['texts']}")
        return s["texts"]

    def stands(self, title):
        return self.until(lambda s: (s.get("cloud") or {}).get("title") == title and not s["cloudBusy"])

    def becomes(self, test):
        """`photos cloud status`, once test holds: a change of the window's goes there by a command of its own"""
        end = time.monotonic() + 20
        while not test(s := self.cloud("status")):
            self.assertLess(time.monotonic(), end, s)
            time.sleep(0.2)
        return s


class Freed(Base):
    def setUp(self):
        def fill(home, env):
            for y in (2020, 2021, 2022):
                self.add(home, f"{y}.jpg", taken=f"{y}:01:01 12:00:00")
            self.cloud("setup", str(home / "box"), env=env)
            self.cloud("upload", env=env)
            self.cloud("verify", env=env)
            self.cloud("free", "on", "--limit", "0.001mb", env=env)
            with contextlib.closing(sqlite3.connect(next((home / ".local/state/nightdrive/photos").glob("cloud-*.db")))) as db, db:
                db.execute("UPDATE photos SET sent = 1")        # what was sent today stays
            self.assertEqual(self.cloud("free", env=env)["removed"], 3)
        self.app = window_test.appkeys.App("plugins/photos/app", fill)
        self.addCleanup(self.app.close)
        self.top = self.app.home / "Pictures"
        self.until(lambda s: s["count"] == 3)


# Their own tests alone, not those of the class they are built on
for name in [n for n in dir(window_test.Window) if n.startswith("test_")]:
    setattr(Base, name, None)
