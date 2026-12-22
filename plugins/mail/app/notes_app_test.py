#!/usr/bin/env python3
"""Your own notes in Mail's thread (#5670): Mail itself, offscreen (writing_app.py), pressed as the keys press it:
written, edited, deleted and undone, found by the search, and never the thread trashed or the text lost on the way.
Run it with `.github/ci/check.py --test`."""

import json
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from writing_app import Mail  # noqa: E402

# A key as the list's handler gets it (MailKeys.pressed), and the field on show
KEY = """(() => { const e = { key: %s, modifiers: %s, text: %s, isAutoRepeat: %s, accepted: false, matches: () => false }
    keys.pressed(e); return e.accepted })()"""
FIELD = """(() => { let f = null
    const walk = it => { for (const ch of it.children) { if (ch.visible && ch.book && ch.takeKeys) f = ch; else walk(ch) } }
    walk(reader); return f })()"""


@unittest.skipUnless(all(map(shutil.which, ("qs", "notmuch", "openssl", "jq"))), "needs qs, notmuch, openssl and jq")
class Base(unittest.TestCase):
    def setUp(self):
        self.m = Mail()
        self.addCleanup(self.m.close)
        self.addCleanup(lambda: self.assertNotRegex(self.m.tail(), "Error:|Binding loop|Cannot assign|is not a type"))
        # A thread of two (a, b) and another mail (c), older
        self.mail("a", 20)
        self.mail("b", 30, "In-Reply-To: <a@example.com>\n")
        self.mail("c", 10)
        self.m.start()
        self.m.until("win.threads.length === 2 && win.messages.length === 2 && !reading.want")

    def mail(self, name, minute, head="", folder="two/INBOX", tags=("+inbox", "-unread")):
        self.m.insert(folder, f"From: Anna <anna@example.com>\nTo: two@example.org\nSubject: {name}\n{head}"
                              f"Message-ID: <{name}@example.com>\nDate: Mon, 07 Dec 2026 10:{minute}:00 +0200\n\nHello from {name}\n", *tags)

    def key(self, key, mods="0", text="", repeat=False):
        return self.m.js(KEY % (f"Qt.Key_{key}", mods, json.dumps(text), "true" if repeat else "false"))

    def still(self):
        self.m.until("!reading.want && !ops.steps.working")

    def stored(self):
        return [(n["message"].split("@")[0], n["text"]) for n in json.loads(self.m.nightmail("note", "list", "--json").stdout)["notes"]]

    def type(self, text):
        self.m.until(f"{FIELD} !== null")
        self.m.js(f"{FIELD}.children[0].text = {json.dumps(text)}; 0")

    def write(self, text):
        self.key("I")
        self.type(text)
        self.m.js(f"{FIELD}.save(); 0")
        self.m.until(f"{FIELD} === null")
        self.still()

    def threads(self):
        return self.m.js("win.threads.length")


