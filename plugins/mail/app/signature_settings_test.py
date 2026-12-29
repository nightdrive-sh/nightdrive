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
PAGE = "Added to the end of messages from "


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
        app.until(lambda s: "Open messages in" in s["texts"])
        app.press("2")
        s = app.until(lambda s: "Me of one\nExample Ltd" in s["texts"])
        self.assertIn("Me of one\nExample Ltd", s["texts"])
        self.assertIn(PAGE + "one@example.org.", s["texts"])
        s = app.press("Return")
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

    def test_left_by_tab(self):
        """Tab goes to the sidebar, writes no tab and saves; ↑ on the first line stays in the text"""
        app = self.settings("one")
        self.assertTrue(app.press("h", "Up", "Up", "Up")["field"])
        self.assertFalse(app.press("Tab")["field"])
        self.kept(app, "one", "Me of one\nExample Ltdh")
        s = app.press("Up")
        self.assertIn("Open messages in", s["texts"], "the keys were in the sidebar")

    def test_closed_while_writing(self):
        app = self.settings("one")
        app.press("h", "ctrl+,")
        app.until(lambda s: PAGE + "one@example.org." not in s["texts"])
        self.kept(app, "one", "Me of one\nExample Ltdh")

    def test_quit_while_writing(self):
        app = self.settings("one")
        app.press("h")
        app.call("mail", "quit")
        app.proc.wait(60)
        self.kept(app, "one", "Me of one\nExample Ltdh")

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
