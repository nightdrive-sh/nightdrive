#!/usr/bin/env python3
"""The kit's app.sh puts an app among the desktop's apps and takes it out (entry_add, entry_remove; #5775): run with
`.github/ci/check.py --test config/quickshell/kit/app_entry_test.py`."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

APP_SH = Path(__file__).resolve().parent / "app.sh"


class Entry(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "home"
        self.share = Path(tmp.name) / "plugin/share"
        self.share.mkdir(parents=True)
        (self.share / "disk-usage.svg").write_text("<svg/>")
        (self.share / "disk-usage.desktop").write_text(
            "[Desktop Entry]\nName=Disk Usage\nExec=disk-usage %u\n[Desktop Action New]\nExec=disk-usage new\n")
        self.synced = self.home / "synced"
        sync = self.home / ".config/fuzzel/sync-apps"
        sync.parent.mkdir(parents=True)
        sync.write_text('#!/bin/sh\necho x >> "$HOME/synced"\n')
        sync.chmod(0o755)
        self.entry = self.home / ".local/share/applications/nightdrive-disk-usage.desktop"
        self.icon = self.home / ".local/share/icons/hicolor/scalable/apps/nightdrive-disk-usage.svg"

    def run_(self, line, **env):
        return subprocess.run(["bash", "-c", f'set -u; APP_DIR=$1; . "$2"; {line}', "-", self.share.parent, APP_SH],
                              env={"HOME": str(self.home), "PATH": "/usr/bin:/bin", "NIGHTDRIVE_HOST": "desk", **env},
                              capture_output=True, text=True)

    def test_added_and_removed(self):
        r = self.run_("entry_add nightdrive-disk-usage")
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertEqual(r.stdout, f"Installed: {self.entry}\n")
        cmd = f"{self.home}/.local/bin/disk-usage"
        self.assertEqual([ln for ln in self.entry.read_text().splitlines() if ln.startswith("Exec=")],
                         [f"Exec={cmd} %u", f"Exec={cmd} new"])
        self.assertTrue(self.icon.exists())
        r = self.run_("entry_remove nightdrive-disk-usage")
        self.assertEqual((r.returncode, r.stderr, r.stdout), (0, "", ""))
        self.assertFalse(self.entry.exists() or self.icon.exists())
        self.assertEqual(self.synced.read_text(), "x\nx\n")   # the launcher's list told both times

    def listed(self):
        """sync's list of programs"""
        try:
            return json.loads((self.home / ".config/nightdrive/settings/programs.json").read_text())
        except FileNotFoundError:
            return {}

    def test_kept_on_syncs_list(self):
        self.run_("entry_add nightdrive-disk-usage")
        self.assertEqual(self.listed(), {}, "no plugin (Settings)")
        self.run_("entry_remove nightdrive-disk-usage")
        (self.share.parent / "plugin.conf").write_text("name=Disk Usage\n")
        # install.sh's and update's, and `plugins install`, which puts it there itself once its installer succeeded
        for env in ({"NIGHTDRIVE_INSTALL": "1"}, {"NIGHTDRIVE_INSTALLING": "plugin"}):
            self.run_("entry_add nightdrive-disk-usage", **env)
            self.assertEqual(self.listed(), {}, env)
            self.run_("entry_remove nightdrive-disk-usage")
        r = self.run_("entry_add nightdrive-disk-usage", NIGHTDRIVE_INSTALLING="other")
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, f"Installed: {self.entry}\n", ""))
        self.assertEqual(self.listed(), {"plugin:plugin": {}})
        r = self.run_("entry_remove nightdrive-disk-usage")
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
        self.assertEqual(self.listed(), {"removed:plugin:plugin": {}})   # the mark other machines say it by

    def test_nothing_new_changes_no_list(self):
        self.run_("entry_add nightdrive-disk-usage")
        (self.share.parent / "plugin.conf").write_text("name=Disk Usage\n")
        self.run_("entry_add nightdrive-disk-usage")         # nightmail enable once more: installed already
        self.assertEqual(self.listed(), {})
        self.entry.unlink()
        settings = self.home / ".config/nightdrive/settings"
        settings.mkdir(parents=True, exist_ok=True)
        (settings / "programs.json").write_text('{"plugin:plugin": {}}')
        self.run_("entry_remove nightdrive-disk-usage")      # not here: another machine's stays on the list
        self.assertEqual(self.listed(), {"plugin:plugin": {}})


if __name__ == "__main__":
    unittest.main()
