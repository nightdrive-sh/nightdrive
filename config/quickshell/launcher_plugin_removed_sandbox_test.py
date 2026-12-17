#!/usr/bin/env python3
"""A plugin removed while the launcher was last on its level (#4579), in the sandbox only:

    nightdrive sandbox exec python3 nightdrive/config/quickshell/launcher_plugin_removed_sandbox_test.py

The launcher's rows stay on the level it was closed on. When that level's plugin went, its Levels file lost its context
before the list of plugin files was redone, and the rows called its items(): "items is not a function" in the log. Now
nothing is logged and the launcher opens at the root. Translate stands in for any plugin with a Levels file: its
installed test is a state file. It installs and removes a plugin, so it runs only inside the sandbox's container.
"""

import json
import os
import subprocess
import time
import unittest

IN_SANDBOX = os.path.exists("/run/.containerenv") and bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"))
MARK = os.path.expanduser("~/.local/state/nightdrive/translate")   # plugins/translate/plugin.conf's installed test
ENV = dict(os.environ, LANG="C.UTF-8")   # without it Qt's locale warning comes first on stdout


def run(*args):
    return subprocess.run(args, capture_output=True, text=True, timeout=60, env=ENV).stdout.strip()


def launcher(*args):
    return run("qs", "ipc", "call", "launcher", *args)


def rows():
    return json.loads(launcher("rows"))


def installed():
    run("nightdrive", "plugins", "installed")
    time.sleep(4)   # the bar reads the new list and loads or drops the plugin's files


def log_errors():
    return [line for line in run("qs", "log").splitlines() if "TypeError" in line or "invalid context" in line]


@unittest.skipUnless(IN_SANDBOX, "installs and removes a plugin: only in the sandbox (nightdrive sandbox exec)")
class PluginRemoved(unittest.TestCase):
    def tearDown(self):
        launcher("close")
        if os.path.exists(MARK):
            os.remove(MARK)
            installed()

    def test_level_of_a_removed_plugin(self):
        os.makedirs(os.path.dirname(MARK), exist_ok=True)
        open(MARK, "w").close()
        installed()
        launcher("openLevel", "translate")
        time.sleep(1)
        self.assertEqual(rows()["level"], "translate")
        launcher("close")
        before = len(log_errors())
        os.remove(MARK)
        installed()
        self.assertEqual(log_errors()[before:], [])
        launcher("toggle")
        time.sleep(1)
        self.assertEqual(rows()["level"], "root")


if __name__ == "__main__":
    unittest.main()
