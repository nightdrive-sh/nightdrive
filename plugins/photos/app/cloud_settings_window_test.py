"""Photos Cloud's settings and details in Photos' window (#5861)"""
import shutil
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cloud_window_case  # noqa: E402


@unittest.skipUnless(shutil.which("rclone"), "needs rclone")
class Settings(cloud_window_case.Freed):
    def test_how_it_stands_and_its_settings(self):
        self.stands("Up to date")
        self.app.call("photos", "openCloud")
        self.says("Only in the cloud", "Last full check", "Space used here")
        self.app.press("ctrl+,")
        self.assertNotIn("Last full check", self.says("Overview", "On this computer"))
        self.app.press("s", "r")                            # not on this page
        self.assertEqual([self.cloud("status")[k] for k in ("auto", "free")], [True, True])
        self.app.press("Down", "Down")
        self.says("Upload new photos automatically")
        self.app.press("s")
        self.becomes(lambda s: not s["auto"])
        self.app.press("Down")
        self.says("Use at most")
        self.app.press("r")
        self.becomes(lambda s: not s["free"])
        # On again asks first, and the limit is the one there was: the field's whole gigabytes aren't it
        self.app.press("r")
        self.says("Oldest photos (only in the cloud)", "Photos that are only in the cloud still show here")
        self.assertFalse(self.cloud("status")["free"])
        self.app.press("Escape")                            # the question alone, and nothing is on
        self.assertIn("On This Computer", self.app.state()["texts"])
        self.assertFalse(self.cloud("status")["free"])
        self.app.press("r", "Return")
        self.assertEqual(self.becomes(lambda s: s["free"])["limit"], 1000)
        self.app.press("Escape")
        self.assertEqual(self.cloud("status")["limit"], 1000)

    def test_the_limit_as_typed(self):
        self.stands("Up to date")
        def opened():
            self.app.call("photos", "openSettings")
            self.app.press("Down", "Down", "Down")
            return self.says("Free up space", "Use at most")
        opened()
        limits = lambda: {self.cloud("status")["limit"] for _ in range(6)}      # noqa: E731
        # Half typed it is nothing yet, however long it takes, and Escape takes it back
        self.app.press("l", "3")
        self.says("GB on this computer", "Save")
        time.sleep(1.5)
        self.assertEqual(limits(), {1000})
        self.app.press("Escape")
        self.assertNotIn("Save", self.app.state()["texts"])
        # Nor is what isn't a number
        self.app.press("l", "BackSpace", "Return")
        self.assertIn("Save", self.app.state()["texts"])
        self.app.press("Escape")
        # More of them stay, and it stays so with the panel closed
        self.app.press("l", "2", "5", "Return")
        self.becomes(lambda s: s["limit"] == 25 * 10**9)
        self.app.press("Escape")
        self.assertEqual(limits(), {25 * 10**9})
        opened()
        self.app.press("l", "1", "0", "Return")
        self.becomes(lambda s: s["limit"] == 10 * 10**9)
        self.assertEqual(limits(), {10 * 10**9})
        # Another program's change is shown, and not taken back
        self.cloud("free", "--limit", "70GB")
        self.app.press("Escape")
        opened()
        self.says("Use at most 70 GB")
        self.app.press("l", "Return")
        self.assertEqual(limits(), {70 * 10**9})

    def test_a_question_gone_from_sight_is_not_answered(self):
        """Its field had the keys, and ⏎ then turned freeing up space on (the review of #6259)"""
        self.stands("Up to date")
        self.app.call("photos", "openSettings")
        self.app.press("Down", "Down", "Down", "r")
        self.becomes(lambda s: not s["free"])
        self.app.until(lambda s: "Change" not in s["texts"])
        self.app.press("r")
        self.says("The limit is now 1 kB", "Oldest photos (only in the cloud)")
        record = next((self.app.home / ".local/state/nightdrive/photos").glob("cloud-*.db"))
        away = record.with_suffix(".away")
        record.rename(away)
        self.add(self.app.home, "new.jpg")                  # the window asks how the cloud stands
        self.stands("The cloud’s record is lost")
        self.assertNotIn("Oldest photos (only in the cloud)", self.app.state()["texts"])
        away.rename(record)
        self.add(self.app.home, "newer.jpg")
        self.stands("2 to upload")                          # well again, so an answer would be carried out
        self.app.press("Return")
        self.assertFalse(self.cloud("status")["free"])

    def test_a_setting_does_not_wait_for_originals(self):
        """Removal turned off while many originals come: at once, not once they are here"""
        slow = self.app.home / ".local/bin/rclone"
        slow.write_text('#!/bin/bash\n[[ " $* " == *" cat "* ]] && sleep 15\nexec %s "$@"\n' % shutil.which("rclone"))
        slow.chmod(0o755)
        self.addCleanup(slow.unlink)
        self.stands("Up to date")
        self.app.press("Home", "shift+F10")
        self.says("Keep on This Computer")
        self.app.press("Down", "Down", "Down", "Down", "Down", quiet=0)
        self.app.ask({"keys": ["Return"], "quiet": 0})
        self.app.call("photos", "openSettings")
        self.app.ask({"keys": ["Down", "Down", "Down"], "quiet": 0})
        began = time.monotonic()
        self.app.ask({"keys": ["r"], "quiet": 0})
        self.becomes(lambda s: not s["free"])
        self.assertLess(time.monotonic() - began, 12)
        self.assertFalse(list(self.top.glob("*.jpg")))


if __name__ == "__main__":
    unittest.main()
