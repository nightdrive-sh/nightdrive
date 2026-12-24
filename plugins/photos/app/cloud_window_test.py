#!/usr/bin/env python3
"""Photos' window with Photos Cloud (a folder, by rclone): opening an original that is only there fetches it, one that can't come
is said (#5860), and its settings, details and set-up (#5861)"""
import contextlib
import json
import shutil
import sqlite3
import subprocess
import sys
import time
import unittest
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


@unittest.skipUnless(shutil.which("rclone"), "needs rclone")
class Cloud(Base):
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

    def test_how_it_stands_and_its_settings(self):
        self.stands("Up to date")
        self.app.call("photos", "openCloud")
        self.says("Only in the cloud", "Last read back whole", "Towards the limit")
        self.app.press("ctrl+,")
        self.assertNotIn("Last read back whole", self.says("Make room on this computer"))
        self.app.press("s")
        self.becomes(lambda s: not s["auto"])
        self.app.press("r")
        self.becomes(lambda s: not s["free"])
        # On again asks first, and the limit is the one there was: the field's whole gigabytes aren't it
        self.app.press("r")
        self.says("Keep only the newest")
        self.assertFalse(self.cloud("status")["free"])
        self.app.press("Return")
        self.assertEqual(self.becomes(lambda s: s["free"])["limit"], 1000)
        self.app.press("Escape")
        self.assertEqual(self.cloud("status")["limit"], 1000)

    def test_the_limit_as_typed(self):
        self.stands("Up to date")
        self.app.call("photos", "openSettings")
        self.says("Make room on this computer")
        limits = lambda: {self.cloud("status")["limit"] for _ in range(6)}      # noqa: E731
        # Half typed it is nothing yet, however long it takes, and Escape takes it back
        self.app.press("l", "3")
        self.says("Set the Limit to 3 GB")
        time.sleep(1.5)
        self.assertEqual(limits(), {1000})
        self.app.press("Escape")
        self.assertFalse([t for t in self.app.state()["texts"] if "Set the Limit" in t])
        # More of them stay: at once, and it stays so with the panel open and closed
        self.app.press("l", "2", "5", "Return")
        self.becomes(lambda s: s["limit"] == 25 * 10**9)
        self.assertEqual(limits(), {25 * 10**9})
        self.app.press("Escape")
        self.assertEqual(limits(), {25 * 10**9})
        # Fewer: asked first
        self.app.call("photos", "openSettings")
        self.says("Make room on this computer")
        self.app.press("l", "1", "0", "Return")
        self.says("Keep only the newest 10 GB")
        self.assertEqual(limits(), {25 * 10**9})
        self.app.press("Return")
        self.becomes(lambda s: s["limit"] == 10 * 10**9)
        self.assertEqual(limits(), {10 * 10**9})
        # Another program's change is shown, and not taken back
        self.cloud("free", "--limit", "70GB")
        self.app.press("Escape")
        self.app.call("photos", "openSettings")
        self.says("70")
        self.assertEqual(limits(), {70 * 10**9})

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
        self.stands("1 to go")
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
        began = time.monotonic()
        self.app.ask({"keys": ["r"], "quiet": 0})
        self.becomes(lambda s: not s["free"])
        self.assertLess(time.monotonic() - began, 12)
        self.assertFalse(list(self.top.glob("*.jpg")))

    def test_kept_on_this_computer(self):
        self.stands("Up to date")
        self.app.press("Home")
        first = self.state()["file"]
        self.app.press("shift+F10")
        self.says("Keep on This Computer")
        self.app.press("Down", "Down", "Down", "Down", "Down", "Return")
        self.becomes(lambda s: s["kept"] == 1)
        self.assertEqual([p.name for p in self.top.glob("*.jpg")], [first])


@unittest.skipUnless(shutil.which("rclone"), "needs rclone")
class SetUp(Base):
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
                                           stand_ins={command: f'#!/bin/sh\necho "$*" >> ~/asked\nexec {PHOTOS} "$@"\n'})
        self.addCleanup(self.app.close)
        self.until(lambda s: s["count"] == 1)

    def test_a_place_rclone_has(self):
        self.assertIsNone(self.state()["cloud"])
        self.app.press("ctrl+,")
        self.says("Or a place rclone has", "Use here:Photos")
        self.app.press("Tab", "Tab", "Tab", "Return")       # the box's button, the place, the folder
        self.stands("Up to date")
        self.assertTrue((self.app.home / "box/Photos/a.jpg").exists())
        self.assertFalse(self.cloud("status")["free"])
        self.says("Before it can be on, the whole cloud has to be read back once.")
        self.app.press("r")                                 # not before that
        self.assertFalse(self.cloud("status")["free"])

    def test_a_cloud_that_has_the_library_from_before(self):
        """Its record is lost: it is read once, by one run"""
        self.cloud("setup", "here:Photos")
        self.cloud("upload")
        for p in (self.app.home / ".local/state/nightdrive/photos").glob("cloud-*.db*"):
            p.unlink()
        (self.app.home / ".config/nightdrive/photos-cloud.json").unlink()
        self.app.press("ctrl+,")
        self.says("Use here:Photos")
        self.app.press("Tab", "Tab", "Tab", "Return")
        self.stands("Up to date")
        self.assertEqual(self.cloud("status")["cloud"]["count"], 1)
        self.assertEqual([x for x in (self.app.home / "asked").read_text().splitlines() if x.startswith("cloud start")], ["cloud start --json rebuild"])

    def test_a_box_that_does_not_answer(self):
        self.app.press("ctrl+,")
        self.says("Set Up a Storage Box…")
        self.app.press("b", "Return")
        self.says("Sign in to it")
        self.app.press("u", "1", "Return", "p", "w", "Return")
        self.says("u1.your-storagebox.de")
        self.assertNotIn("storagebox", (self.app.home / ".config/rclone/rclone.conf").read_text())
        self.app.press("Escape", "Escape")
        self.assertIn("Or a place rclone has", self.app.state()["texts"])


# Their own tests alone, not those of the class they are built on
for name in [n for n in dir(window_test.Window) if n.startswith("test_")]:
    for one in (Base, Cloud, SetUp):
        if name not in vars(one):
            setattr(one, name, None)


if __name__ == "__main__":
    unittest.main()
