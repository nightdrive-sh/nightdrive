#!/usr/bin/env python3
"""jotta_status (#5549): jotta-cli's JSON cut to the Sync folder's state, without the account's e-mail or name, and
up_to_date from jotta-cli's own status line, else from what moves and the file counts. jotta-cli is a stand-in here."""
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import status  # noqa: E402

RAW = {
    "User": {"Email": "someone@example.com", "Fullname": "Some One", "AccountInfo": {"Usage": 500}},
    "Sync": {"Enabled": True, "RootPath": "/home/x/Jotta", "Count": {"Files": 10, "Bytes": 1000},
             "RemoteCount": {"Files": 10, "Bytes": 990}, "FolderCount": 3, "LastUpdateMS": 1797799211668},
    "State": {"Uploading": {}, "Downloading": {}},
}
TEXT = """ Sync      :
   Path      : /home/x/Jotta
   Mode      : listening to events
   Status    : Up to date - 2026-12-20 22:40:11
"""


class Summary(unittest.TestCase):
    def test_up_to_date_by_its_words(self):
        s = status.summary(RAW, TEXT)
        self.assertTrue(s["up_to_date"])
        self.assertEqual((s["status"], s["mode"]), ("Up to date - 2026-12-20 22:40:11", "listening to events"))
        self.assertEqual((s["files"], s["remote_files"], s["usage_bytes"]), (10, 10, 500))

    def test_only_the_sync_sections_words(self):
        """With no Sync section, a backup folder's Status isn't Sync's"""
        rule = "-" * 40
        backup = f"{rule}\n Backup :\n{rule}\n   Path : /home/x/Pictures\n   Status : Up to date - 2026-12-20\n{rule}\n"
        self.assertEqual(status.text_lines(backup), {})
        both = f"{rule}\n Sync      :\n{rule}\n{TEXT.split(chr(10), 1)[1]}{rule}\n" + backup.replace("Up to", "Not up to")
        self.assertEqual(status.text_lines(both)["status"], "Up to date - 2026-12-20 22:40:11")

    def test_no_personal_details(self):
        said = json.dumps(status.summary(RAW, TEXT))
        self.assertNotIn("someone@example.com", said)
        self.assertNotIn("Some One", said)

    def test_syncing(self):
        raw = json.loads(json.dumps(RAW))
        raw["State"]["Uploading"] = {f"/home/x/Jotta/f{i}": {} for i in range(12)}
        s = status.summary(raw, "")
        self.assertFalse(s["up_to_date"])
        self.assertEqual((s["uploading"], len(s["uploading_files"])), (12, status.LIST_MAX))
        self.assertIn("syncing", s["line"])

    def test_counts_without_its_words(self):
        raw = json.loads(json.dumps(RAW))
        self.assertTrue(status.summary(raw, "")["up_to_date"], "bytes differ a little: not compared")
        raw["Sync"]["RemoteCount"]["Files"] = 9
        self.assertFalse(status.summary(raw, "")["up_to_date"])

    def test_not_logged_in(self):
        s = status.summary({"Sync": {}}, "")
        self.assertFalse(s["logged_in"])
        self.assertIn("isn't logged in", s["line"])


class Command(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.bin = Path(tmp.name)
        p = mock.patch.dict(os.environ, {"PATH": str(self.bin)})
        p.start()
        self.addCleanup(p.stop)

    def cli(self, script):
        f = self.bin / "jotta-cli"
        f.write_text("#!/bin/sh\n" + script)
        f.chmod(0o755)
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = status.main()
        return code, out.getvalue(), err.getvalue()

    def test_runs(self):
        Path(self.bin / "raw.json").write_text(json.dumps(RAW))
        code, out, _ = self.cli(f'[ "$2" = --json ] && exec /bin/cat "{self.bin}/raw.json"\n'
                                f'printf "%s" "{TEXT}"\n')
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["status"], "Up to date - 2026-12-20 22:40:11")

    def test_daemon_down(self):
        code, _, err = self.cli('echo "Error: connection refused" >&2; exit 1\n')
        self.assertEqual(code, 1)
        self.assertIn("run_jottad", err)

    def test_not_installed(self):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(status.main(), 1)
        self.assertIn("isn't installed", err.getvalue())


if __name__ == "__main__":
    unittest.main()
