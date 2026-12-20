#!/usr/bin/env python3
"""Claude's contacts_add and contacts_update, and their undo (#5544):
`.github/ci/check.py --test plugins/contacts/lib/claude_edit_test.py`.

Everything is in a throwaway folder with two accounts (home, and work, marked shared); the sync, the signals and the
hour's count of people are stubbed."""

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import cards  # noqa: E402
import claude_edit  # noqa: E402
import edit  # noqa: E402
import lookup  # noqa: E402
import vcard  # noqa: E402


def card(uid, *lines):
    return "\r\n".join(["BEGIN:VCARD", "VERSION:3.0", "UID:" + uid, *lines, "END:VCARD"]) + "\r\n"


MATTI = card("M1", "N:Virtanen;Matti;;;", "FN:Matti Virtanen", "TEL;TYPE=CELL:+358 40 111 1111",
             "EMAIL;TYPE=INTERNET:matti@example.com", "X-CUSTOM:kept as it is", "NOTE:door 1234")
MATTI_WORK = card("M2", "N:Virtanen;Matti;;;", "FN:Matti Virtanen", "TEL;TYPE=WORK:040 111 1111",
                  "TITLE:Engineer")


class ClaudeEdit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.data = root / "data"
        for account in ("home", "work"):
            (self.data / account / "card").mkdir(parents=True)
        accounts = root / "accounts.conf"
        accounts.write_text("[account home]\ntype = carddav\naddress = me@example.com\nurl = https://a.example/\n\n"
                            "[account work]\ntype = carddav\naddress = me@work.example\nurl = https://b.example/\n"
                            "shared = yes\n")
        self.synced = []
        patches = [(edit, "DATA_DIR", self.data), (edit, "BASE_DIR", root / "base"), (edit, "ACCOUNTS", accounts),
                   (cards, "DATA_DIR", self.data), (cards, "ACCOUNTS", accounts),
                   (claude_edit, "UNDO_DIR", root / "undo"), (lookup, "SHOWN", None),
                   (claude_edit, "sync", lambda accounts, force=(): self.synced.append(sorted(accounts)) or True)]
        for target, name, value in patches:
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        for target in (edit.signal_emit, claude_edit.signal_emit):
            p = mock.patch.object(target, "card")
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(claude_edit.given_lib, "take")
        self.taken = p.start()
        self.addCleanup(p.stop)
        self.matti = self.data / "home/card/m.vcf"
        self.matti.write_bytes(MATTI.encode())

    def lines(self, path, name):
        return [vcard.unescape(x.value) for x in vcard.parse(path.read_bytes().decode()) if x.name == name]

    def files(self):
        return sorted(str(p.relative_to(self.data)) for p in self.data.rglob("*.vcf"))

    def test_add_writes_a_card_and_undo_takes_it_away(self):
        out = claude_edit.add({"given": "Liisa", "family": "Laine", "company": "Laine Oy",
                               "phones": [{"value": "+358 50 222 2222"}], "emails": [{"value": "liisa@example.com",
                                                                                     "label": "work"}],
                               "addresses": [{"street": "Rinnetie 9", "code": "00100", "city": "Helsinki"}],
                               "birthday": "3.5.1980"})
        path = self.data / out["id"]
        self.assertEqual(out["name"], "Liisa Laine")
        self.assertEqual(out["accounts"], ["home"])         # the first account without one named
        self.assertEqual(out["account_name"], "me@example.com")   # two CardDAV accounts: named by address
        self.assertEqual(self.lines(path, "TEL"), ["+358 50 222 2222"])
        self.assertIn("TYPE=CELL", path.read_text())       # a number without a label is a mobile's
        self.assertEqual(self.lines(path, "BDAY"), ["1980-05-03"])
        self.assertEqual(out["addresses"][0]["value"], "Rinnetie 9\n00100 Helsinki")
        self.assertEqual(self.synced, [["home"]])
        claude_edit.restore(out["undo"])
        self.assertFalse(path.exists())
        self.assertEqual(self.files(), ["home/card/m.vcf"])

    def test_add_refuses_a_name_already_there_unless_told(self):
        with self.assertRaises(SystemExit) as e:
            claude_edit.add({"given": "Matti", "family": "Virtanen"})
        self.assertIn("contacts_update", str(e.exception))
        self.assertEqual(self.files(), ["home/card/m.vcf"])
        claude_edit.add({"given": "Matti", "family": "Virtanen", "duplicate": True})
        self.assertEqual(len(self.files()), 2)

    def test_update_changes_only_what_it_names_and_undo_puts_it_back(self):
        before = self.matti.read_bytes()
        out = claude_edit.update("home/card/m.vcf", {"add_phones": [{"value": "+358 44 333 3333", "label": "work"}],
                                                     "remove_phones": ["040 111 1111"], "title": "CTO",
                                                     "note_append": "Met at Slush"})
        self.assertEqual(self.lines(self.matti, "TEL"), ["+358 44 333 3333"])
        self.assertEqual(self.lines(self.matti, "TITLE"), ["CTO"])
        self.assertEqual(self.lines(self.matti, "NOTE"), ["door 1234\n\nMet at Slush"])
        self.assertIn("X-CUSTOM:kept as it is", self.matti.read_text())
        self.assertEqual(self.lines(self.matti, "EMAIL"), ["matti@example.com"])
        self.taken.assert_not_called()                     # not Claude's call: nothing counted
        claude_edit.restore(out["undo"])
        self.assertEqual(self.matti.read_bytes(), before)
        with self.assertRaises(SystemExit):
            claude_edit.restore(out["undo"])               # done already

    def test_a_person_in_two_accounts_changes_in_both_or_one(self):
        work = self.data / "work/card/m.vcf"
        work.write_bytes(MATTI_WORK.encode())
        out = claude_edit.update("home/card/m.vcf", {"add_emails": [{"value": "matti@new.example"}]})
        self.assertIn("matti@new.example", self.lines(work, "EMAIL"))
        self.assertIn("matti@new.example", self.lines(self.matti, "EMAIL"))
        self.assertEqual(self.synced, [["home", "work"]])
        claude_edit.restore(out["undo"])
        self.assertEqual(work.read_bytes(), MATTI_WORK.encode())
        claude_edit.update("home/card/m.vcf", {"nickname": "Masa", "account": "work"})
        self.assertEqual(self.lines(work, "NICKNAME"), ["Masa"])
        self.assertEqual(self.lines(self.matti, "NICKNAME"), [])

    def test_nothing_to_change_and_a_bad_birthday_write_nothing(self):
        before = self.matti.read_bytes()
        with self.assertRaises(SystemExit) as e:
            claude_edit.update("home/card/m.vcf", {"add_phones": [{"value": "040 111 1111"}]})
        self.assertIn("Nothing to change", str(e.exception))
        with self.assertRaises(SystemExit):
            claude_edit.update("home/card/m.vcf", {"title": "CTO", "birthday": "31.2.1980"})
        self.assertEqual(self.matti.read_bytes(), before)
        self.assertEqual(list((claude_edit.UNDO_DIR).glob("*.json")) if claude_edit.UNDO_DIR.exists() else [], [])

    def test_undo_leaves_a_card_changed_since(self):
        out = claude_edit.update("home/card/m.vcf", {"title": "CTO"})
        self.matti.write_bytes(self.matti.read_bytes().replace(b"CTO", b"CEO"))   # the phone's edit, synced
        with self.assertRaises(SystemExit) as e:
            claude_edit.restore(out["undo"])
        self.assertIn("changed since", str(e.exception))
        self.assertEqual(self.lines(self.matti, "TITLE"), ["CEO"])

    def test_claude_writes_only_what_access_gives_it(self):
        with mock.patch.object(lookup, "SHOWN", {"phones", "emails"}):
            before = self.matti.read_bytes()
            for change in ({"add_addresses": [{"street": "Rinnetie 9"}]}, {"birthday": "1980-05-03"},
                           {"note_append": "x"}, {"title": "CTO"}):
                with self.subTest(change=change), self.assertRaises(SystemExit) as e:
                    claude_edit.update("home/card/m.vcf", change)
                self.assertIn("Access", str(e.exception))
            self.assertEqual(self.matti.read_bytes(), before)
            with self.assertRaises(SystemExit):
                claude_edit.add({"given": "Liisa", "note": "x"})
            out = claude_edit.update("home/card/m.vcf", {"add_phones": [{"value": "+358 44 333 3333"}]})
            self.assertNotIn("note", out)                  # the reply keeps to Access too
            self.assertNotIn("title", out)
            self.taken.assert_called_with(["home/card/m.vcf"])

    def test_claude_cant_clear_a_part_access_hides(self):
        self.matti.write_bytes(MATTI.replace("NOTE:", "ORG:Acme\r\nTITLE:CTO\r\nBDAY:1980-05-03\r\nNOTE:").encode())
        before = self.matti.read_bytes()
        with mock.patch.object(lookup, "SHOWN", set()):
            for change in ({"company": ""}, {"title": ""}, {"birthday": ""}, {"remove_phones": ["040 111 1111"]}):
                with self.subTest(change=change), self.assertRaises(SystemExit):
                    claude_edit.update("home/card/m.vcf", change)
        self.assertEqual(self.matti.read_bytes(), before)

    def test_claude_cant_leave_a_card_named_by_what_access_hides(self):
        self.matti.write_bytes(MATTI.replace("NOTE:", "ORG:Acme\r\nNOTE:").encode())
        before = self.matti.read_bytes()
        with mock.patch.object(lookup, "SHOWN", {"phones"}), self.assertRaises(SystemExit) as e:
            claude_edit.update("home/card/m.vcf", {"given": "", "family": ""})
        self.assertIn("needs a name", str(e.exception))
        self.assertEqual(self.matti.read_bytes(), before)

    def test_over_the_hours_limit_add_writes_nothing(self):
        self.taken.side_effect = LookupError("Not given: 100 people in the last hour")
        with mock.patch.object(lookup, "SHOWN", {"phones"}), \
                mock.patch("sys.stdin", io.StringIO(json.dumps({"given": "New", "family": "Person"}))), \
                self.assertRaises(SystemExit) as e:
            claude_edit.main(["add", "--json"])
        self.assertIn("Not given", str(e.exception))
        self.assertEqual(self.files(), ["home/card/m.vcf"])

    def test_add_counts_the_id_it_writes(self):
        with mock.patch.object(lookup, "SHOWN", {"phones"}):
            out = claude_edit.add({"given": "New", "family": "Person"})
        self.taken.assert_called_once_with([out["id"]])

    def test_a_shared_account_asks(self):
        def shared(*argv):
            with mock.patch("sys.stdout", new_callable=io.StringIO) as out:
                claude_edit.main(["shared", *argv])
            return out.getvalue().strip()
        self.assertEqual(shared(), "no")
        self.assertEqual(shared("--account", "work"), "yes")
        self.assertEqual(shared("--who", "home/card/m.vcf"), "no")
        (self.data / "work/card/m.vcf").write_bytes(MATTI_WORK.encode())
        self.assertEqual(shared("--who", "home/card/m.vcf"), "yes")
        self.assertEqual(shared("--who", "home/card/m.vcf", "--account", "home"), "no")

    def test_main_reads_json_on_stdin(self):
        with mock.patch("sys.stdin", io.StringIO(json.dumps({"title": "CTO"}))), \
                mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            claude_edit.main(["update", "--json", "home/card/m.vcf"])
        reply = json.loads(out.getvalue())
        self.assertEqual(reply["title"], "CTO")
        self.assertTrue(reply["undo"])


if __name__ == "__main__":
    unittest.main()
