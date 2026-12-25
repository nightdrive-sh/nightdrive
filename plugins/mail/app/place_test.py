#!/usr/bin/env python3
"""Mail's place over a crash, a restart and the user's close (MailKeep.qml, #5905), a search's too"""
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(Path(__file__).resolve().parent)]
import placeapp  # noqa: E402
from placeapp import until  # noqa: E402
import mailplace  # noqa: E402
from mailplace import THREADS  # noqa: E402


@unittest.skipUnless(all(map(shutil.which, ("notmuch", "openssl", "jq"))), "needs notmuch, openssl and jq")
class Place(mailplace.Place, placeapp.Case):
    def test_a_search_in_every_folder(self):
        self.start()
        until(lambda: self.m.js("win.folders.length") > 6)
        self.m.js('win.pickAccount(0); win.search.text = "subject:Offers"; win.searchAgain(); 0')
        self.assertTrue(until(lambda: self.read()["rows"] == THREADS), self.read())
        self.m.js("win.open(20); 0")
        self.assertTrue(until(lambda: self.read()["thread"] == "Offers 20" and self.read()["shown"]), self.read())
        was = self.still()
        self.restart()
        self.back(was)


if __name__ == "__main__":
    unittest.main()
