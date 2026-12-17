"""`nightdrive hub setup … ask on|off` (install.py) against a fake machine: a throwaway home whose PATH has a fake sudo,
systemctl, systemd-creds and tailscale that only log. The steps' own shell runs for real there, so the token's file
is seen to go, and neither the log nor the unit holds the token.

    .github/ci/check.py --test config/hub/ask/install_test.py
"""
import faulthandler
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import install  # noqa: E402

TOKEN = "sk-ant-oat01-" + "x" * 40
STATUS = {"BackendState": "Running", "Self": {"DNSName": "hub.tail1.ts.net.", "UserID": 1, "Tags": None},
          "User": {"1": {"LoginName": "owner@example.com"}}, "CurrentTailnet": {"MagicDNSEnabled": True},
          "CertDomains": ["hub.tail1.ts.net"]}

# Seconds for one command on the fake machine, and for a whole test: both well under CI's 120 for the file, so a hang
# names its command, or the line that waits, instead of only the test (#4555)
COMMAND_LIMIT = 30
TEST_LIMIT = 90

LOGGER = """#!/bin/sh
echo "%s $*" >> "$FAKE_LOG"
%s
"""


class FakeMachine:
    """remote.Ssh's calls, run with sh in the fake home."""
    target = "jari@hub"

    def __init__(self, home, path, log):
        self.home, self.path, self.log = home, path, log
        self.commands = []

    def env(self):
        return {"HOME": str(self.home), "PATH": self.path, "FAKE_LOG": str(self.log),
                "XDG_RUNTIME_DIR": str(self.home / "run")}

    def run(self, command, input=None, tty=False):
        self.commands.append(command)
        if command == "sh -s" and "tailscale status" in (input or ""):
            facts = "os=Linux\nuid=1000\nuser=jari\nsystemd=yes\npython=/usr/bin/python3\ntar=yes\ntailscale=yes\n"
            return 0, facts + "---\n" + json.dumps(STATUS), ""
        r = subprocess.run(["sh", "-c", command] if command != "sh -s" else ["sh", "-s"], input=input,
                           capture_output=True, text=True, cwd=str(self.home), env=self.env(),
                           timeout=COMMAND_LIMIT)
        return r.returncode, r.stdout, r.stderr

    def cmd(self, command, tty=False):
        env = ["%s=%s" % kv for kv in self.env().items()]
        return ["timeout", "-v", str(COMMAND_LIMIT), "env", "-i"] + env + ["sh", "-c", command]

    def close(self):
        pass


