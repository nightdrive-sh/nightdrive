#!/usr/bin/env python3
"""vcard.py reads a card into its own lines and writes it back as it came (#4737):
`.github/ci/check.py --test plugins/contacts/lib/vcard_test.py`."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import vcard  # noqa: E402

CARD = ("BEGIN:VCARD\r\nVERSION:3.0\r\nN:Virtanen;Maija;;;\r\nFN:Maija Virtanen\r\n"
        "item1.TEL;type=CELL;type=VOICE;type=pref:+358 40 123 4567\r\nitem1.X-ABLABEL:_$!<Mobile>!$_\r\n"
        "NOTE:A note long enough to be folded by the server that wrote it\\, at its own pl\r\n ace in the line\r\n"
        "URL:https://www.google.com/maps/@60.17,24.94,15z\r\nEND:VCARD\r\n")


class RoundTrip(unittest.TestCase):
    def test_written_back_to_the_byte(self):
        self.assertEqual(vcard.serialize(vcard.parse(CARD)), CARD)

    def test_newline_kept(self):
        lf = CARD.replace("\r\n", "\n")
        self.assertEqual(vcard.serialize(vcard.parse(lf), "\n"), lf)

    def test_unfolded_and_comma_kept(self):
        lines = {x.name: x for x in vcard.parse(CARD)}
        self.assertEqual(vcard.unescape(lines["NOTE"].value),
                         "A note long enough to be folded by the server that wrote it, at its own place in the line")
        self.assertEqual(lines["URL"].value, "https://www.google.com/maps/@60.17,24.94,15z")

    def test_quoted_param_with_colon(self):
        x = vcard.Line('item2.ADR;LABEL="Street 1:B; Town":;;Street 1;Town;;00100;Finland')
        self.assertEqual((x.group, x.name, x.value), ("item2", "ADR", ";;Street 1;Town;;00100;Finland"))
        self.assertEqual(x.build(), x.raw)


class Fold(unittest.TestCase):
    def test_multibyte_text_folds_between_characters(self):
        x = vcard.make("NOTE", "äö€😀 " * 40)
        folded = vcard.fold(x)
        for i, line in enumerate(folded.split("\r\n")):
            self.assertLessEqual(len(line.encode()), vcard.FOLD)
            if i:
                self.assertTrue(line.startswith(" "))
        back = vcard.parse("BEGIN:VCARD\r\n" + folded + "\r\nEND:VCARD\r\n")
        self.assertEqual(back[0].value, "äö€😀 " * 40)


class Units(unittest.TestCase):
    def test_item_group_is_one_unit_led_by_its_value(self):
        units = vcard.units(vcard.parse(CARD))
        tel = next(u for u in units if u[0].name == "TEL")
        self.assertEqual([x.name for x in tel[1]], ["TEL", "X-ABLABEL"])

    def test_escape_round_trip(self):
        for text in ("a,b;c\\d", "line\nnext", ""):
            self.assertEqual(vcard.unescape(vcard.escape(text)), text)
        self.assertEqual(vcard.components("a\\;b;c"), ["a\\;b", "c"])


if __name__ == "__main__":
    unittest.main()
