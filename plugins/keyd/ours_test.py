#!/usr/bin/env python3
"""A keyd config of the user's own survives Nightdrive (#4806). /etc/keyd/default.conf being there said "the plugin is
installed": nightdrive update (config/system/sync, which install.sh runs too) copied ours over it and restarted keyd,
link.sh started our per-app mapper on it, and plugin.conf counted the plugin as installed, so bindings.lua dropped its
own ⌘⌫. Now plugins/keyd/ours tells ours by its first line, and these check
- ours tells our default.conf (and every first line it has had) from a foreign one and a missing one,
- sync --check lists a stale config of ours but not a foreign one (NIGHTDRIVE_KEYD_CONF points both at a temp file;
  --check runs no sudo and writes nothing),
- link.sh, plugin.conf's installed= and the installer ask ours, and the installer keeps a foreign one as .bak-<time>
  before it installs, and the user's own ~/.config/keyd/app.conf before it links ours."""
import os
import re
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
OURS = os.path.join(HERE, "ours")
SYNC = os.path.join(REPO, "config/system/sync")

# The first lines our default.conf has had (git log --follow, and config/keyd before the plugin folder)
OLD_FIRST_LINES = [
    "# keyd (/etc/keyd/default.conf, plugin keyd: install-keyd.sh): Mac-style text keys as real key presses, before Hyprland.",
    "# keyd (/etc/keyd/default.conf, the Mac Keyboard Shortcuts plugin: install.sh; nightdrive update copies it again when it",
]
FOREIGN = "# my own keyd setup\n[ids]\n*\n\n[main]\ncapslock = overload(control, esc)\n"


class OursTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.conf = os.path.join(self.dir.name, "default.conf")

    def tearDown(self):
        self.dir.cleanup()

    def write(self, text):
        with open(self.conf, "w") as f:
            f.write(text)

    def env(self):
        return dict(os.environ, NIGHTDRIVE_KEYD_CONF=self.conf)

    def ours(self):
        return subprocess.run([OURS], env=self.env(), capture_output=True, text=True).returncode == 0

    def test_tells_ours(self):
        self.write(open(os.path.join(HERE, "default.conf")).read())
        self.assertTrue(self.ours())
        for line in OLD_FIRST_LINES:
            self.write(line + "\n[ids]\n*\n")
            self.assertTrue(self.ours(), line)

    def test_foreign_and_missing_are_not_ours(self):
        self.write(FOREIGN)
        self.assertFalse(self.ours())
        self.write("")
        self.assertFalse(self.ours())
        os.remove(self.conf)
        r = subprocess.run([OURS], env=self.env(), capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(r.stderr, "")

    def sync_check(self):
        r = subprocess.run([SYNC, "--check"], env=self.env(), capture_output=True, text=True, stdin=subprocess.DEVNULL)
        return r.stdout.split()

    def test_sync_leaves_foreign_alone(self):
        self.write(FOREIGN)
        self.assertNotIn(self.conf, self.sync_check())

    def test_sync_updates_ours(self):
        self.write(OLD_FIRST_LINES[0] + "\n[ids]\n*\n")
        self.assertIn(self.conf, self.sync_check())
        self.write(open(os.path.join(HERE, "default.conf")).read())
        self.assertNotIn(self.conf, self.sync_check())

    def test_callers_ask_ours(self):
        link = open(os.path.join(REPO, "link.sh")).read()
        self.assertIn('if "$repo/plugins/keyd/ours"; then\n  link "$repo/plugins/keyd/app.conf"', link)
        self.assertNotIn("-f /etc/keyd/default.conf", link)
        conf = open(os.path.join(HERE, "plugin.conf")).read()
        self.assertRegex(conf, r"(?m)^installed=.*&& \./ours$")

    def test_installer_keeps_foreign(self):
        inst = open(os.path.join(HERE, "install.sh")).read()
        keep = inst.index('if [[ -e /etc/keyd/default.conf ]] && ! "$here/ours"; then')
        self.assertRegex(inst[keep:], r'^[^\n]*\n  bak=/etc/keyd/default\.conf\.bak-\$\(date \+%s\)\n'
                                      r'  sudo cp -a /etc/keyd/default\.conf "\$bak"\n')
        # keyd reads only *.conf in /etc/keyd: the copy mustn't be one
        self.assertFalse(re.search(r"bak=[^\n]*\.conf\n", inst))
        self.assertLess(keep, inst.index('sudo install -Dm644 "$here/default.conf" /etc/keyd/default.conf'))
        # The mapper's app.conf of the user's own goes aside before the link takes its place
        aside = inst.index("  mv ~/.config/keyd/app.conf ~/.config/keyd/app.conf.bak-")
        self.assertLess(aside, inst.index('ln -sfn "$here/app.conf" ~/.config/keyd/app.conf'))


if __name__ == "__main__":
    unittest.main()
