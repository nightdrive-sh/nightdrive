#!/usr/bin/env python3
"""Inbox's place over a crash, a restart and the user's close (InboxKeep.qml, #5906; kit/placeapp.py runs it): a message
of the archive open and scrolled, the list scrolled away from it, and a search. The messages are left in the throwaway
home by the real config/inbox."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import placeapp  # noqa: E402
from placeapp import until  # noqa: E402

CLI = ROOT / "config/inbox/cli.py"


class Data(placeapp.Base):
    name = "inbox"
    fields = """
            function read(): string { return JSON.stringify({ ready: keep.live && store.loaded, view: store.view, search: list.field.text, count: store.messages.length,
                open: store.message ? store.message.title : "", read: !!store.message && !!store.message.read,
                top: list.view.indexAt(40, list.view.contentY + 3), y: Math.round(view.page.contentY) }) }
            function go(): void { store.pickView("archive") }
            function pick(i: int): void { store.pickAt(i) }
            function scroll(row: int, y: int): void { list.view.positionViewAtIndex(row, ListView.Beginning); view.page.contentY = y }
            function unread(): void { win.toggleRead() }
            function search(): void { list.field.text = "Message 1"; store.setSearch("Message 1") }
            function shut(): void { win.closed() }"""

    def make(self):
        self.plugin("inbox")
        self.probe()
        # Written by the store itself once, then copied: a command each would take a while
        self.ids = []
        store = self.root / "home/data/nightdrive/inbox"
        for i in range(30):
            if not i:
                self.ids.append(self.inbox("post", "Message 00", "--app", "Test", "--body", "Words.\n\n" * 80)["id"])
                first = json.loads((store / self.ids[0] / "message.json").read_text())
            else:
                self.ids.append(f"{self.ids[0][:-4]}{i:04}")
                (store / self.ids[i]).mkdir()
            at = f"2026-01-01T10:{i:02}:00+02:00"
            (store / self.ids[i] / "message.json").write_text(json.dumps({**first, "id": self.ids[i], "title": f"Message {i:02}", "at": at, "updated": at, "read": True}))
        for i in self.ids[:-2]:
            self.inbox("archive", i)

    def inbox(self, *args):
        p = subprocess.run([sys.executable, str(CLI), *args, "--json"], env=self.env, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def opened(self, title):
        """The message picked is read by a command of its own, after the list (#6167)"""
        self.assertTrue(until(lambda: self.read().get("open") == title), f"{self.read()}\n{self.log()}")


class Archive(Data, placeapp.Case):
    def there(self, now):
        return (now.get("view"), now.get("count"), now.get("open")) == ("archive", 28, "Message 27")

    def went(self):
        super().went()
        self.ipc("pick", "8")
        self.assertTrue(until(lambda: self.read()["open"] == "Message 19"), self.read())
        self.ipc("scroll", "5", "400")
        now = self.still()
        self.assertEqual((now["top"], now["y"]), (5, 400))
        return now

    def rest(self, now):
        return (now["view"], now["open"], now["top"], now["y"]) == ("archive", "Message 27", 0, 0)

    def test_a_message_gone_leaves_its_list(self):
        self.went()
        self.restart()
        self.inbox("delete", self.ids[19])
        self.start()
        self.opened("Message 27")
        now = self.still()
        self.assertEqual((now["view"], now["open"], now["count"], now["top"], now["y"]), ("archive", "Message 27", 27, 0, 0))

    def test_a_message_asked_for_at_the_start(self):
        self.went()
        self.restart()
        self.launch()
        self.assertTrue(until(lambda: self.read() and (self.ipc("pick", self.ids[29], target="inbox"), True)[1]))
        self.opened("Message 29")
        now = self.still()
        self.assertEqual((now["view"], now["open"], now["y"]), ("inbox", "Message 29", 0))

    def test_marked_unread_while_open_stays_so(self):
        self.start()
        self.ipc("pick", "1")
        self.assertTrue(until(lambda: self.read()["open"] == "Message 28"))
        self.ipc("unread")
        self.assertTrue(until(lambda: self.read()["read"] is False), self.read())
        self.still()
        self.restart()
        self.start()
        now = self.still(2)
        self.assertEqual((now["open"], now["read"]), ("Message 28", False))


class Search(Data, placeapp.Round):
    def there(self, now):
        return (now.get("view"), now.get("count")) == ("archive", 28)

    def went(self):
        super().went()
        self.ipc("search")
        self.assertTrue(until(lambda: self.read()["count"] == 12), self.read())
        self.ipc("pick", "4")
        self.opened("Message 16")
        now = self.still()
        self.assertEqual(now["open"], "Message 16")
        return now

    def rest(self, now):
        return (now["view"], now["search"], now["open"]) == ("archive", "", "Message 27")


if __name__ == "__main__":
    unittest.main()