class Notes(Base):
    def test_write_edit_delete_undo(self):
        self.write("Paid 22.12.")
        self.assertEqual(self.stored(), [("b", "Paid 22.12.")])            # under the newest, as r answers it
        self.assertTrue(self.m.js("win.list.activeFocus"))
        self.assertEqual(self.m.js("reader.pick.message"), "")             # so d is the thread's again
        # b: from the thread's end, its note; ⏎ edits it
        self.key("B")
        self.assertNotEqual(self.m.js("reader.pick.note"), "")
        self.key("Return")
        self.type("Paid 23.12.")
        self.m.js(f"{FIELD}.save(); 0")
        self.m.until(f"{FIELD} === null")
        self.still()
        self.assertEqual(self.stored(), [("b", "Paid 23.12.")])
        # d deletes it, and held down doesn't go on to the thread
        self.key("B")
        self.key("D", text="d")
        for _ in range(5):
            self.key("D", text="d", repeat=True)
        self.still()
        self.assertEqual((self.stored(), self.threads()), ([], 2))
        for want in ("Paid 23.12.", "Paid 22.12."):
            self.m.js("ops.undo(); 0")
            self.still()
            self.assertEqual(self.stored(), [("b", want)])
        self.m.js("ops.undo(); 0")
        self.still()
        self.assertEqual(self.stored(), [])

    def test_menu(self):
        """The message's … button: Add Note under that message, though a newer one is there."""
        find = """(ok => { const out = []; const walk = it => { for (const ch of it.children) { if (ok(ch)) out.push(ch); walk(ch) } }
            walk(win.contentItem); return out })"""
        self.m.js(find + "(x => x.visible && x.tip === 'Add a note, view source')[0].clicked(); 0")
        menu = find + "(x => x.shown === true && x.shownItems !== undefined)[0]"
        self.assertEqual(self.m.js(menu + ".shownItems.map(i => i.text)"), ["Add Note", "View Source"])
        self.m.js(f"(m => m.picked(m.shownItems[0], 0))({menu}); 0")
        self.type("on a")
        self.m.js(f"{FIELD}.save(); 0")
        self.m.until(f"{FIELD} === null")
        self.still()
        self.assertEqual(self.stored(), [("a", "on a")])

    def test_in_a_message_window(self):
        """The thread's own window shows the notes too (its errors would be in the log, setUp)."""
        self.write("both")
        self.m.js("win.openWindow(0); 0")
        self.m.until("Object.keys(win.notes.list).length === 1")
        self.m.js("win.say('to both windows'); 0")
        self.m.js("win.writeNote(); 0")         # not the key: the message's window has the focus
        self.type("again")
        self.m.js(f"{FIELD}.save(); 0")
        self.still()
        self.assertEqual(len(self.stored()), 2)

    def test_menu_on_a_marked_thread(self):
        """s marks the thread and goes on to the next: the menu's Add Note is the marked one's."""
        self.m.js("win.markNext(); 0")
        self.assertEqual(self.m.js("[win.current, win.picked.length]"), [1, 1])
        self.m.js("win.writeNote(); 0")
        self.type("on the marked one")
        self.m.js(f"{FIELD}.save(); 0")
        self.still()
        self.assertEqual(self.stored(), [("b", "on the marked one")])

    def test_under_the_selected_message(self):
        self.key("W")
        self.write("on a")
        self.assertEqual(self.stored(), [("a", "on a")])
        # w goes on through the message, its note and the next message
        seen = []
        for _ in range(4):
            self.key("W")
            seen.append([self.m.js("reader.pick.message")[0], self.m.js("reader.pick.note !== ''")])
        self.assertEqual(seen, [["a", False], ["a", True], ["b", False], ["b", False]])
        self.key("Escape")
        self.assertEqual(self.m.js("reader.pick.message"), "")

    def test_d_is_the_threads_when_nothing_is_selected(self):
        self.write("x")
        self.key("D", text="d")
        self.still()
        self.assertEqual((self.threads(), self.stored()), (1, [("b", "x")]))
        # and the note stayed with its message in Trash
        self.m.js("win.pickFolder(5); 0")
        self.m.until("win.messages.length === 2 && reader.placeOf('b@example.com', win.notes.list[0].id) !== null")

    def test_search(self):
        self.m.js("win.open(1); 0")
        self.m.until("win.messages.length === 1")
        self.write("Kuitattu maksetuksi")
        for words, found in (("maksetuks", ["c"]), ("anna maksetuksi", ["c"]), ("from:anna kuitattu", ["c"]),
                             ("hello maksamatta", []), ("subject:maksetuksi", [])):
            self.m.js(f"win.search.text = {json.dumps(words)}; win.reload(false); 0")
            self.still()
            self.assertEqual(self.m.js("win.threads.map(t => t.subject)"), found, words)
        # A note written in a terminal shows in the search on show at once
        self.m.js("win.search.text = 'terminaalista'; win.reload(false); 0")
        self.still()
        self.assertEqual(self.threads(), 0)
        self.assertEqual(self.m.nightmail("note", "add", "a@example.com", "terminaalista").returncode, 0)
        self.m.until("win.threads.length === 1")

    def test_narrow(self):
        self.m.js("writer.quit(false); 0")
        self.m.ended()
        shell = self.m.app / "shell.qml"
        shell.write_text(shell.read_text().replace("implicitWidth: 1440", "implicitWidth: 500"))
        self.m.start()
        self.m.until("win.listOnly && win.threads.length === 2 && !reading.want")
        self.key("I")
        self.m.until("win.readerOpen")
        self.type("from the list")
        self.m.js(f"{FIELD}.save(); 0")
        self.m.until(f"{FIELD} === null")
        self.still()
        self.assertEqual(self.stored(), [("b", "from the list")])


if __name__ == "__main__":
    unittest.main()
