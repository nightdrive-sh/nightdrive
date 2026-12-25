#!/usr/bin/env python3
"""Mail's place over a crash, a restart and the user's close (MailKeep.qml, #5905): the account, a folder of the user's
own, the thread open in its middle and the list scrolled away from it, as kit/placeapp.py's tests have it, over Mail
with a made-up account (writing_app.py). A thread gone meanwhile leaves its folder, a folder gone the inbox."""
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(Path(__file__).resolve().parent)]
import placeapp  # noqa: E402
from placeapp import until  # noqa: E402
from writing_app import Mail  # noqa: E402

THREADS = 50
READ = """(() => { const t = win.threads[win.current], l = win.list, i = l.indexAt(20, l.contentY + 3)
    return { ready: win.accounts.length === 2 && !win.mailReading.turning && mailKeep.live, account: win.account.id, folder: win.folderDir, title: win.folders[win.folder].dir,
             thread: t ? t.subject : "", shown: win.messages.length > 0 && t && win.mailReading.shown === t.thread, y: Math.round(win.readerView.contentY),
             top: i, dy: i >= 0 && l.itemAtIndex(i) ? Math.round(l.contentY - l.itemAtIndex(i).y) : 0, rows: win.threads.length, query: win.search.text, compose: composeWin.visible } })()"""


@unittest.skipUnless(all(map(shutil.which, ("notmuch", "openssl", "jq"))), "needs notmuch, openssl and jq")
class Place(placeapp.Case):
    name = "mail"
    folder = "Offers"

    def setUp(self):
        self.m = Mail()
        self.addCleanup(self.m.close)
        for folder in ("INBOX", self.folder):
            (self.m.root / "one" / folder / "cur").mkdir(parents=True, exist_ok=True)
            for i in range(THREADS):
                self.m.insert(f"one/{folder}", f"From: Them <them{i}@example.com>\nTo: one@example.org\nSubject: {folder} {i:02}\n"
                              f"Date: Mon, 02 Mar 2026 {23 - i // 3:02}:{59 - i % 3 * 10}:00 +0000\nMessage-ID: <{folder}{i}@example.com>\n\n"
                              + "Words of it.\n\n" * 120, "-unread")

    @property
    def file(self):
        return self.m.home / ".local/state/mail/place.json"

    @property
    def proc(self):
        return self.m.proc

    def start(self):
        self.m.start()
        self.assertTrue(until(lambda: self.read().get("ready"), 30), self.log())

    def read(self):
        try:
            return self.m.js(READ)
        except AssertionError:
            return {}

    def ipc(self, what, target="probe"):
        if target == "leave":
            self.m.ipc("leave", "quit")
        elif what == "shut":
            self.m.js("win.visible = false; win.closed(); 0")
        else:
            self.m.js(f'win.pickAccount(0); win.pickFolder(win.folders.findIndex(f => f.dir === "{self.folder}")); 0')

    def log(self):
        return self.m.tail()

    def kill(self):
        self.m.proc.kill()
        self.m.proc.wait()

    def no_errors(self):
        self.assertNotRegex(self.log(), r"AppPlace|TypeError|ReferenceError")

    def there(self, now):
        return now.get("title") == self.folder and now["rows"] == THREADS and now["shown"]

    def went(self):
        self.start()
        until(lambda: self.m.js("win.folders.length") > 6)
        self.ipc("go")
        self.assertTrue(until(lambda: self.there(self.read())), f"{self.read()}\n{self.log()}")
        self.m.js("win.open(20); 0")
        self.assertTrue(until(lambda: self.read()["thread"] == f"{self.folder} 20" and self.read()["shown"]), self.read())
        self.still()
        self.m.js("win.list.contentY = win.list.originY + 300; win.readerView.contentY = 500; 0")
        now = self.still()
        self.assertEqual(now["y"], 500, now)
        self.assertGreater(now["top"], 2)
        return now

    def rest(self, now):
        return (now["account"], now["title"], now["folder"], now["thread"], now["y"], now["top"] <= 0, now["rows"]) \
            == ("one", self.folder, self.folder, f"{self.folder} 00", 0, True, THREADS)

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

    def test_a_message_asked_for_as_mail_starts(self):
        """A notification clicked while the first read waits for the user's own folders"""
        self.went()
        self.restart()
        self.m.start()
        self.m.ipc("mail", "openMessage", "INBOX7@example.com")
        self.assertTrue(until(lambda: self.read().get("thread") == "INBOX 07"), self.read())
        now = self.still(1.5)
        self.assertEqual((now["folder"], now["title"], now["thread"], now["shown"]), ("INBOX", "INBOX", "INBOX 07", True))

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
