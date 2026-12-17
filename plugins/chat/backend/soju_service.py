"""Chat's soju on this computer (#5149): unmodified, as the user's own service, its data in Chat's folder.

The folder (~/.local/share/nightdrive/chat/soju, 0700) holds soju's config, its database (the history, the networks,
the read markers), its sockets and the account Chat logs in with (`account`, 0600: soju listens only on a Unix socket
in this folder, so the password guards nothing the folder's mode doesn't). soju runs as a transient user unit
(systemd-run), so it stays on the networks when the window closes and a message that comes meanwhile is kept; without
systemd it is started in a session of its own. Nothing starts it at login yet: opening Chat does.
"""

import os
import secrets
import shutil
import signal
import socket
import subprocess
import time

UNIT = "nightdrive-chat-soju"
CACHE_BIN = os.path.expanduser("~/.cache/nightdrive/chat/bin")
USER = "me"          # soju's user: one person per soju (the Hub's will have its own)


def find(name):
    """soju and sojuctl: $CHAT_BIN, then build-poc.sh's folder, then PATH."""
    for d in (os.environ.get("CHAT_BIN", ""), CACHE_BIN):
        p = os.path.join(d, name)
        if d and os.access(p, os.X_OK):
            return p
    return shutil.which(name)


class Soju:
    def __init__(self, home, listen=()):
        self.listen = listen    # more listeners (the Hub's: a loopback port behind tailscale serve, ../hub/service.py)
        self.dir = os.path.join(home, "soju")
        self.conf = os.path.join(self.dir, "config")
        self.sock = os.path.join(self.dir, "irc.sock")
        self.admin = os.path.join(self.dir, "admin.sock")
        self.account = os.path.join(self.dir, "account")
        self.addr = "unix:" + self.sock
        self.proc = None        # the soju started here without systemd (tests stop it)

    def missing(self):
        """Why soju can't run here ('' when it can)."""
        lost = [n for n in ("soju", "sojuctl") if not find(n)]
        return f"no {' and '.join(lost)}: install Chat again (Launcher › System › Install, or plugins/chat/install.sh) to build it" if lost else ""

    def answering(self, path=None):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            s.connect(path or self.sock)
            return True
        except OSError:
            return False
        finally:
            s.close()

    def ensure(self):
        """soju running and Chat's account in it; returns (user, password)."""
        os.makedirs(self.dir, mode=0o700, exist_ok=True)
        os.chmod(self.dir, 0o700)
        if not self.answering():
            self._write_config()
            self._start()
            self._wait(lambda: self.answering() and self.answering(self.admin), "soju")
        if not os.path.exists(self.account):
            # Written aside first: a chatd stopped halfway leaves no account without its password. One whose file
            # was lost (the user is in soju.db already) gets a new password instead of failing for ever
            password = secrets.token_urlsafe(24)
            tmp = self.account + ".new"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(f"{USER}\n{password}\n")
            ctl = [find("sojuctl"), "-config", self.conf, "user"]
            r = subprocess.run(ctl + ["create", "-username", USER, "-password", password], capture_output=True, timeout=20)
            if r.returncode != 0:
                subprocess.run(ctl + ["update", USER, "-password", password], check=True, capture_output=True, timeout=20)
            os.replace(tmp, self.account)
        with open(self.account) as f:
            user, password = f.read().split("\n")[:2]
        return user, password

    def _write_config(self):
        with open(self.conf, "w") as f:
            f.write(f"listen unix://{self.sock}\n"
                    f"listen unix+admin://{self.admin}\n"
                    + "".join(f"listen {x}\n" for x in self.listen) +
                    "hostname localhost\n"
                    f"db sqlite3 {self.dir}/soju.db\n"
                    "message-store db\n")
        for p in (self.sock, self.admin):         # a socket left by a soju that died
            if os.path.exists(p):
                os.unlink(p)

    def _start(self):
        cmd = [find("soju"), "-config", self.conf]
        if shutil.which("systemd-run") and os.environ.get("XDG_RUNTIME_DIR"):
            # A unit of the user's own: it outlives the window and shows in `systemctl --user status`. One left
            # stuck (its socket not answering) is stopped first, or the name would be taken
            subprocess.run(["systemctl", "--user", "stop", UNIT], capture_output=True, timeout=20)
            r = subprocess.run(["systemd-run", "--user", "--quiet", "--collect", "--unit", UNIT,
                                "-p", "Description=Chat's IRC bouncer (soju)", *cmd],
                               capture_output=True, text=True, timeout=20)
            if r.returncode == 0:
                return
        log = open(os.path.join(self.dir, "log"), "a")
        self.proc = subprocess.Popen(cmd, cwd=self.dir, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                         start_new_session=True)
        with open(os.path.join(self.dir, "pid"), "w") as f:
            f.write(f"{self.proc.pid}\n")

    def stop(self):
        """soju stopped, as the unit or as the process started without systemd (its pid kept, and checked to be this
        folder's soju before it is stopped: a pid is reused)."""
        if shutil.which("systemctl") and os.environ.get("XDG_RUNTIME_DIR"):
            subprocess.run(["systemctl", "--user", "stop", UNIT], capture_output=True, timeout=20)
        try:
            with open(os.path.join(self.dir, "pid")) as f:
                pid = int(f.read().strip())
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                ours = self.conf.encode() in f.read().split(b"\0")
        except (OSError, ValueError):
            ours = False
        if ours:
            os.kill(pid, signal.SIGTERM)
            self._wait(lambda: not os.path.exists(f"/proc/{pid}") or _zombie(pid), "soju's stop", 10)
        if self.proc:
            self.proc.wait(5)

    @staticmethod
    def _wait(cond, what, timeout=20):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if cond():
                return
            time.sleep(0.1)
        raise RuntimeError(f"{what} didn't start")


def _zombie(pid):
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[0] == "Z"
    except OSError:
        return True
