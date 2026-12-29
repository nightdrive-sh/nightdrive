"""Photos from iCloud in Photos' window (#6224): signing in, what comes, by itself or not, what is wrong, and signing out. The command and
apple.py run as they do, over a made-up icloudpd (lib/icloud_apple_case.py): nothing asks Apple anything"""
import json
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cloud_window_case  # noqa: E402
import window_test  # noqa: E402
from icloud import install  # noqa: E402
from icloud_apple_case import Scenario  # noqa: E402

CASE = Path(window_test.case.__file__).with_name("icloud_apple_case.py")
WORD = "pw"
DAY = 86400
TODAY = time.strftime("%d.%m.%Y")         # as the field takes it


def environment(home, scenario):
    """install.py's, as if it had been made: its Python is the made-up icloudpd's"""
    place = home / ".local/share/nightdrive/photos/icloud"
    (place / "bin").mkdir(parents=True)
    python = place / "bin/python3"
    python.write_text(f'#!/bin/sh\nshift 2\nexec {sys.executable} -I {CASE} stub {scenario} "$@"\n')     # -I apple.py come first
    python.chmod(0o755)
    (place / "made").write_text(install._wanted())


def photos(n, days=1):
    now = int(time.time())
    return [{"id": f"P{i}", "name": f"IMG_{i}.JPG", "added": (now - days * DAY * i) * 1000, "data": f"photo {i} " * 50} for i in range(n)]


