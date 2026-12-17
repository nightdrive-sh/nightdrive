#!/usr/bin/env python3
"""An account's signature written into account.conf (#3314): `.github/ci/check.py --test plugins/mail/lib/signature_test.py`.
Only the section's signature changes: the other accounts, keys and comments stay as they were written, and Mail signs
with a "-- " line it adds itself, never twice."""

import configparser
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import compose  # noqa: E402
import signature  # noqa: E402

CONF = """# My accounts
[account work]
name = Your Name
address = you@example.com
signature = Your Name
  Example Ltd
# the password comes from the keyring
password-cmd = secret-tool lookup service example

[account home]
name = Your Name
address = you@example.org
sent = home/Sent
"""


class Signature(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "account.conf")
        Path(self.path).write_text(CONF)
        os.chmod(self.path, 0o600)
        patch = mock.patch.object(compose, "CONFIG", self.path)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.dir.cleanup)

    def run_cli(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = signature.main(list(argv))
        return code, out.getvalue()

    def test_read(self):
        code, out = self.run_cli("work", "--json")
        self.assertEqual((code, json.loads(out)), (0, {"account": "work", "signature": "Your Name\nExample Ltd"}))
        code, out = self.run_cli("--json")
        self.assertEqual(json.loads(out)["signatures"][1], {"account": "home", "signature": ""})
        self.assertEqual(self.run_cli("work"), (0, "Your Name\nExample Ltd\n"))

    def test_replace_keeps_the_rest(self):
        self.run_cli("work", "--set", "Your Name\n\nExample Ltd\n+358 40 000 0000\n")
        want = CONF.replace("signature = Your Name\n  Example Ltd\n",
                            "signature = Your Name\n\n  Example Ltd\n  +358 40 000 0000\n")
        self.assertEqual(Path(self.path).read_text(), want)
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o600)
        acc = compose.accounts()["work"]
        self.assertEqual(compose.signature(acc), "-- \nYour Name\n\nExample Ltd\n+358 40 000 0000")
        self.assertEqual(acc["password-cmd"], "secret-tool lookup service example")

    def test_add_to_an_account_without_one(self):
        self.run_cli("home", "--set", "Home me")
        self.assertEqual(Path(self.path).read_text(), CONF.replace("sent = home/Sent\n", "sent = home/Sent\nsignature = Home me\n"))
        # The first account's section keeps its gap to the next
        self.assertIn("password-cmd = secret-tool lookup service example\n\n[account home]", Path(self.path).read_text())

    def test_remove(self):
        self.run_cli("work", "--set", "")
        self.assertEqual(Path(self.path).read_text(), CONF.replace("signature = Your Name\n  Example Ltd\n", ""))
        self.assertEqual(compose.signature(compose.accounts()["work"]), "")

    def test_separator_typed_is_not_doubled(self):
        self.run_cli("work", "--set", "-- \nYour Name")
        self.assertIn("signature = Your Name\n#", Path(self.path).read_text())
        self.assertEqual(compose.signature(compose.accounts()["work"]), "-- \nYour Name")

    def test_separator_already_in_the_file(self):
        Path(self.path).write_text(CONF.replace("signature = Your Name", "signature = --\n  Your Name"))
        self.assertEqual(compose.signature(compose.accounts()["work"]), "-- \nYour Name\nExample Ltd")
        self.assertEqual(self.run_cli("work"), (0, "Your Name\nExample Ltd\n"))

    def test_comment_like_line_is_refused(self):
        code, out = self.run_cli("work", "--set", "Me\n# not a comment", "--json")
        self.assertEqual(code, 1)
        self.assertIn("error", json.loads(out))
        self.assertEqual(Path(self.path).read_text(), CONF)

    def test_unknown_account(self):
        code, out = self.run_cli("nope", "--set", "x", "--json")
        self.assertEqual(code, 1)
        self.assertIn("No account nope", json.loads(out)["error"])

    def test_single_account_section(self):
        Path(self.path).write_text("[account]\naddress = a@b.c\nsent = solo/Sent\n")
        self.run_cli("solo", "--set", "A\nB")
        cp = configparser.ConfigParser(interpolation=None)
        cp.read(self.path)
        self.assertEqual(cp["account"]["signature"], "A\nB")

    def test_link_stays_a_link(self):
        link = os.path.join(self.dir.name, "link.conf")
        os.symlink(self.path, link)
        with mock.patch.object(compose, "CONFIG", link):
            self.run_cli("work", "--set", "New")
        self.assertTrue(os.path.islink(link))
        self.assertIn("signature = New\n", Path(self.path).read_text())


if __name__ == "__main__":
    unittest.main()
