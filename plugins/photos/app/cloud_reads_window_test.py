#!/usr/bin/env python3
"""Photos' window on a computer that only looks at a cloud, which another one writes: its photos are on the timeline and open, can't be
moved or deleted, and the panel says whose they are (#5862)"""
import json
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cloud_window_case  # noqa: E402
import window_test  # noqa: E402


@unittest.skipUnless(shutil.which("rclone"), "needs rclone")
class Reads(cloud_window_case.Base):
    def setUp(self):
        def fill(home, env):
            desk = home / "desk"
            for y in (2020, 2021, 2022):
                self.add(desk, f"{y}.jpg", taken=f"{y}:01:01 12:00:00")
            self.add(home, "own.jpg", taken="2019:01:01 12:00:00")
            other = {**env, "HOME": str(desk), **{f"XDG_{k}_HOME": str(desk / d) for k, d in
                     (("CONFIG", ".config"), ("STATE", ".local/state"), ("CACHE", ".cache"), ("DATA", ".local/share"))}}
            self.cloud("setup", str(home / "store/Photos"), env=other)
            self.cloud("upload", env=other)
            whose = home / "store/Photos/.nightdrive-cloud/library.json"
            whose.write_text(json.dumps({**json.loads(whose.read_text()), "machine": "another", "host": "desk"}))
            conf = home / ".config/rclone/rclone.conf"
            conf.parent.mkdir(parents=True, exist_ok=True)
            conf.write_text(f"[here]\ntype = alias\nremote = {home}/store\n")
        self.app = window_test.appkeys.App("plugins/photos/app", fill)
        self.addCleanup(self.app.close)
        self.box, self.top = self.app.home / "store", self.app.home / "Pictures"
        self.until(lambda s: s["count"] == 1)
        self.before = self.there()
        self.app.press("ctrl+,", "Down", "Down")
        self.says("Use here:Photos")
        self.app.press("Tab", "Tab", "Tab", "Return")
        self.stands("From desk")
        self.until(lambda s: s["count"] == 4)

    def there(self):
        return {str(p): p.is_file() and p.read_bytes() for p in self.box.rglob("*")}

    def tearDown(self):
        self.assertEqual(self.there(), self.before)

    def test_whose_it_is_and_what_can_be_done(self):
        self.says("desk writes this library", "Look for new photos automatically")
        self.app.press("d")
        texts = self.says("Written by", "Only looks at it", "Look for New Photos", "Write It from Here")
        self.assertFalse([t for t in texts if "Upload Now" in t or "Check the Cloud" in t])
        self.app.press("Escape")
        s = self.show("2021.jpg")
        self.assertEqual((s["read"], s["failed"]), ([80, 60], False))
        self.app.press("Escape")
        self.assertEqual([p.name for p in self.top.rglob("*.jpg")], ["own.jpg"])
        self.app.press("Home", "d")
        self.assertIn("only looks at it", self.until(lambda s: "looks" in s["toast"])["toast"])
        self.app.press("m")
        self.assertEqual((self.state()["count"], self.state()["trash"]), (4, 0))
        self.app.press("shift+F10")
        texts = self.says("Copy to Wallpapers")
        self.assertFalse([t for t in texts if t in ("Move to Trash", "Move to…", "Keep on This Computer", "Open in Files")])
        self.app.press("Escape", "End", "d")                # its own
        self.until(lambda s: s["count"] == 3 and s["trash"] == 1)

    def test_its_settings_and_leaving(self):
        self.app.press("Down")
        self.says("Use at most 10 GB for opened photos")
        self.app.press("l", "2", "5", "Return")
        self.becomes(lambda s: s["limit"] == 25 * 10**9)
        self.app.press("Up")
        self.app.press("s")
        self.becomes(lambda s: not s["auto"])
        self.app.press("x")
        self.says("Stop looking at desk’s library?")
        self.app.press("Return")
        self.until(lambda s: s["count"] == 1 and s["cloud"] is None)
        self.assertEqual([p.name for p in self.top.rglob("*.jpg")], ["own.jpg"])


for name in [n for n in dir(window_test.Window) if n.startswith("test_")]:
    if name not in vars(Reads):
        setattr(Reads, name, None)


if __name__ == "__main__":
    unittest.main()