class ICloud(cloud_window_case.Base):
    def setUp(self):
        def fill(home, env):
            self.add(home, "a.jpg")
            self.apple = Scenario(home / "apple")
            environment(home, self.apple.path)
        self.how()
        self.app = window_test.appkeys.App("plugins/photos/app", self.filled(fill), stays=("photos.py watch", "photos.py icloud signin"))
        self.addCleanup(self.app.close)
        self.until(lambda s: s["count"] == 1)

    def filled(self, fill):
        def both(home, env):
            fill(home, env)
            self.apple.set(**self.given)
        return both

    def how(self, **more):
        self.given = {"password": WORD, "code": "123456", "phones": [7], "photos": photos(3), **more}
        if hasattr(self, "apple"):
            self.apple.set(**self.given)

    def icloud(self, *args, ok=True):
        r = window_test.appkeys.subprocess.run([cloud_window_case.PHOTOS, "icloud", *args, "--json"], env=self.app.env, capture_output=True, text=True)
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        return json.loads(r.stdout)

    def becomes(self, test):
        end = time.monotonic() + 60
        while not test(s := self.icloud("status")):
            self.assertLess(time.monotonic(), end, s)
            time.sleep(0.2)
        return s

    def fetched(self):
        return sorted(p.name for p in (self.app.home / "Pictures/iCloud").rglob("*") if p.is_file())

    def type(self, text):
        self.app.press(*text)

    def sign_in(self):
        """From Settings' page to Apple's question for a code"""
        self.app.press("ctrl+,")
        self.says("Overview", "Only on this computer")      # first
        self.app.press("2")
        self.says("Sign in to download new photos")
        self.app.press("i")
        self.says("Sign in to iCloud")
        self.type("me")
        self.app.press("Return")
        self.type(WORD)
        self.app.press("Return")
        self.says("The code from Apple")

    def test_from_signing_in_to_signing_out(self):
        self.sign_in()
        self.type("000000")
        self.app.press("Return")
        self.says("That was not the right code.")
        self.type("123456")
        self.app.press("Return")
        self.says("Which photos", "Choose one to continue.")      # none is, by itself
        self.app.press("Return")                                # the first, where the keys are: picked, and nothing begun
        self.assertNotIn("Choose one to continue.", self.says("Count Photos"))
        self.app.press("Return")
        self.says("3 photos to download")
        self.assertEqual(self.icloud("status")["setUp"], False)         # looked, and nothing else yet
        self.app.press("Return")
        self.becomes(lambda s: s["last"] and s["auto"])
        self.assertEqual(self.fetched(), ["IMG_0.JPG", "IMG_1.JPG", "IMG_2.JPG"])
        self.says("All photos", "Up to date")
        self.app.press("s")
        self.becomes(lambda s: not s["auto"])
        self.says("Downloading is off")
        # Another choice leaves that off
        self.app.press("c")
        self.says("Only new photos", "Cancel")
        self.app.press("a", "a")                                # the day, in its field
        self.type(TODAY)
        self.app.press("Return")
        self.says("No photos to download now.")
        self.app.press("Return")
        self.becomes(lambda s: s["since"])
        self.says("Photos added since", "Download Now")
        self.assertFalse(self.icloud("status")["auto"])
        self.app.press("x")
        self.says("Sign out of iCloud?")
        self.app.press("Return")
        self.becomes(lambda s: s["signed"] == "no")
        self.says("Sign in to download new photos")
        self.assertEqual(len(self.fetched()), 3)

    def test_only_from_a_day_on(self):
        self.how(photos=photos(3, days=5))
        self.sign_in()
        self.type("123456")
        self.app.press("Return")
        self.says("Choose one to continue.")
        self.app.press("a", "a", "a")
        self.app.press("Return")                        # no day yet
        self.assertEqual(self.icloud("status")["setUp"], False)
        self.type(TODAY)
        self.app.press("Return")
        self.says("1 photo to download")
        self.app.press("Return")
        self.becomes(lambda s: s["last"])
        self.assertEqual(self.fetched(), ["IMG_0.JPG"])
        self.assertEqual(self.icloud("status")["since"], time.strftime("%Y-%m-%d"))

    def test_only_new_ones(self):
        """Nothing to count: they are downloaded from today on"""
        self.how(photos=photos(3, days=5))
        self.sign_in()
        self.type("123456")
        self.app.press("Return")
        self.says("Choose one to continue.")
        self.app.press("a", "a", "Return")
        self.assertEqual(self.becomes(lambda s: s["last"])["since"], time.strftime("%Y-%m-%d"))
        self.assertEqual(self.fetched(), ["IMG_0.JPG"])

    def test_a_wrong_password_is_said_and_sent_once(self):
        self.how(password="other")
        self.app.press("ctrl+,", "2")
        self.says("Sign in to download new photos")
        self.app.press("i")
        self.type("me")
        self.app.press("Return", *WORD, "Return")
        self.says("The Apple account or its password is wrong.")
        self.assertEqual(self.apple.asked().count("signin"), 1)
        self.app.press("Return")                        # the password's field is empty again
        self.assertEqual(self.apple.asked().count("signin"), 1)

    def test_given_up_at_the_code(self):
        self.sign_in()
        self.app.press("Escape", "Escape")
        self.says("Sign in to download new photos")
        self.assertEqual(self.becomes(lambda s: True)["signed"], "no")
        window_test.waituntil.until(lambda: not list((self.app.home / ".local/state/nightdrive/photos/icloud").glob("new-*")), "nothing halfway left")
        self.assertEqual(self.icloud("fetch", ok=False)["error"]["kind"], "setup")      # and the lock is free

    def test_photos_that_cant_be_read(self):
        self.how(zones="ACCESS_DENIED")
        self.sign_in()
        self.type("123456")
        self.app.press("Return")
        self.says("Signed in, but the photos can’t be read", "Access iCloud Data on the Web")

    def test_apple_asks_again(self):
        """The timer's fetch saw it: the sidebar says so, and a notification's button opens signing in"""
        self.sign_in()
        self.type("123456")
        self.app.press("Return")
        self.says("Choose one to continue.")
        self.app.press("Escape")
        self.icloud("setup", "--all")
        self.how(validate="421")
        self.assertEqual(self.icloud("fetch", ok=False)["error"]["kind"], "signin")
        self.assertEqual(self.icloud("status")["signed"], "expired")
        self.app.call("photos", "openSettings")
        self.says("Apple asks for this every few months", "Sign In…")
        self.app.press("Escape")
        self.assertIn("Sign in to iCloud again", self.app.state()["texts"])
        self.app.call("photos", "openICloud")
        self.says("Sign in to iCloud", "Your password is sent only to Apple")
        self.how()
        self.type(WORD)                                 # the account is known
        self.app.press("Return")
        self.says("The code from Apple")
        self.type("123456")
        self.app.press("Return")
        self.becomes(lambda s: s["signed"] == "yes")
        self.until(lambda s: s["icloudRow"] is None)
        self.says("From iCloud", "Download Now")
        self.app.press("Escape")                        # Settings has the keys
        self.assertNotIn("From iCloud", self.app.state()["texts"])

    def test_apple_asks_again_during_a_change(self):
        """The page says so, and signing in is there: it was left empty (the review of #6259)"""
        self.sign_in()
        self.type("123456")
        self.app.press("Return")
        self.says("Choose one to continue.")
        self.app.press("Escape")
        self.icloud("setup", "--all")
        self.app.call("photos", "openSettings")
        self.app.press("2")
        self.says("Download Now")
        self.how(validate="421")
        self.app.press("c", "Return")
        self.says("Apple asks for this every few months", "Sign In…", "Your Apple account")

    def test_enter_on_signing_out_is_not_the_choice(self):
        """It went on with the choice above it, and the download began (the review of #6269)"""
        self.sign_in()
        self.type("123456")
        self.app.press("Return")
        self.says("Choose one to continue.")
        self.app.press("a", "a", "Down", "Return")
        self.says("Sign out of iCloud?")
        self.assertFalse(self.icloud("status")["setUp"])

    def test_a_look_that_apple_refuses_says_why(self):
        self.sign_in()
        self.type("123456")
        self.app.press("Return")
        self.says("Choose one to continue.")
        self.how(validate="421")
        self.app.press("a", "Return")
        self.says("Sign in to iCloud again", "Sign In…")


if __name__ == "__main__":
    unittest.main()
