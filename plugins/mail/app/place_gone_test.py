#!/usr/bin/env python3
"""Mail's place let go of (MailKeep.qml, #5905): a thread gone meanwhile leaves its folder, a folder gone the inbox, and the user's
own scroll goes before it"""
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(Path(__file__).resolve().parent)]
from placeapp import until  # noqa: E402
import mailplace  # noqa: E402
from mailplace import THREADS  # noqa: E402


@unittest.skipUnless(all(map(shutil.which, ("notmuch", "openssl", "jq"))), "needs notmuch, openssl and jq")
class Gone(mailplace.Place):
    def test_a_thread_gone_leaves_its_folder(self):
        self.went()
        self.restart()
        next(p for p in (self.m.root / "one" / self.folder).glob("*/*") if f"Subject: {self.folder} 20" in p.read_text()).unlink()
        self.m.notmuch("new", "--quiet")
        self.start()
        now = self.still()
        self.assertEqual((now["title"], now["thread"], now["top"] <= 0, now["rows"]), (self.folder, f"{self.folder} 00", True, THREADS - 1))

    def test_a_folder_gone_leaves_the_inbox(self):
        self.went()
        self.restart()
        shutil.rmtree(self.m.root / "one" / self.folder)
        self.m.notmuch("new", "--quiet")
        self.start()
        now = self.still()
        self.assertEqual((now["account"], now["title"], now["folder"], now["thread"]), ("one", "INBOX", "INBOX", "INBOX 00"))

    def test_the_users_scroll_lets_the_place_go(self):
        """Pictures still coming (the thread growing) don't take the view back from the user"""
        self.went()
        self.restart()
        self.start()
        self.assertTrue(until(lambda: self.read()["y"] == 500), self.read())
        self.still(0.5)
        self.m.js("win.readerView.contentY = 200; 0")
        self.still(0.2)
        self.m.js("win.readerView.contentHeight += 300; 0")
        self.assertEqual(self.still(0.5)["y"], 200)


if __name__ == "__main__":
    unittest.main()
