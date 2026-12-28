#!/usr/bin/env python3
"""A plugin's failed install in sync's summary: the installer's own words when it left them in
$NIGHTDRIVE_INSTALL_WHY (#6181), else its exit code. `nightdrive` is a stand-in."""
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ndsync_system  # noqa: E402


class PluginInstall(unittest.TestCase):
    def install(self, body):
        with tempfile.TemporaryDirectory() as d:
            tool = os.path.join(d, "nightdrive")
            with open(tool, "w") as f:
                f.write("#!/bin/bash\n" + body)
            os.chmod(tool, 0o755)
            system = ndsync_system.System.__new__(ndsync_system.System)
            entry = types.SimpleNamespace(id="lan-mouse", value={})
            with mock.patch.object(ndsync_system, "NIGHTDRIVE", tool), \
                    mock.patch.object(ndsync_system.System, "plugins", lambda self: {"lan-mouse": {}}):
                return system._plugin(entry)

    def test_its_own_words(self):
        self.assertEqual(self.install('echo "Lan Mouse not installed: gone" > "$NIGHTDRIVE_INSTALL_WHY"; exit 1\n'),
                         "Lan Mouse not installed: gone")

    def test_only_a_code(self):
        self.assertEqual(self.install("exit 22\n"), "its installer failed (exit 22)")

    def test_installed(self):
        self.assertIsNone(self.install('echo a warning > "$NIGHTDRIVE_INSTALL_WHY"\n'))


class Bundled(unittest.TestCase):
    def test_an_app_that_comes_only_when_picked(self):
        root = os.path.join(ndsync_system.ROOT, "plugins")
        rows = "".join("\t".join([i, i, "", "", "off", "", "1", group, os.path.join(root, i), "0", source]) + "\n"
                       for i, group, source in (("forge", "app", "repo"), ("mail", "app", "repo"),
                                                ("keyd", "plugin", "repo"), ("ext", "app", "external")))
        with mock.patch.object(ndsync_system, "_run", lambda *a, **k: (0, rows)):
            got = ndsync_system.System().plugins()
        self.assertEqual({i: p["bundled"] for i, p in got.items()}, {"forge": False, "mail": True, "keyd": False,
                                                                   "ext": False})


if __name__ == "__main__":
    unittest.main()
