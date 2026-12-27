#!/usr/bin/env python3
"""Contacts' place over a crash, a restart and the user's close (ContactsKeep.qml, #5906; kit/placeapp.py runs it): a
group's list scrolled, a contact open with its card scrolled, and a search. cards.py is a stand-in with people of its
own."""
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import placeapp  # noqa: E402
from placeapp import until  # noqa: E402

CARDS = r'''
import json, os, time
if os.path.exists(os.path.expanduser("~/slow")):
    time.sleep(6)
def person(n):
    name = f"{chr(65 + n // 4)}da Test {n:02}"
    return {"id": f"a/{n}", "uid": str(n), "account": "a", "name": name, "sort": name, "given": name, "family": "", "nickname": "",
            "org": "", "company": "", "title": "", "birthday": "", "note": "", "photo": "",
            "phones": [{"label": "home", "value": f"+358 40 {n:02}{i:03}"} for i in range(30)], "emails": [], "urls": [], "addresses": []}
gone = os.path.expanduser("~/gone")
gone = open(gone).read() if os.path.exists(gone) else ""
people = [person(n) for n in range(80) if f"a/{n} " not in gone]
print(json.dumps({"sortBy": "first", "accounts": [{"id": "a", "name": "iCloud", "count": 80}],
                  "groups": [] if "group" in gone else [{"id": "g", "account": "a", "name": "Friends", "members": [str(n) for n in range(0, 80, 2)]}],
                  "contacts": people, "people": [dict(p, ids=[p["id"]], accounts=["a"]) for p in people]}))
'''


class Data(placeapp.Base):
    name = "contacts"
    fields = """
            function read(): string {
                // The first whole row, and where it is on the screen
                let top = -1
                for (let d = 0; top < 0 && d < 60; d += 10) top = listView.indexAt(60, listView.contentY + d)
                const row = listView.itemAtIndex(top)
                return JSON.stringify({ ready: win.loaded && keep.live, source: win.sources[win.source].name,
                contact: win.contact ? win.contact.id : "", count: win.shown.length, query: searchField.text, inField: searchField.focus,
                y: row ? Math.round(listView.contentY - row.y) : 0, top: top, card: Math.round(card.contentY) }) }
            function go(): void { win.pickSource(1) }
            function scroll(row: int, y: int): void { win.pick(row); listView.positionViewAtIndex(row - 4, ListView.Beginning); listView.contentY += y; card.contentY = 300 }
            function search(): void { win.source = 0; searchField.text = "kda"; win.filter(""); searchField.forceActiveFocus() }
            function shut(): void { win.closed() }"""

    def make(self):
        top = self.plugin("contacts")
        (top / "lib").unlink()
        shutil.copytree(ROOT / "plugins/contacts/lib", top / "lib")
        (top / "lib/cards.py").write_text(CARDS)
        self.probe()

    def gone(self, text):
        (self.root / "home/gone").write_text(text)

    def rest(self, now):
        return (now["source"], now["contact"], now["top"], now["card"], now["query"]) == ("Friends", "a/0", 0, 0, "")


class Group(Data, placeapp.Case):
    def there(self, now):
        return (now.get("source"), now.get("count")) == ("Friends", 40)

    def went(self):
        super().went()
        self.ipc("scroll", "20", "7")
        now = self.still()
        self.assertEqual((now["contact"], now["top"], now["card"]), ("a/40", 16, 300))
        return now

    def test_under_a_letter(self):
        """A letter's heading at the top, and a row scrolled in half"""
        super().went()
        for y in ("-20", "0", "30"):
            self.ipc("scroll", "20", y)
            was = self.still()
            self.restart()
            self.back(was)

    def test_a_slow_start_keeps_the_group(self):
        """A first read slower than the wait for it (5 s)"""
        self.went()
        self.restart()
        (self.root / "home/slow").touch()
        self.start()
        self.assertEqual(self.still(1.5)["source"], "Friends")
        self.assertEqual(self.kept()["rest"], {"sourceId": "group:g"})

    def test_gone_meanwhile(self):
        self.went()
        self.restart()
        self.gone("a/40 ")
        self.start()
        now = self.still()
        self.assertEqual((now["source"], now["contact"], now["top"], now["card"]), ("Friends", "a/0", 0, 0))
        self.restart()
        self.gone("group")
        self.start()
        self.assertEqual(self.still()["source"], "All contacts")

    def test_a_card_asked_for_at_the_start(self):
        self.went()
        self.restart()
        self.launch()
        self.assertTrue(until(lambda: self.read() and (self.ipc("card", "a/7", target="contacts"), True)[1]))
        self.assertTrue(until(lambda: self.read().get("ready")), self.log())       # the cards may still be read (#6167)
        now = self.still()
        self.assertEqual((now["source"], now["contact"], now["card"]), ("All contacts", "a/7", 0))


class Search(Data, placeapp.Round):
    def there(self, now):
        return (now.get("source"), now.get("count")) == ("Friends", 40)

    def went(self):
        super().went()
        self.ipc("search")
        now = self.still()
        self.assertEqual((now["count"], now["inField"]), (4, True))
        return now

    def rest(self, now):
        return (now["source"], now["contact"], now["query"], now["inField"]) == ("All contacts", "a/0", "", False)


if __name__ == "__main__":
    unittest.main()
