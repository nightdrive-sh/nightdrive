#!/usr/bin/env python3
"""A note being written in Mail's thread (#5670): its text and the keys stay where they belong when a sync brings a
message, another thread is read, Mail is closed, or the note is deleted elsewhere. Mail itself, offscreen (see
notes_app_test.py, which has the way in). Run it with `.github/ci/check.py --test`."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from notes_app_test import FIELD, Base  # noqa: E402


class Kept(Base):
    def test_cancel(self):
        self.key("I")
        self.type("never mind")
        self.m.js(f"{FIELD}.cancel(); 0")
        self.assertIsNone(self.m.js(f"{FIELD} === null ? null : 1"))
        self.assertEqual((self.stored(), self.m.js("win.notes.unsaved")), ([], None))
        self.assertTrue(self.m.js("win.list.activeFocus"))

    def test_text_survives_a_new_message_and_another_thread(self):
        self.key("I")
        self.type("half a")
        self.assertTrue(self.m.js(f"{FIELD}.children[0].input.activeFocus"))
        self.mail("d", 40, "In-Reply-To: <b@example.com>\n")
        self.m.js("win.reload(true); 0")
        self.m.until("win.messages.length === 3")
        self.assertEqual(self.m.js(f"{FIELD}.children[0].text"), "half a")
        self.assertTrue(self.m.js(f"{FIELD}.children[0].input.activeFocus"))
        self.m.js("win.open(1); 0")
        self.m.until("win.messages.length === 1")
        self.m.js("win.open(0); 0")
        self.m.until("win.messages.length === 3")
        self.assertEqual(self.m.js(f"{FIELD}.children[0].text"), "half a")
        self.assertTrue(self.m.js("win.list.activeFocus"))          # j k through the list don't stop in the field
        self.key("I")
        self.assertTrue(self.m.js(f"{FIELD}.children[0].input.activeFocus"))
        self.m.js("win.search.forceActiveFocus(); 0")
        self.assertEqual(self.m.js("Object.keys(win.notes.open).length"), 1)      # i went on with it, not with another
        # Elsewhere the keys stay where the user put them when the thread is read again
        self.mail("e", 50, "In-Reply-To: <d@example.com>\n")
        self.m.js("win.reload(true); 0")
        self.m.until("win.messages.length === 4")
        self.assertTrue(self.m.js("win.search.activeFocus"))

    def test_text_survives_a_restart(self):
        self.key("I")
        self.type("not lost")
        self.m.js("writer.quit(false); 0")
        self.m.ended()
        self.m.start()
        self.m.until("win.notes.unsaved !== null && win.messages.length === 2")
        self.assertEqual(self.m.js(f"{FIELD}.children[0].text"), "not lost")

    def test_deleted_elsewhere_while_edited(self):
        self.write("first")
        self.key("B")
        self.key("Return")
        self.type("first, and more")
        note = self.m.js("win.notes.list[0].id")
        self.assertEqual(self.m.nightmail("note", "delete", note).returncode, 0)
        self.m.until("win.notes.list.length === 0")
        self.assertEqual(self.m.js(f"{FIELD}.children[0].text"), "first, and more")
        self.m.js(f"{FIELD}.save(); 0")
        self.m.until(f"{FIELD} === null")
        self.still()
        self.assertEqual(self.stored(), [("b", "first, and more")])

    def test_changed_elsewhere_is_never_written_over(self):
        self.write("first")
        note = self.m.js("win.notes.list[0].id")
        self.key("B")
        self.key("Return")
        self.type("mine")
        self.assertEqual(self.m.nightmail("note", "edit", note, "theirs").returncode, 0)
        self.m.js(f"{FIELD}.save(); 0")
        self.still()
        self.assertEqual(sorted(self.stored()), [("b", "mine"), ("b", "theirs")])
        # ⌘Z takes back mine; the first one's own undo finds it changed and leaves it
        for _ in range(2):
            self.m.js("ops.undo(); 0")
            self.still()
        self.assertEqual(self.stored(), [("b", "theirs")])
        self.assertIn("changed elsewhere", self.m.js("toast.text"))

    def test_thread_archived_elsewhere_while_writing(self):
        """The thread stays under the typing, and its keys out of the list, until the note is done."""
        self.key("I")
        self.type("half a")
        self.assertEqual(self.m.nightmail("archive", "a@example.com", "b@example.com").returncode, 0)
        self.m.js("win.reload(true); 0")
        self.still()
        self.m.until(f"{FIELD} !== null && {FIELD}.children[0].input.activeFocus")
        self.assertEqual(self.m.js("[win.threads.length, win.messages.length]"), [2, 2])
        self.m.js(f"{FIELD}.save(); 0")
        self.still()
        self.m.until("win.threads.length === 1 && win.messages[0].subject === 'c'")
        self.assertEqual(self.stored(), [("b", "half a")])

    def test_failed_save_gives_the_text_back(self):
        self.key("I")
        self.type("x" * 10_001)
        self.m.js(f"{FIELD}.save(); 0")
        self.assertTrue(self.m.js("win.list.activeFocus"))
        self.still()
        self.assertEqual(self.m.js(f"{FIELD}.children[0].text.length"), 10_001)
        self.assertIn("at most", self.m.js("toast.text"))

    def test_draft_takes_none(self):
        self.mail("e", 50, "In-Reply-To: <b@example.com>\n", "two/Drafts", ("+draft", "-inbox", "-unread"))
        self.m.js("win.reload(true); 0")
        self.m.until("win.messages.length === 3")
        self.key("B")
        self.key("I")
        self.assertEqual(self.m.js("toast.text"), "A draft can't have a note")
        self.key("Escape")
        self.write("on the newest real one")
        self.assertEqual(self.stored(), [("b", "on the newest real one")])


if __name__ == "__main__":
    unittest.main()
