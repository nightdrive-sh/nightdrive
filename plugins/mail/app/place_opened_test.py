#!/usr/bin/env python3
"""Mail's place when Mail is opened for something else (MailKeep.qml, #5905): a message asked for, a new one alone, and shown again
after its close"""
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(Path(__file__).resolve().parent)]
from placeapp import until  # noqa: E402
import mailplace  # noqa: E402


@unittest.skipUnless(all(map(shutil.which, ("notmuch", "openssl", "jq"))), "needs notmuch, openssl and jq")
class Opened(mailplace.Place):
    def test_a_message_asked_for_as_mail_starts(self):
        """A notification clicked while the first read waits for the user's own folders"""
        self.went()
        self.restart()
        self.m.start()
        self.m.ipc("mail", "openMessage", "INBOX7@example.com")
        self.assertTrue(until(lambda: self.read().get("thread") == "INBOX 07"), self.read())
        now = self.still(1.5)
        self.assertEqual((now["folder"], now["title"], now["thread"], now["shown"]), ("INBOX", "INBOX", "INBOX 07", True))

    def test_a_message_alone_leaves_the_place_as_it_was(self):
        """`nightmail new` with Mail closed: the main window never shows"""
        was = self.went()
        self.restart()
        kept = self.file.read_text()
        self.m.start(compose_only=True)
        self.m.js('win.compose("new", null, {}); 0')
        self.m.until("composeWin.visible")
        self.still(1.5)
        self.assertEqual(self.file.read_text(), kept)
        self.kill()
        self.back(was)

    def test_shown_again_after_its_close_it_has_a_place_again(self):
        """Closed while a message is still written, then opened again: that isn't closed any more"""
        self.went()
        self.m.js('win.compose("new", null, {}); 0')
        self.m.until("composeWin.visible")
        self.m.js("win.visible = false; win.closed(); 0")
        self.assertTrue(until(lambda: self.kept()["closed"]))
        self.m.ipc("mail", "reveal")
        self.assertTrue(until(lambda: not self.kept()["closed"]), self.kept())


if __name__ == "__main__":
    unittest.main()
