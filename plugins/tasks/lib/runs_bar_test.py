#!/usr/bin/env python3
"""A run's account in the sessions bar (#3944, runs_bar.account_of): the one it was started on (runs.settings'
config), so the bar files a feature account's run under that account's Claude menu, not the default's. A fake
claude-accounts lists two; each case runs in a child with a throwaway home, as the modules read it on import."""

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class RunsBarAccount(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_", "CLAUDE"))}
        self.env.update(HOME=str(self.home), NIGHTDRIVE_TASKS_DIR=str(self.home / "tasks"),
                        XDG_STATE_HOME=str(self.home / "state"), XDG_CONFIG_HOME=str(self.home / "config"))
        accounts = self.home / "claude-accounts"
        listed = json.dumps([{"name": "default", "dir": str(self.home / ".claude"), "default": True},
                             {"name": "feature", "dir": str(self.home / ".claude-feature"), "default": False}])
        accounts.write_text(f"#!/bin/sh\necho '{listed}'\n")
        accounts.chmod(accounts.stat().st_mode | stat.S_IEXEC)
        self.env["NIGHTDRIVE_CLAUDE_ACCOUNTS"] = str(accounts)

    def tearDown(self):
        self.tmp.cleanup()

    def account_of(self, config):
        """runs_bar.account_of for a run whose settings keep config (None: no settings at all)"""
        code = f"""
import json, sys
sys.path.insert(0, {str(HERE)!r})
import runs, runs_bar
if {config!r} is not None:
    runs.remember("s1", dir="/x", config={config!r})
print(json.dumps(runs_bar.account_of("s1")))
"""
        p = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, env=self.env,
                           timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return tuple(json.loads(p.stdout))

    def test_feature_run_is_on_feature(self):
        self.assertEqual(self.account_of(str(self.home / ".claude-feature")), ("feature", False))

    def test_default_run_is_on_default(self):
        self.assertEqual(self.account_of(str(self.home / ".claude")), ("", True))

    def test_unknown_is_default(self):
        # Started before Tasks kept the config: the default's, as before
        self.assertEqual(self.account_of(None), ("", True))
        self.assertEqual(self.account_of(""), ("", True))

    def test_unlisted_dir_by_its_name(self):
        # A config dir no account lists goes by its folder's name, as claude-sessions names a window's
        self.assertEqual(self.account_of(str(self.home / ".claude-work")), ("work", False))


if __name__ == "__main__":
    unittest.main()
