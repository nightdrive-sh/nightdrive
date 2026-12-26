#!/usr/bin/env python3
"""hidden.py (#6069): the places of a note Claude gets hidden stay as they are and hidden, and nothing it is answered tells
what is in them. Made-up notes; the ways round are those a review found."""
import json
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
TMP = tempfile.TemporaryDirectory()
os.environ.update(NOTES_DIR=TMP.name + "/Notes", HOME=TMP.name, XDG_STATE_HOME=TMP.name + "/state")
sys.path.insert(0, str(HERE))
import hidden  # noqa: E402
import note_edit  # noqa: E402
import notes  # noqa: E402
import store  # noqa: E402
from store import NoteError  # noqa: E402

SAFE = "# House\n\nPIN: 4821\nThe door is blue. 48 steps.\n"


def edit(old, new):
    return {"old": old, "new": new}


class Case(unittest.TestCase):
    def setUp(self):
        self.note = store.ROOT / "Safe.md"
        self.note.parent.mkdir(exist_ok=True)
        for old in self.note.parent.iterdir():
            old.unlink()
        self.put(SAFE)
        env = mock.patch.dict(os.environ, {"NIGHTDRIVE_MCP": "1"})
        env.start()
        self.addCleanup(env.stop)

    def put(self, text):
        self.note.write_text(text)

    def correct(self, *edits):
        return note_edit.correct({"note": "Safe.md", "rev": notes.read("Safe.md")["rev"], "edits": list(edits)})

    def refusal(self, *edits):
        was = self.note.read_text()
        with self.assertRaises(NoteError) as e:
            self.correct(*edits)
        self.assertEqual(self.note.read_text(), was)
        return str(e.exception)


class Correct(Case):
    def test_around_the_place(self):
        self.correct(edit("The door is blue.", "The door is red now."), edit("48 steps", "50 steps"))
        self.assertEqual(self.note.read_text(), "# House\n\nPIN: 4821\nThe door is red now. 50 steps.\n")

    def test_another_code_doesnt_stand_for_it(self):
        self.assertIn("hidden from you", self.refusal(edit("PIN: ", "Locker "), edit("blue.", "blue. PIN: 1111.")))

    def test_a_code_may_be_added(self):
        self.correct(edit("blue.", "blue. PIN: 1111."))
        self.assertIn("PIN: 4821\nThe door is blue. PIN: 1111.", self.note.read_text())

    def test_no_guess_is_told_right(self):
        tries = [[self.refusal(edit("PIN: ", "zz "), edit(f"zz {n}", f"zz {n}"), edit("zz ", "PIN: ")) for n in (4, 9)],
                 [self.refusal(edit(n, "x")) for n in ("4821", "4822")],
                 [self.refusal(edit(f"PIN: {n}", "PIN: 1")) for n in ("4", "5")]]
        for right, wrong in tries:
            self.assertEqual(right, wrong)
            self.assertIn("0 times", right)

    def test_the_count_leaves_the_place_out(self):
        self.correct(edit("48", "50"))
        self.assertEqual(self.note.read_text(), SAFE.replace("48 ", "50 "))

    def test_nothing_is_joined_to_it(self):
        for new in ("PIN: 4111 1111 1111 ", "PIN: \n", "PIN: 1"):
            self.assertIn("Nothing was changed", self.refusal(edit("PIN: ", new)))
        self.assertIn("right beside", self.refusal(edit("\nThe", " The")))

    def test_a_plain_link_is_no_hidden_place(self):
        self.put("# https://example.com/x\n\nSee https://example.com/page for it.\nMore. PIN: 4821\n")
        self.correct(edit("See https://example.com/page for", "Look at https://example.com/new for"))
        self.assertIn("Look at https://example.com/new for it.", self.note.read_text())
        note_edit.title_kept("Safe.md", "Links")

    def test_words_like_a_mark(self):
        self.correct(edit("blue", "[Show hidden] files"))
        self.assertIn("would be written over", self.refusal(edit("Show", "Show [code hidden]")))

    def test_a_password_alone_whatever_the_line_ends(self):
        for mixed in ("", "More.\n"):
            text = "# S\r\n\r\nGmail\r\nTr0ub4dor&3\r\n" + mixed
            self.note.write_bytes(text.encode())
            self.assertNotIn("Tr0ub", note_edit.hidden_body(text))
            self.assertIn("0 times", self.refusal(edit("Tr0ub4dor&3", "gone")))
            self.correct(edit("Gmail", "Mail"))
            self.assertEqual(self.note.read_bytes().decode(), text.replace("Gmail", "Mail"))

    def test_held_characters_from_claude(self):
        self.assertIn("0 times", self.refusal(edit(chr(hidden.FIRST), "x")))
        self.assertIn("stand for", self.refusal(edit("blue", chr(hidden.FIRST))))

    def test_codes_given_to_claude_are_its_to_change(self):
        with mock.patch.dict(os.environ, {"NIGHTDRIVE_MCP_OPTIONS": '{"secrets": true}'}):
            self.correct(edit("PIN: 4821", "PIN: 4822"))
        self.assertIn("PIN: 4822", self.note.read_text())


