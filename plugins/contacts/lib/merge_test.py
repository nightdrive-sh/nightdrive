#!/usr/bin/env python3
"""merge.py, vdirsyncer's conflict resolution, merges a card both sides changed against the base edit.py kept, for
an account with - in its name too (#4737): `.github/ci/check.py --test plugins/contacts/lib/merge_test.py`."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import config  # noqa: E402
import edit  # noqa: E402
import merge  # noqa: E402
import vcard  # noqa: E402

UID = "4D2C1A0B-0000-4000-8000-000000000002"


def card(*lines):
    return "\r\n".join(["BEGIN:VCARD", "VERSION:3.0", "UID:" + UID, "FN:Maija", *lines, "END:VCARD"]) + "\r\n"


BASE = card("TEL;TYPE=CELL:+358 40 111 1111", "TEL;TYPE=HOME:+358 9 222 2222", "NOTE:old")
LOCAL = card("TEL;TYPE=CELL:+358 40 111 1111", "NOTE:old", "TITLE:Chef")      # HOME removed here, a title added
REMOTE = card("TEL;TYPE=CELL:+358 40 111 1111", "TEL;TYPE=HOME:+358 9 222 2222", "TEL;TYPE=WORK:+358 9 333 3333",
              "NOTE:from the phone")


class Merge(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for target in (edit, merge):
            patcher = mock.patch.object(target, "BASE_DIR", self.root / "base")
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_merge(self, account):
        """edit.py keeps the base as it saves; vdirsyncer then calls merge.py with its storages' files"""
        edit.keep_base(account, UID, BASE)
        pair = config.pair_name(account)
        remote, local = self.root / (pair + "_remote"), self.root / (pair + "_local")
        remote.write_text(REMOTE)
        local.write_text(LOCAL)
        merge.main(str(remote), str(local))
        text = remote.read_text()
        self.assertEqual(text, local.read_text())
        lines = vcard.parse(text)
        return ({vcard.unescape(x.value) for x in lines if x.name == "TEL"},
                {x.name: vcard.unescape(x.value) for x in lines if x.name in ("NOTE", "TITLE")})

    def test_each_sides_change_stays(self):
        for account in ("work", "my-work", "a-b-c"):
            with self.subTest(account=account):
                tels, fields = self.run_merge(account)
                self.assertEqual(tels, {"+358 40 111 1111", "+358 9 333 3333"})
                self.assertEqual(fields, {"NOTE": "from the phone", "TITLE": "Chef"})

    def test_without_a_base_nothing_is_removed(self):
        remote, local = self.root / "x_remote", self.root / "x_local"
        remote.write_text(REMOTE)
        local.write_text(LOCAL)
        merge.main(str(remote), str(local))
        tels = {vcard.unescape(x.value) for x in vcard.parse(remote.read_text()) if x.name == "TEL"}
        self.assertEqual(tels, {"+358 40 111 1111", "+358 9 222 2222", "+358 9 333 3333"})

    def test_both_changed_one_field_this_side_wins(self):
        base = vcard.parse(card("NOTE:old"))
        out = merge.merge(vcard.parse(card("NOTE:phone")), vcard.parse(card("NOTE:here")), base)
        self.assertEqual([x.value for x in out if x.name == "NOTE"], ["here"])


if __name__ == "__main__":
    unittest.main()
