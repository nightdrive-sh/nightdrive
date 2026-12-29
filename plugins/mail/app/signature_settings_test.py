#!/usr/bin/env python3
"""The signature in Mail's Settings (#6267): Mail itself, offscreen in a throwaway home (kit/appkeys.py), with made-up
accounts and their account.conf. The field shows the account's signature, and what is written there ends up in the file.
It was empty for the first account, and what was written in it went nowhere. Run it with `.github/ci/check.py --test`."""
import configparser
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import waituntil  # noqa: E402

STUBS = {name: "#!/bin/sh\nexit 1\n" for name in ("mbsync", "secret-tool", "systemctl", "xdg-open", "wl-copy", "wl-paste")}
DOWN = ["Down"] * 3         # past the three settings, to the signature's row


def fill(*accounts):
    def write(home, env):
        for a in accounts:
            for folder in ("INBOX", "Drafts", "Sent"):
                for sub in ("cur", "new", "tmp"):
                    (home / "Mail" / a / folder / sub).mkdir(parents=True)
            (home / "Mail" / a / "INBOX/cur/1.made-up:2,S").write_text(
                f"From: Liisa <liisa@example.com>\nTo: {a}@example.org\nSubject: Hi\nMessage-ID: <hi-{a}@example.com>\n"
                "Date: Thu, 01 Jan 2026 10:00:00 +0200\n\nMade up.\n")
        conf = home / ".config/nightmail"
        conf.mkdir(parents=True, exist_ok=True)
        (conf / "account.conf").write_text("".join(
            f"[account {a}]\nname = Me\naddress = {a}@example.org\nsmtp = localhost:9\npassword-cmd = false\n"
            f"sent = {a}/Sent\ndrafts = {a}/Drafts\nsignature = Me of {a}\n  Example Ltd\n\n" for a in accounts))
        (home / ".notmuch-config").write_text(
            f"[database]\npath={home}/Mail\n[user]\nname=Me\nprimary_email=one@example.org\n[new]\ntags=inbox;\n")
        subprocess.run(["notmuch", "new", "--quiet"], env=env, check=True, capture_output=True)
    return write


@unittest.skipUnless(appkeys.available() and shutil.which("notmuch"), "needs Quickshell (qs) and notmuch")
class SignatureSettings(unittest.TestCase):
    def settings(self, *accounts):
        """Mail with its Settings open and the keys in the signature's field, which shows the first account's"""
        app = appkeys.App("plugins/mail/app", fill(*accounts), STUBS)
        self.addCleanup(app.close)
        app.call("mail", "openSettings")
        s = app.until(lambda s: "Me of one\nExample Ltd" in s["texts"])
        self.assertIn("Me of one\nExample Ltd", s["texts"])
        s = app.press(*DOWN, "Return")
        self.assertEqual((s["field"], s["typed"]), (True, "Me of one\nExample Ltd"))
        return app

    def kept(self, app, account, text):
        def signature():
            conf = configparser.ConfigParser(interpolation=None)
            conf.read(app.home / ".config/nightmail/account.conf")
            return conf[f"account {account}"]["signature"]
        waituntil.until(lambda: signature() == text, f"{account}'s signature {text!r}", said=lambda: signature() + app.output())

    def test_one_account(self):
        app = self.settings("one")
        s = app.press("h", "e", "i", "Escape")
        self.assertFalse(s["field"])
        self.kept(app, "one", "Me of one\nExample Ltdhei")
        self.assertIn("Me of one\nExample Ltdhei", app.state()["texts"])

    def test_switched_while_writing(self):
        """What is being written goes to the account it was written for, and the next one's is shown"""
        app = self.settings("one", "two")
        app.press("h", "e", "i")
        app.call("mail", "openMessage", "hi-two@example.com")       # as a notification's click: to its account
        s = app.until(lambda s: "Me of two\nExample Ltd" in s["texts"])
        self.assertIn("Me of two\nExample Ltd", s["texts"])
        self.kept(app, "one", "Me of one\nExample Ltdhei")
        self.kept(app, "two", "Me of two\nExample Ltd")


if __name__ == "__main__":
    unittest.main()
