"""The fixture of the tests of `nightdrive hub setup USER@HOST` (remote_test.py, sshlogin_test.py): a fake ssh on PATH that
runs each command in a second throwaway home (the other machine) with its own PATH: fake tailscale, systemctl, loginctl
and sudo there, and HUB_FROM's fake install-server.sh. The Hub in memory stands for the one tailscale serve would answer:
502 until the sudo'd serve has run.
"""
import json
import os
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devices  # noqa: E402
import testhub  # noqa: E402
from setup_test import FAKE_TAILSCALE, status  # noqa: E402

# ssh [-o X]… [-t] [-O exit] -- TARGET COMMAND: logs "TARGET [tty] COMMAND", runs COMMAND in the other home. Without
# the "--" it refuses, as a target could then be read as an option (#4349). FAKE_SSH_LOGIN: a script run first, as ssh's login (sshlogin_test.py)
FAKE_SSH = """#!/bin/sh
tty=""
while [ $# -gt 0 ]; do
    case "$1" in
        -o) shift 2 ;;
        -t) tty=" tty"; shift ;;
        -O) exit 0 ;;
        --) shift; break ;;
        *) echo "fake ssh: no -- before $1" >&2; exit 255 ;;
    esac
done
target="$1"; shift
printf '%s%s %s' "$target" "$tty" "$*" | /usr/bin/tr '\\n' ' ' >> "$FAKE_SSH_LOG"; echo >> "$FAKE_SSH_LOG"
[ -z "$FAKE_SSH_LOGIN" ] || "$FAKE_SSH_LOGIN" || exit 255
[ ! -e "$FAKE_SSH_DOWN" ] || { echo "ssh: connect to host $target port 22: Connection refused" >&2; exit 255; }
cd "$FAKE_REMOTE_HOME" || exit 255
exec /usr/bin/env -i HOME="$FAKE_REMOTE_HOME" PATH="$FAKE_REMOTE_PATH" FAKE_TS="$FAKE_REMOTE_TS" \\
    FAKE_MARK="$FAKE_MARK" FAKE_SERVING="$FAKE_SERVING" FAKE_SUDO_LOG="$FAKE_SUDO_LOG" \\
    FAKE_INSTALL_EXIT="${FAKE_INSTALL_EXIT:-0}" /bin/sh -c "$*"
"""

# Unlike setup_test's, it only notes its run: there, serve needs the sudo step
FAKE_INSTALL = """#!/bin/sh
echo "== fake install-server.sh $*"
echo "$*" >> "$FAKE_MARK"
exit "$FAKE_INSTALL_EXIT"
"""

FAKE_SUDO = """#!/bin/sh
echo "$*" >> "$FAKE_SUDO_LOG"
case "$*" in "tailscale serve"*) : > "$FAKE_SERVING" ;; esac
"""

FAKE_SYSTEMCTL = "#!/bin/sh\n[ \"$1 $2\" = '--user show-environment' ]\n"
FAKE_LOGINCTL = "#!/bin/sh\necho no\n"
# The login there is a user's, whoever runs the test: as root (CI's container) setup would refuse it (#4540)
FAKE_ID = "#!/bin/sh\ncase \"$1\" in -un) echo me ;; *) echo 1000 ;; esac\n"
TOOLS = ("sh", "bash", "uname", "tar", "mkdir", "rm", "mv", "cat")
REMOTE_DNS = "server.tail1234.ts.net."


def git_commit(path):
    """path made a git checkout with everything in it committed."""
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    for cmd in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "c"]):
        subprocess.run(["git", "-C", path] + cmd, check=True, env=env)


class RemoteCase(unittest.TestCase):
    def setUp(self):
        self.hub = testhub.TestHub()
        self.d = devices.Device("remote")
        h = self.d.home
        self.bin, self.rbin, self.rhome = (os.path.join(h, n) for n in ("bin", "rbin", "rhome"))
        for d in (self.bin, self.rbin, self.rhome):
            os.makedirs(d)
        self.checkout = os.path.join(h, "nightdrive-hub")
        os.makedirs(self.checkout)
        self.write(os.path.join(self.checkout, "install-server.sh"), FAKE_INSTALL)
        git_commit(self.checkout)
        # Not git's: left out of the copy (only `git ls-files` goes, #4349)
        self.write(os.path.join(self.checkout, ".env"), "SECRET=1\n", 0o600)
        # Here: ssh, tar, git and tailscale. There: the tools a shell needs, python3, and the fakes
        for t in ("tar", "git"):
            os.symlink(shutil.which(t), os.path.join(self.bin, t))
        self.write(os.path.join(self.bin, "ssh"), FAKE_SSH)
        self.write(os.path.join(self.bin, "tailscale"), FAKE_TAILSCALE)
        for t in TOOLS:
            os.symlink(shutil.which(t), os.path.join(self.rbin, t))
        os.symlink(sys.executable, os.path.join(self.rbin, "python3"))
        for name, text in (("tailscale", FAKE_TAILSCALE), ("sudo", FAKE_SUDO), ("systemctl", FAKE_SYSTEMCTL),
                           ("loginctl", FAKE_LOGINCTL), ("id", FAKE_ID)):
            self.write(os.path.join(self.rbin, name), text)
        p = lambda n: os.path.join(h, n)       # noqa: E731
        self.ts, self.rts = p("ts.json"), p("rts.json")
        self.serving = p("serving")
        handler, get = self.hub.handler, self.hub.handler.do_GET
        handler.do_GET = lambda hh: get(hh) if os.path.exists(self.serving) else hh.send(502)
        self.status_here(status())
        self.status_there(status(dns=REMOTE_DNS))
        self.d.env.update(PATH=self.bin, FAKE_TS=self.ts, FAKE_REMOTE_TS=self.rts, FAKE_REMOTE_HOME=self.rhome,
                          FAKE_REMOTE_PATH=self.rbin, FAKE_SSH_LOG=p("ssh.log"), FAKE_SSH_DOWN=p("down"),
                          FAKE_MARK=p("installed"), FAKE_SERVING=self.serving, FAKE_SUDO_LOG=p("sudo.log"),
                          HUB_FROM=self.checkout, NIGHTDRIVE_HUB_SETUP_URL=self.hub.url)

    def tearDown(self):
        self.d.close()
        self.hub.stop()

    def write(self, path, text, mode=0o755):
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, mode)

    def status_here(self, st):
        self.write(self.ts, json.dumps(st) + "\n", 0o644)

    def status_there(self, st):
        self.write(self.rts, json.dumps(st) + "\n", 0o644)

    def lines(self, name):
        try:
            with open(os.path.join(self.d.home, name)) as f:
                return f.read().splitlines()
        except FileNotFoundError:
            return []

    def setup(self, *args, answer="y\n", code=0):
        r = self.d.run("setup", *(args or ("me@server",)), ok=False, input=answer)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def assert_untouched(self):
        """Only the look: one ssh login and one session, nothing written there, nothing joined."""
        self.assertEqual([ln.split(" ", 1)[1] for ln in self.lines("ssh.log")], ["true", "sh -s"])
        self.assertEqual(os.listdir(self.rhome), [])
        self.assertEqual((self.lines("installed"), self.lines("sudo.log")), ([], []))
        self.assertFalse(self.d.status()["joined"])