class Told(Case):
    def test_rev_is_no_sum_to_try_codes_against(self):
        import hashlib
        rev = notes.read("Safe.md")["rev"]
        self.assertTrue(hidden.is_rev(rev, self.note, SAFE))
        # Neither is it the same for a copy with the right guess, nor taken for one put in its place
        self.assertNotEqual(rev, notes.read("Safe.md")["rev"])
        self.note.rename(self.note.with_name("Old.md"))
        self.put(SAFE)
        self.assertFalse(hidden.is_rev(rev, self.note, SAFE))
        for f in (hashlib.md5, hashlib.sha256):
            self.assertFalse(f(SAFE.encode()).hexdigest().startswith(rev))
        self.assertEqual((hidden.note_chat.state_dir() / "rev.key").stat().st_mode & 0o777, 0o600)

    def test_search_tells_no_code(self):
        self.assertEqual([notes.search(q, 9)["count"] for q in ("PIN 4821", "PIN 4822", "door blue")], [0, 0, 1])
        del os.environ["NIGHTDRIVE_MCP"]
        self.assertEqual(notes.search("PIN 4821", 9)["count"], 1)

    def test_search_finds_no_words_of_the_marks(self):
        for code in ("garden99", "gar88n99"):
            self.put(f"# Wifi\n\nPassword: {code}\nSee https://example.com/page\n")
            self.assertEqual([notes.search(q, 9)["count"] for q in ("wifi den", "example.com wifi")], [0, 1])

    def test_a_tag_a_size_or_a_title_tells_nothing(self):
        said = []
        for code in ("#Hunter2xyz", "#Hunter2xyzlong"):
            self.put(f"# Wifi PIN 4821\n\nPassword: {code} #home\n")
            row = store.brief(self.note)
            said.append((row["tags"], row["size"]))
        self.assertEqual(said[0], said[1])
        self.assertEqual(said[0][0], ["home"])
        self.assertEqual([len(store.matching(t)) for t in ("Wifi PIN 4821", "Wifi PIN 4822", row["title"])], [0, 0, 1])

    def test_a_listing_knows_what_the_title_tells(self):
        self.put("# Bank PIN\n\n4821\n")
        for said in (notes.list_notes(0), notes.search("bank", 9), store.brief(self.note)):
            self.assertNotIn("4821", json.dumps(said))

    def test_a_title_that_tells_a_code_stays(self):
        self.put("# Bank PIN\n\n4821\n")
        with self.assertRaisesRegex(NoteError, "hidden from you"):
            note_edit.title_kept("Safe.md", "Bank")
        note_edit.title_kept("Safe.md", "My Bank PIN")
        note_edit.end_kept("Safe.md", "- more")


class Spans(unittest.TestCase):
    def test_every_place_is_held_whole(self):
        """Made-up texts of codes, cards and words: what held leaves is what mask leaves, and it all comes back"""
        parts = ["PIN: 4821", "Password: hunter2xyz", "4242 4242 4242 4242, CVV 123, exp 12/27", "Your code is 482 913.",
                 "FI21 1234 5600 0007 85", "https://user:s3cretpw@host/x", "https://zoom.us/j/1?pwd=abcdef123", "plain words",
                 "4821", "Total 48 21 €", "code", "", "ä 👍🏽", "4\u200b8\u200b2\u200b9\u200b1\u200b3 is your code", "a\u00a0b", "[code hidden]"]
        dice = random.Random(6069)
        for _ in range(400):
            text = dice.choice(["\n", "\r\n", " "]).join(dice.choice(parts) for _ in range(dice.randint(1, 7)))
            place = hidden.Hidden(text)
            self.assertEqual(place.written(place.held), text)
            # A change elsewhere is made, whatever the places are
            self.assertEqual(place.written("Words.\n\n" + place.held + "\n\nMore."), "Words.\n\n" + text + "\n\nMore.")
            if any(wide != sure for _, wide, sure in hidden.spans(text)):
                continue            # two beside each other that can be told apart in two ways are held with what is between
            marks = iter([m for m, *_ in place.places])
            shown = hidden.mask.visible(hidden.OWN.sub(lambda _: next(marks), place.held).replace("\r\n", "\n"))
            self.assertEqual(shown, hidden.mask.mask(text.replace("\r\n", "\n")).replace("\r\n", "\n"), repr(text))


if __name__ == "__main__":
    unittest.main()
