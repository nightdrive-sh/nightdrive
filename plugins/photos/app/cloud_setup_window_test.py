"""Photos Cloud set up in Photos' window (#5861)"""
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cloud_window_case  # noqa: E402
import window_test  # noqa: E402


@unittest.skipUnless(shutil.which("rclone"), "needs rclone")
class SetUp(cloud_window_case.Base):
    def setUp(self):
        command = "plugins/photos/bin/photos"       # what the window asks of it, kept to be looked at

        def fill(home, env):
            (home.parent / "tree" / command).chmod(0o755)
            self.add(home, "a.jpg")
            conf = home / ".config/rclone/rclone.conf"
            conf.parent.mkdir(parents=True)
            conf.write_text(f"[here]\ntype = alias\nremote = {home / 'box'}\n")
        # No Storage Box is asked for real: the first thing sent to one is a question of its key
        self.app = window_test.appkeys.App("plugins/photos/app", fill, stubs={"ssh-keyscan": "#!/bin/sh\nexit 1\n"},
                                           stand_ins={command: f'#!/bin/sh\necho "$*" >> ~/asked\nexec {cloud_window_case.PHOTOS} "$@"\n'})
        self.addCleanup(self.app.close)
        self.until(lambda s: s["count"] == 1)

    def test_a_place_rclone_has(self):
        self.assertIsNone(self.state()["cloud"])
        self.app.press("ctrl+,", "Down", "Down")
        self.says("Or use a place you have in rclone", "Use here:Photos")
        self.app.press("Tab", "Tab", "Tab", "Return")       # the box's button, the place, the folder
        self.stands("Up to date")
        self.assertTrue((self.app.home / "box/Photos/a.jpg").exists())
        self.assertFalse(self.cloud("status")["free"])
        self.app.press("Down")
        self.says("Before this", "Check the Cloud")
        self.app.press("r")                                 # not before that
        self.assertNotIn("Use at most", self.app.state()["texts"])
        self.assertFalse(self.cloud("status")["free"])

    def test_a_cloud_that_has_the_library_from_before(self):
        """Its record is lost: it is read once, by one run"""
        self.cloud("setup", "here:Photos")
        self.cloud("upload")
        for p in (self.app.home / ".local/state/nightdrive/photos").glob("cloud-*.db*"):
            p.unlink()
        (self.app.home / ".config/nightdrive/photos-cloud.json").unlink()
        self.app.press("ctrl+,", "Down", "Down")
        self.says("Use here:Photos")
        self.app.press("Tab", "Tab", "Tab", "Return")
        self.stands("Up to date")
        self.assertEqual(self.cloud("status")["cloud"]["count"], 1)
        self.assertEqual([x for x in (self.app.home / "asked").read_text().splitlines() if x.startswith("cloud start")], ["cloud start --json rebuild"])

    def test_a_box_that_does_not_answer(self):
        self.app.press("ctrl+,", "Down", "Down")
        self.says("Set Up a Storage Box…")
        self.app.press("b", "Return")
        self.says("Sign in to it")
        self.app.press("u", "1", "Return", "p", "w", "Return")
        self.says("u1.your-storagebox.de")
        self.assertNotIn("storagebox", (self.app.home / ".config/rclone/rclone.conf").read_text())
        self.app.press("Escape", "Escape")
        self.assertIn("Or use a place you have in rclone", self.app.state()["texts"])


if __name__ == "__main__":
    unittest.main()