class InstallTest(unittest.TestCase):
    def setUp(self):
        faulthandler.dump_traceback_later(TEST_LIMIT, exit=True)
        self.addCleanup(faulthandler.cancel_dump_traceback_later)
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.home = root / "there"
        (self.home / ".local/bin").mkdir(parents=True)
        (self.home / "run").mkdir(mode=0o700)
        claude = self.home / ".local/bin/claude"
        claude.write_text("#!/bin/sh\n")
        claude.chmod(0o755)
        bin_ = root / "bin"
        bin_.mkdir()
        fakes = {"sudo": 'exec "$@"', "systemctl": '[ "$1" = --version ] && echo "systemd 252 (252-46.el9)"; true',
                 "systemd-creds": "true", "tailscale": "true", "install": "true"}
        for name, body in fakes.items():
            (bin_ / name).write_text(LOGGER % (name, body))
            (bin_ / name).chmod(0o755)
        self.log = root / "log"
        self.log.touch()
        self.machine = FakeMachine(self.home, "%s:/usr/bin:/bin" % bin_, self.log)
        conf = root / "conf"
        (conf / "nightdrive").mkdir(parents=True)
        (conf / "nightdrive/hub.json").write_text(json.dumps({"url": "https://hub.tail1.ts.net:8470", "server": "s"}))
        self.conf = conf
        self.saved = {k: os.environ.get(k) for k in ("XDG_CONFIG_HOME", "XDG_STATE_HOME")}
        os.environ["XDG_CONFIG_HOME"] = str(conf)
        os.environ["XDG_STATE_HOME"] = str(root / "state")
        self.patch = {"new_token": lambda: TOKEN, "wait": lambda url: True}
        self.old = {k: getattr(install, k) for k in self.patch}
        for k, v in self.patch.items():
            setattr(install, k, v)
        self.login = install.remote.local_login
        install.remote.local_login = lambda: "owner@example.com"
        self.confirm = install.remote.confirm
        install.remote.confirm = lambda q: True

    def tearDown(self):
        for k, v in self.old.items():
            setattr(install, k, v)
        install.remote.local_login = self.login
        install.remote.confirm = self.confirm
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    @unittest.skipUnless(shutil.which("git") and shutil.which("tar"), "needs git and tar")
    def test_on_then_off(self):
        self.assertEqual(install.on("jari@hub", ssh=self.machine), 0)
        base = self.home / install.BASE
        self.assertTrue((base / "src/config/hub/ask/server.py").is_file(), "the code is copied")
        self.assertTrue((base / "token-set").is_file())
        self.assertEqual(list((self.home / "run").iterdir()), [], "the token's file is gone")
        log = self.log.read_text()
        self.assertNotIn(TOKEN, log)
        self.assertIn("systemd-creds encrypt --name=claude-token", log)
        self.assertIn("systemctl enable nightdrive-hub-ask.service", log)
        self.assertIn("tailscale serve --bg --https=8471 unix:/run/nightdrive-hub-ask/ask.sock", log)
        unit = (base / "nightdrive-hub-ask.service").read_text()
        self.assertNotIn(TOKEN, unit)
        self.assertIn("User=jari", unit)
        self.assertIn("--owner owner@example.com", unit)
        self.assertIn("--hub https://hub.tail1.ts.net:8470 --hub-id s", unit)
        self.assertIn("LoadCredentialEncrypted=claude-token:" + install.CRED, unit)
        self.assertIn("ProtectHome=tmpfs", unit)

        # Again: the code and unit renewed, the token kept
        self.log.write_text("")
        install.new_token = lambda: self.fail("a token was asked again")
        self.assertEqual(install.on("jari@hub", ssh=self.machine), 0)
        self.assertNotIn("systemd-creds encrypt", self.log.read_text())

        self.assertEqual(install.off("jari@hub", ssh=self.machine), 0)
        log = self.log.read_text()
        self.assertIn("systemctl disable --now nightdrive-hub-ask.service", log)
        self.assertIn("tailscale serve --https=8471 off", log)
        self.assertFalse(base.exists())

    def test_fixes_before_anything(self):
        (self.home / ".local/bin/claude").unlink()
        self.assertEqual(install.on("jari@hub", ssh=self.machine), 1)
        self.assertFalse((self.home / install.BASE).exists())
        self.assertEqual(self.log.read_text().count("sudo"), 0)

    def test_only_a_hub_this_computer_syncs_with(self):
        # The service takes the Hub by the id this computer has: none yet, or one whose sync stopped on another Hub
        # answering there (hub_changed), isn't one the person has confirmed (#4679)
        hub = self.conf / "nightdrive/hub.json"
        hub.write_text(json.dumps({"url": "https://hub.tail1.ts.net:8470", "server": None}))
        self.assertEqual(install.on("jari@hub", ssh=self.machine), 1)
        hub.write_text(json.dumps({"url": "https://hub.tail1.ts.net:8470", "server": "s"}))
        install.settings.status_file().parent.mkdir(parents=True, exist_ok=True)
        install.settings.write_json(install.settings.status_file(), {"state": "hub_changed", "new_server": "t"})
        self.assertEqual(install.on("jari@hub", ssh=self.machine), 1)
        self.assertEqual(self.machine.commands, [])
        self.assertEqual(self.log.read_text().count("sudo"), 0)

    def test_unit_verifies(self):
        if not shutil.which("systemd-analyze"):
            self.skipTest("no systemd-analyze")
        path = Path(self.tmp.name) / "nightdrive-hub-ask.service"
        path.write_text(install.unit("root", "/root", sys.executable, "https://h:8470", "s", "o@example.com", 30))
        r = subprocess.run(["systemd-analyze", "verify", str(path)], capture_output=True, text=True)
        # Only the unit's own syntax: paths and the credential don't exist on this machine
        bad = [ln for ln in r.stderr.splitlines() if "Unknown key" in ln or "Invalid" in ln or "Failed to parse" in ln]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
