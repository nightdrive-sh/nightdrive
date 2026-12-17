#!/usr/bin/env python3
"""All contacts makes one person of two cards only when they share a number, an email address or a postal address
(#4738): `.github/ci/check.py --test plugins/contacts/lib/cards_test.py`."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import cards  # noqa: E402


def card(name, *lines):
    return "BEGIN:VCARD\r\nVERSION:3.0\r\nFN:" + name + "\r\n" + "".join(x + "\r\n" for x in lines) + "END:VCARD\r\n"


class People(unittest.TestCase):
    def people(self, icloud, google):
        """people() of the cards as load() reads them from an iCloud and a Google folder"""
        with tempfile.TemporaryDirectory() as tmp:
            data, conf = Path(tmp) / "contacts", Path(tmp) / "accounts.conf"
            conf.write_text("[account icloud]\ntype = icloud\n\n[account google]\ntype = google\n")
            for account, text in (("icloud", icloud), ("google", google)):
                (data / account).mkdir(parents=True)
                (data / account / "a.vcf").write_text(text)
            with mock.patch.object(cards, "DATA_DIR", data), mock.patch.object(cards, "ACCOUNTS", conf):
                return cards.people(cards.load(photos=False)[1])

    def test_a_card_with_only_an_address_is_another_person(self):
        got = self.people(card("Matti Virtanen", "TEL;TYPE=CELL:+358 40 123 4567"),
                          card("Matti Virtanen", "ADR;TYPE=HOME:;;Rinnetie 9;Helsinki;;00100;Finland",
                               "NOTE:the plumber"))
        self.assertEqual(len(got), 2)
        self.assertEqual(sorted(len(p["ids"]) for p in got), [1, 1])
        self.assertEqual([p["note"] for p in got if p["phones"]], [""])

    def test_a_card_with_nothing_to_compare_is_another_person(self):
        got = self.people(card("Matti Virtanen", "EMAIL:matti@example.com"), card("Matti Virtanen", "NOTE:the plumber"))
        self.assertEqual(len(got), 2)

    def test_the_same_address_is_one_person(self):
        got = self.people(card("Matti Virtanen", "TEL:+358 40 123 4567", "ADR:;;Rinnetie 9;Helsinki;;00100;"),
                          card("Matti Virtanen", "ADR:;;9 rinnetie;Helsinki;;00100;", "NOTE:the plumber"))
        self.assertEqual(len(got), 1)
        self.assertEqual(sorted(got[0]["ids"]), ["google/a.vcf", "icloud/a.vcf"])
        self.assertEqual(got[0]["note"], "the plumber")

    def test_the_same_number_is_one_person(self):
        got = self.people(card("Matti Virtanen", "TEL:+358 40 123 4567"),
                          card("matti virtanen", "TEL:040 123 4567", "EMAIL:matti@example.com"))
        self.assertEqual(len(got), 1)
        self.assertEqual(len(got[0]["ids"]), 2)


if __name__ == "__main__":
    unittest.main()
