#!/usr/bin/env python3
"""`status backup` (#1615): the top bar's mark is there only while the backup has failed or is stale. Runs the real
`nightdrive backup status` on a made-up state in a throwaway home."""

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLI = HERE.parent.parent / "backup/lib/cli.py"


def stamp(hours_ago):
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(time.time() - hours_ago * 3600))


@unittest.skipUnless(shutil.which("jq"), "needs jq")
class StatusBackup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        nd = self.home / ".local/bin/nightdrive"
        nd.parent.mkdir(parents=True)
        nd.write_text(f'#!/bin/bash\nshift; exec python3 -I "{CLI}" "$@"\n')
        nd.chmod(0o755)
        self.env = {"HOME": str(self.home), "PATH": os.environ["PATH"], "NIGHTDRIVE_BACKUP_NO_TIMER": "1"}

    def status(self, **st):
        conf = self.home / ".config/nightdrive/backup.conf"
        conf.parent.mkdir(parents=True, exist_ok=True)
        conf.write_text("repository = /nonexistent\npassword-cmd = echo x\n")
        state = self.home / ".local/state/nightdrive/backup/status.json"
        state.parent.mkdir(parents=True, exist_ok=True)
        state.write_text(json.dumps(st))
        return self.run_status()

    def run_status(self):
        out = subprocess.run(["bash", str(HERE / "status"), "backup"], env=self.env, capture_output=True, text=True,
                             check=True)
        return json.loads(out.stdout)

    def test_hidden_when_not_set_up(self):
        self.assertEqual(self.run_status()["icon"], "")

    def test_only_while_something_is_wrong(self):
        self.assertEqual(self.status(state="ok", last_ok=stamp(5))["icon"], "")
        self.assertEqual(self.status(state="error", error="x", last_ok=stamp(5)),
                         {"icon": "archive-x", "text": "", "class": "critical"})
        self.assertEqual(self.status(state="ok", last_ok=stamp(1))["icon"], "")

    def test_out_of_reach_after_three_days(self):
        self.assertEqual(self.status(state="offline", error="x", last_ok=stamp(50))["icon"], "")
        self.assertEqual(self.status(state="offline", error="x", last_ok=stamp(80))["icon"], "archive-x")

    def test_the_icon_is_in_the_repo(self):
        # No download for a mark that comes when something is wrong, maybe the network
        self.assertTrue((HERE.parent / "icons/lucide/archive-x.svg").exists())


if __name__ == "__main__":
    unittest.main()
