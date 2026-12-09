#!/usr/bin/env python3
"""Saving a contact writes only what was changed in the editor, over the card as it is now (#4737):
`.github/ci/check.py --test plugins/contacts/lib/edit_test.py`.

Each test goes the editor's way: cards.py loads the card, the draft is made as ContactEditor.fromCard makes it (each
line with its orig, the whole as `loaded`), the card may change on disk (a sync brought the phone's edit), and edit.py
saves the draft. Everything is in a throwaway folder; signals are stubbed."""

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import cards  # noqa: E402
import edit  # noqa: E402
import vcard  # noqa: E402

UID = "4D2C1A0B-0000-4000-8000-000000000001"


def card(*lines, newline="\r\n"):
    return newline.join(["BEGIN:VCARD", "VERSION:3.0", "UID:" + UID, *lines, "END:VCARD"]) + newline


BASIC = card("N:Virtanen;Maija;;;", "FN:Maija Virtanen", "TEL;TYPE=CELL:+358 40 111 1111",
             "TEL;TYPE=HOME:+358 9 222 2222", "NOTE:old")


class Saving(unittest.TestCase):
    account = "work"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.data, self.base = root / "data", root / "base"
        self.book = self.data / self.account / "card"
        self.book.mkdir(parents=True)
        accounts = root / "accounts.conf"
        accounts.write_text(f"[account {self.account}]\ntype = carddav\naddress = me@example.com\n"
                            "password-cmd = true\nurl = https://dav.example.com/\n")
        for target, values in ((edit, {"DATA_DIR": self.data, "BASE_DIR": self.base, "ACCOUNTS": accounts}),
                               (cards, {"DATA_DIR": self.data, "ACCOUNTS": accounts})):
            for name, value in values.items():
                patcher = mock.patch.object(target, name, value)
                patcher.start()
                self.addCleanup(patcher.stop)
        patcher = mock.patch.object(edit.signal_emit, "card")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.path = self.book / "c.vcf"

    def open(self, text):
        """The card on disk and the draft the editor opens on it, as JSON goes between them"""
        self.path.write_bytes(text.encode())
        x = next(c for c in cards.load(photos=False)[1] if c["id"] == f"{self.account}/card/c.vcf")

        def line(v):
            return dict(v, orig=dict(v))
        draft = {"id": x["id"], "account": x["account"], "given": x["given"], "family": x["family"],
                 "company": x["company"], "title": x["title"], "nickname": x["nickname"], "note": x["note"],
                 "birthday": x["birthday"], "newPhoto": None,
                 **{k: [line(v) for v in x[k]] for k in ("phones", "emails", "urls", "addresses")}}
        draft["loaded"] = copy.deepcopy(draft)
        return json.loads(json.dumps(draft))

    def save(self, draft):
        edit.save(json.loads(json.dumps(draft)))
        return self.path.read_bytes().decode()

    def lines(self, text, name):
        return [vcard.unescape(x.value) for x in vcard.parse(text) if x.name == name]

    def test_saved_as_loaded_is_the_same_file(self):
        text = card("N:Virtanen;Maija;;;", "FN:Dr. Maija Virtanen",
                    "item1.TEL;type=CELL;type=VOICE;type=pref:+358 40 111 1111", "item1.X-ABLABEL:_$!<Mobile>!$_",
                    "NOTE:A long note that the server folded at its own place\\, not where we w",
                    " ould have folded it", "X-SOCIALPROFILE;type=twitter:x-apple:maija", newline="\n")
        self.assertEqual(self.save(self.open(text)), text)
        self.assertFalse(self.base.exists())

    def test_multibyte_note_folds_between_characters(self):
        draft = self.open(BASIC)
        draft["note"] = "Äitienpäivä 🌷 " * 12
        text = self.save(draft)
        for line in text.split("\r\n"):
            self.assertLessEqual(len(line.encode()), vcard.FOLD)
        self.assertEqual(self.lines(text, "NOTE"), [("Äitienpäivä 🌷 " * 12).strip()])

    def test_stale_draft_keeps_the_other_sides_changes(self):
        draft = self.open(BASIC)
        # A sync brings the phone's edit while the editor is open: a number before the others, and a new note
        phone = card("N:Virtanen;Maija;;;", "FN:Maija Virtanen", "TEL;TYPE=WORK:+358 9 333 3333",
                     "TEL;TYPE=CELL:+358 40 111 1111", "TEL;TYPE=HOME:+358 9 222 2222", "NOTE:from the phone")
        self.path.write_text(phone)
        draft["family"] = "Korhonen"
        text = self.save(draft)
        self.assertEqual(self.lines(text, "NOTE"), ["from the phone"])
        self.assertEqual(sorted(self.lines(text, "TEL")), ["+358 40 111 1111", "+358 9 222 2222", "+358 9 333 3333"])
        self.assertEqual(self.lines(text, "N"), ["Korhonen;Maija;;;"])
        self.assertEqual(self.lines(text, "FN"), ["Maija Korhonen"])
        # The base is what the server has now (the phone's), for merge.py
        self.assertEqual((self.base / "work" / (UID + ".vcf")).read_bytes().decode(), phone)

    def test_stale_draft_edits_and_removes_the_lines_it_meant(self):
        draft = self.open(BASIC)
        self.path.write_text(card("N:Virtanen;Maija;;;", "FN:Maija Virtanen", "TEL;TYPE=WORK:+358 9 333 3333",
                                  "TEL;TYPE=CELL:+358 40 111 1111", "TEL;TYPE=HOME:+358 9 222 2222", "NOTE:old"))
        draft["phones"] = [p for p in draft["phones"] if p["label"] != "mobile"]     # CELL removed here
        draft["phones"][0]["value"] = "+358 9 999 9999"                              # HOME changed here
        text = self.save(draft)
        self.assertEqual(sorted(self.lines(text, "TEL")), ["+358 9 333 3333", "+358 9 999 9999"])
        self.assertIn("TEL;TYPE=HOME:+358 9 999 9999", text)

    def test_line_the_phone_changed_stays_the_phones(self):
        draft = self.open(BASIC)
        self.path.write_text(BASIC.replace("+358 9 222 2222", "+358 9 777 7777"))
        draft["note"] = "new here"
        text = self.save(draft)
        self.assertEqual(sorted(self.lines(text, "TEL")), ["+358 40 111 1111", "+358 9 777 7777"])
        self.assertEqual(self.lines(text, "NOTE"), ["new here"])

    def test_a_company_given_a_name_is_shown_by_it(self):
        draft = self.open(card("N:;;;;", "FN:Acme", "ORG:Acme", "X-ABShowAs:COMPANY"))
        draft["given"] = "Maija"
        self.assertEqual(self.lines(self.save(draft), "X-ABSHOWAS"), [])

    def test_a_persons_card_marked_a_company_keeps_its_mark(self):
        draft = self.open(card("N:Virtanen;Maija;;;", "FN:Maija Virtanen", "ORG:Acme", "X-ABShowAs:COMPANY"))
        draft["title"] = "CEO"
        self.assertEqual(self.lines(self.save(draft), "X-ABSHOWAS"), ["COMPANY"])

    def test_relabel_keeps_a_value_with_commas_whole(self):
        number, maps = "+358 9 123 4567,,89", "https://www.google.com/maps/@60.17,24.94,15z"
        draft = self.open(card("FN:Maija", "TEL;TYPE=HOME:" + number, "URL:" + maps))
        self.assertEqual([p["value"] for p in draft["phones"]], [number])
        self.assertEqual([u["value"] for u in draft["urls"]], [maps])
        draft["phones"][0]["label"] = "main"
        draft["urls"][0]["label"] = "work"
        text = self.save(draft)
        self.assertIn("TEL;TYPE=MAIN:" + number + "\r\n", text)
        self.assertIn("URL;TYPE=WORK:" + maps + "\r\n", text)

    def test_without_loaded_the_cards_own_values_are_compared(self):
        # A caller that sends no `loaded` (as before): a line it leaves out is removed, the rest compared to the file
        draft = self.open(BASIC)
        del draft["loaded"]
        draft["phones"] = draft["phones"][:1]
        text = self.save(draft)
        self.assertEqual(self.lines(text, "TEL"), ["+358 40 111 1111"])
        self.assertEqual(self.lines(text, "NOTE"), ["old"])


class DashedAccount(Saving):
    """The base goes under the account's pair name, where merge.py looks (config.pair_name)"""
    account = "my-work"

    def test_stale_draft_keeps_the_other_sides_changes(self):
        draft = self.open(BASIC)
        self.path.write_text(BASIC.replace("NOTE:old", "NOTE:phone"))
        draft["family"] = "Korhonen"
        self.save(draft)
        self.assertTrue((self.base / "my_work" / (UID + ".vcf")).exists())
        self.assertFalse((self.base / "my-work").exists())


if __name__ == "__main__":
    unittest.main()
