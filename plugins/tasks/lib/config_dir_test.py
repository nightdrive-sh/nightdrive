#!/usr/bin/env python3
"""This computer's Tasks settings follow a tasks folder of its own (#3870): `.github/ci/check.py --test
plugins/tasks/lib/config_dir_test.py`. A test instance (NIGHTDRIVE_TASKS_DIR) had its projects' folders, PM
sessions and land modes in ~/.config, so its projects pointed at the real checkouts. Now such a folder gets its
settings beside it, NIGHTDRIVE_TASKS_CONFIG names them outright, and the user's own stay in ~/.config."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHOW = ("import json, store, work, landing, connectors; "
        "print(json.dumps([str(store.CONFIG), str(work.FOLDERS), str(landing.MODES), str(connectors.SETTINGS)]))")


class ConfigDir(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.base = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_"))}
        self.base.update(HOME=str(self.home), XDG_STATE_HOME=str(self.home / "state"))

    def tearDown(self):
        self.tmp.cleanup()

    def paths(self, **env):
        out = subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {str(HERE)!r}); {SHOW}"],
                             env={**self.base, **env}, capture_output=True, text=True, check=True).stdout
        return [Path(p) for p in json.loads(out)]

    def test_own_settings_in_config(self):
        config, folders, modes, connectors = self.paths()
        self.assertEqual(config, self.home / ".config/nightdrive/tasks")
        self.assertEqual(folders, config / "folders.json")
        self.assertEqual(modes.parent, config)
        self.assertEqual(connectors.parent, config)

    def test_xdg_config_home(self):
        self.assertEqual(self.paths(XDG_CONFIG_HOME=str(self.home / "cfg"))[0], self.home / "cfg/nightdrive/tasks")

    def test_a_tasks_folder_gets_its_own(self):
        data = self.home / "tasks-test"
        config, folders, *_ = self.paths(NIGHTDRIVE_TASKS_DIR=str(data))
        self.assertEqual(config, self.home / "tasks-test-config", "beside the folder, not inside (lists are folders)")
        self.assertEqual(folders.parent, config)

    def test_named_outright(self):
        config, *_ = self.paths(NIGHTDRIVE_TASKS_DIR=str(self.home / "t"), NIGHTDRIVE_TASKS_CONFIG=str(self.home / "c"))
        self.assertEqual(config, self.home / "c")


if __name__ == "__main__":
    unittest.main()
