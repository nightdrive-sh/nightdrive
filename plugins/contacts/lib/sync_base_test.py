#!/usr/bin/env python3
"""`contacts sync` clears the bases merge.py needed once vdirsyncer is through, but not one a save made while it ran
(#4737): `.github/ci/check.py --test plugins/contacts/lib/sync_base_test.py`. vdirsyncer is a stub on PATH that saves
"during" the sync; everything is in a throwaway HOME."""

import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

CONTACTS = Path(__file__).resolve().parent.parent / "bin/contacts"

STUB = """#!/bin/sh
# vdirsyncer -c CONFIG COMMAND …: a save lands while the sync runs
case "$3" in
  sync) mkdir -p "$BASE/my_work" && echo during > "$BASE/my_work/during.vcf" ;;
esac
exit 0
"""


class SyncClearsBases(unittest.TestCase):
    def test_only_bases_from_before_the_sync_go(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            env = {"HOME": tmp, "PATH": f"{tmp}/bin:" + os.environ.get("PATH", "/usr/bin:/bin"),
                   "XDG_RUNTIME_DIR": f"{tmp}/run", "XDG_CONFIG_HOME": f"{tmp}/config",
                   "XDG_DATA_HOME": f"{tmp}/data", "XDG_STATE_HOME": f"{tmp}/state", "XDG_CACHE_HOME": f"{tmp}/cache",
                   "BASE": f"{tmp}/state/contacts/base"}
            (home / "run").mkdir(mode=0o700)
            (home / "bin").mkdir()
            stub = home / "bin/vdirsyncer"
            stub.write_text(STUB)
            stub.chmod(0o755)
            (home / "config/contacts").mkdir(parents=True)
            (home / "config/contacts/accounts.conf").write_text(
                "[account my-work]\ntype = carddav\naddress = me@example.com\npassword-cmd = true\n"
                "url = https://dav.example.com/\n")
            base = home / "state/contacts/base/my_work"
            base.mkdir(parents=True)
            before = base / "before.vcf"
            before.write_text("before")
            old = time.time() - 60
            os.utime(before, (old, old))
            run = subprocess.run([str(CONTACTS), "sync"], env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertFalse(before.exists())
            self.assertTrue((base / "during.vcf").exists())


if __name__ == "__main__":
    sys.exit(unittest.main())
