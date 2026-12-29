"""New photos fetched from iCloud at once and sent on to Photos Cloud (⌘R, FetchNow.qml), and fetched as Photos is opened (#6260), over the
made-up icloudpd of icloud_window_test.py"""
import fcntl
import json
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cloud_window_case  # noqa: E402
import icloud_window_test  # noqa: E402
import window_test  # noqa: E402
from icloud_apple_case import Scenario  # noqa: E402
from icloud_window_test import environment, photos  # noqa: E402


class Now(icloud_window_test.ICloud):
    def ready(self):
        """Signed in and set up, with everything of before fetched, and Photos Cloud a folder"""
        self.sign_in()
        self.type("123456")
        self.app.press("Return")
        self.says("Choose one to continue.")
        self.app.press("Escape")
        self.icloud("setup", "--all")
        self.assertEqual(self.icloud("fetch")["photos"], 3)
        self.box = self.app.home / "box"
        self.cloud("setup", str(self.box))
        self.cloud("upload")
        self.app.call("photos", "openSettings")         # it asks how they stand
        self.until(lambda s: (s["icloud"] or {}).get("title") == "Downloading is off" and (s["cloud"] or {}).get("title") == "Up to date")
        self.app.press("Escape")

    def card(self, text):
        return self.until(lambda s: text in s["toast"] and not s["fetching"])["toast"]

    def test_fetched_at_once_and_sent_on(self):
        """⌘R, from every view and with a photo open"""
        self.ready()
        self.how(photos=photos(4))
        self.app.press("ctrl+r")
        self.card("1 photo downloaded from iCloud")
        self.assertEqual(len(self.fetched()), 4)
        window_test.waituntil.until(lambda: list(self.box.rglob("IMG_3.JPG")), "the photo in the cloud")
        self.app.press("Return")
        self.until(lambda s: s["open"])
        self.app.press("ctrl+r")
        self.card("Nothing new in iCloud")
        self.app.press("Escape", "ctrl+,", "ctrl+r")    # with the settings open too
        self.card("Nothing new in iCloud")

    def test_apple_refuses_and_what_is_here_is_sent_all_the_same(self):
        self.ready()
        self.how(page="429")
        self.add(self.app.home, "b.jpg", taken="2026:02:01 12:00:00")
        self.app.press("ctrl+r")
        self.card("iCloud asks to slow down.")
        window_test.waituntil.until(lambda: list(self.box.rglob("b.jpg")), "the photo in the cloud")
        self.how(validate="421")
        self.app.press("ctrl+r")
        self.card("Apple asks to sign in again")

    def test_the_cloud_at_something_else(self):
        """What came is still said, and nothing is wrong"""
        self.ready()
        self.how(photos=photos(4))
        lock = next((self.app.home / ".local/state/nightdrive/photos").glob("cloud-*.lock"))
        with open(lock) as f:
            fcntl.flock(f, fcntl.LOCK_EX)               # as a verify has it
            self.app.press("ctrl+r")
            self.assertIn("Photos Cloud is at work", self.card("1 photo downloaded from iCloud"))
            time.sleep(0.5)                             # nothing comes over it
            self.assertIn("1 photo downloaded", self.state()["toast"])

    def test_without_icloud_it_only_uploads(self):
        self.app.press("ctrl+r")
        self.card("aren’t on")
        self.cloud("setup", str(self.app.home / "box"))
        self.app.call("photos", "openSettings")
        self.until(lambda s: s["cloud"])
        self.app.press("Escape", "ctrl+r")
        self.card("Uploading 1 file")
        window_test.waituntil.until(lambda: list((self.app.home / "box").rglob("a.jpg")), "the photo in the cloud")
        self.assertEqual(self.apple.asked(), [])


class Opened(icloud_window_test.ICloud):
    """Photos opened with photos from iCloud on: a fetch of its own, unless there was one just before"""
    def setUp(self):
        def fill(home, env):
            self.add(home, "a.jpg")
            self.apple = Scenario(home / "apple")
            environment(home, self.apple.path)
            self.apple.set(**self.given)
            state = home / ".local/state/nightdrive/photos"
            (state / "icloud/session").mkdir(parents=True)
            (state / "icloud/session/account").write_text("me")
            (state / "icloud/session/me.session").write_text("{}")
            for args in (("setup", "--all"), ("auto", "on"), ("fetch",)):
                r = window_test.appkeys.subprocess.run([cloud_window_case.PHOTOS, "icloud", *args, "--json"], env=env, capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            file = state / "icloud.json"
            was = json.loads(file.read_text())
            was["last"]["at"] -= self.AGO[self._testMethodName]
            file.write_text(json.dumps(was))
            self.given["photos"] = photos(4)
            self.apple.set(**self.given)
            self.apple.clear()
        self.how()
        self.app = window_test.appkeys.App("plugins/photos/app", fill, stays=("photos.py watch",))
        self.addCleanup(self.app.close)

    AGO = {"test_after_a_while": 400, "test_just_after_another": 100}

    def test_after_a_while(self):
        window_test.waituntil.until(lambda: len(self.fetched()) == 4, "the new photo")
        self.assertEqual(self.until(lambda s: s["icloud"] and s["icloud"]["title"] == "Up to date")["toast"], "")

    def test_just_after_another(self):
        self.until(lambda s: s["icloud"] and s["icloud"]["title"] == "Up to date" and s["cloud"] is None)
        time.sleep(2)               # nothing comes that could be waited for
        self.assertEqual(self.apple.asked(), [])


# Their own tests alone, not those of the class they are built on
for name in [n for n in dir(icloud_window_test.ICloud) if n.startswith("test_")]:
    setattr(Now, name, None)
    setattr(Opened, name, None)


if __name__ == "__main__":
    unittest.main()
