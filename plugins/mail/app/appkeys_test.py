#!/usr/bin/env python3
"""The shared keys in Mail's window (kit/appkeys_case.py, #5667), on five made-up messages in one account. No server is
reached: the sync and the keyring are stand-ins, and nothing here sends."""
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402

FOLDERS = ("INBOX", "Drafts", "Sent", "Archive", "Spam", "Trash", "Work")
MESSAGE = """From: Person %d <person%d@example.com>
To: Me <me@example.org>
Subject: Message %d
Date: Thu, 01 Jan 2026 1%d:00:00 +0200
Message-ID: <made-up-%d@example.com>

Made up.
"""


def stand_ins():
    """The writing window and a thread's own are windows apart, which the probe doesn't read: the main one says when they are
    open. The writing window is there from the start, hidden, and the probe would answer for it."""
    app = "plugins/mail/app/"
    shell, compose = ((ROOT / app / f).read_text() for f in ("shell.qml", "ComposeWindow.qml"))
    said = """Text { text: [composeWin.visible ? "Writing" : "", win.opened ? "Thread's window" : ""].join(" ") }
        property bool opened: false
        AppToast { id: toast;"""
    return {app + "shell.qml": shell.replace("AppToast { id: toast;", said, 1)
            .replace("if (m.length) messageWindow", "if (m.length) win.opened = true; if (m.length) messageWindow", 1),
            app + "ComposeWindow.qml": compose.replace("AppTestKeys {}", "")}


@unittest.skipUnless(appkeys.available() and shutil.which("notmuch"), "needs Quickshell (qs) and notmuch")
class Mail(appkeys_case.Case):
    APP, FOLDER = "mail", "plugins/mail/app"
    PLACES = {"list": ["j"], "sidebar": ["Tab", "j"], "own folder": ["Tab", "G"], "narrow list": ["j"], "narrow message": ["j", "l"]}
    STUBS = {name: "#!/bin/sh\nexit 1\n" for name in ("mbsync", "secret-tool", "systemctl", "xdg-open", "wl-copy", "wl-paste")}

    GOES = ((["j"], "work", "Work"), (["/", "a"], "tra", "Trash"), (["ctrl+j"], "sent", "Sent"))
    STAND_INS = stand_ins()

    def marked(self, s):
        # The rows picked are "selected", as the open one is when none are
        picked = sum(r["selected"] for r in s["rows"])
        return picked if picked > 1 or any(r["marked"] and not r["selected"] for r in s["rows"]) else 0

    def right(self, token, a, b):
        said = " ".join(b["texts"])
        # The sidebar's last row, New folder, is a button the keys pass by
        a, b = ({**s, "nav": s["nav"][:-1]} if s["nav"] else s for s in (a, b))
        if token in ("n", "⌘N"):
            return "Writing" in said
        if token in ("l", "o", "⏎") and not self.side(a):
            return self.pick(b) == self.pick(a) and ("Thread's window" in said or not a["texts"].count("Made up."))
        if token in ("h", "←") and not a["nav"]:
            return len(b["texts"]) < len(a["texts"]) and self.pick(b) == self.pick(a)     # the thread alone: to the list
        return super().right(token, a, b)

    @classmethod
    def fill(cls, home, env):
        root = home / "Mail"
        for folder in FOLDERS:
            for sub in ("cur", "new", "tmp"):
                (root / "one" / folder / sub).mkdir(parents=True)
            for i in range(5):
                (root / "one" / folder / "cur" / ("%d.made-up:2,S" % i)).write_text(
                    MESSAGE % (i, i, i, i, i + 10 * FOLDERS.index(folder)))
        conf = home / ".config/nightmail"
        conf.mkdir(parents=True, exist_ok=True)
        (conf / "account.conf").write_text("[account one]\nname = Me\naddress = me@example.org\nsmtp = localhost:9\n"
                                           "password-cmd = false\nsent = one/Sent\ndrafts = one/Drafts\n")
        (conf / "settings.json").write_text('{"claudeChat": true}')
        (home / ".notmuch-config").write_text(
            "[database]\npath=%s\n[user]\nname=Me\nprimary_email=me@example.org\n[new]\ntags=inbox;\n"
            "[search]\nexclude_tags=deleted;spam;\n" % root)
        subprocess.run(["notmuch", "new", "--quiet"], env=env, check=True, capture_output=True)

    def test_message_from_the_folders(self):
        """In the folders no key acts on the message open beside them (#5667): d trashed it."""
        app, was = self.go("sidebar")
        for key in ("d", "Delete", "a", "u", "r"):
            now = app.press(key, quiet=300)
            self.assertEqual((now["rows"], now["texts"], self.side(now)), (was["rows"], was["texts"], True), key)


if __name__ == "__main__":
    appkeys_case.main()
