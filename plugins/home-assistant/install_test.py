#!/usr/bin/env python3
"""The installer since #4809: `.github/ci/check.py --test plugins/home-assistant/install_test.py`.
- With only plain http addresses off a home network (homeassistant.local and Enter at "your home network?", or an
  install away from home) none is tested here, and it still finishes: the webapp gets the last of them, the signals
  service is enabled and restarted (one running from an earlier install keeps its old address, token and code).
- A token whose user isn't an admin is said to leave the rules on devices out.
install.sh runs from a copy beside a stand-in bin/home-assistant, with curl, systemctl, qs, tailscale and the webapp
scripts as stand-ins in a throwaway home: nothing is installed and nothing is sent anywhere."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

# bin/home-assistant: `test` answers as given in $HA_TEST (exit 5: plain http off a home network), `home list` a
# network not answered for
HA = """#!/bin/bash
case $1 in
  test) cat >/dev/null; eval "$HA_TEST" ;;
  home) echo '{"current": {"name": "Cafe", "answer": null}, "networks": []}' ;;
esac
"""
LOG = 'echo "$(basename "$0") $*" >> "$HOME/log"\n'


def stub(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/bash\n" + body)
    path.chmod(0o755)


@unittest.skipUnless(shutil.which("jq"), "needs jq")
class Install(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        plugin = self.dir / "plugin"
        (plugin / "systemd").mkdir(parents=True)
        shutil.copy(HERE / "install.sh", plugin / "install.sh")
        stub(plugin / "bin/home-assistant", HA.removeprefix("#!/bin/bash\n"))
        self.home = self.dir / "home"
        stub(self.home / ".config/hypr/scripts/webapp-add", LOG)
        stub(self.home / ".config/fuzzel/sync-apps", "")
        tools = self.dir / "tools"
        stub(tools / "curl", "exit 7\n")            # nothing answers here
        stub(tools / "tailscale", "echo '{}'\n")
        stub(tools / "systemctl", LOG)
        stub(tools / "qs", "")
        self.env = {"PATH": f"{tools}:/usr/bin:/bin", "HOME": str(self.home),
                    "XDG_RUNTIME_DIR": str(self.dir / "run")}
        (self.dir / "run").mkdir()
        self.plugin = plugin

    def install(self, answers, test):
        r = subprocess.run(["bash", str(self.plugin / "install.sh")], input=answers, capture_output=True, text=True,
                           env={**self.env, "HA_TEST": test}, timeout=30)
        log = (self.home / "log").read_text() if (self.home / "log").exists() else ""
        return r, log

    def test_no_address_tested_here(self):
        # The local name, two Enters past Tailscale and Nabu Casa, Enter at "home network?", the token, Enter for the
        # webapp's address
        r, log = self.install("homeassistant.local:8123\n\n\n\nabc\n\n", "exit 5")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("bad array subscript", r.stderr)
        self.assertIn("webapp-add Home Assistant http://homeassistant.local:8123", log)
        self.assertIn('HA_URLS="http://homeassistant.local:8123"',
                      (self.home / ".config/nightdrive/home-assistant").read_text())
        svc = "nightdrive-home-assistant-signals.service"
        self.assertIn(f"systemctl --user restart {svc}", log)
        self.assertNotIn("--now", log)

    def test_a_token_that_isnt_an_admins(self):
        r, _ = self.install("https://x.ui.nabu.casa\n\n\nabc\n\n", "echo 'Home 2026.12 · not an admin'")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("isn't an admin", r.stdout)
        r, _ = self.install("https://x.ui.nabu.casa\n\n\nabc\n\n", "echo 'Home 2026.12'")
        self.assertNotIn("isn't an admin", r.stdout)


if __name__ == "__main__":
    unittest.main()
