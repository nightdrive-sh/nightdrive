#!/usr/bin/env python3
"""A port of another computer's localhost, brought here for the browser (#4644, remote_address.py):
open_port(HOST, PORT) gives the port here, and `remote_forward.py HOST PORT` is the process that keeps it.

It listens on this computer's 127.0.0.1 and ::1 only, and passes each connection to a private Unix socket that
`ssh -N -L SOCKET:localhost:PORT HOST` keeps. The port is this process's, not ssh's, so that:
- **A port taken here**: the same number as on the host when both addresses have it free (a page's own
  http://localhost:PORT then works), else any free one. Nobody else can take it while ssh connects again, so the
  browser never gets another program's page there. Both addresses, as a browser may try ::1 first, where a dev server
  of this computer could be.
- **Sleep, a dropped link**: ssh is ended after a sleep, and started by the next connection: a reload is enough.
- **Its end**: an hour (IDLE) with no connection that got an answer; a page that keeps one open (live reload) keeps it.
  Not with the turn or the session: the user looks at the page after Claude has finished. It is a unit of its own
  (nightdrive-forward-…), as the mirror's ends with the run; `systemctl --user stop 'nightdrive-forward-*'` ends all.

One process per host and port (ID.lock). Asked over ID.ctl, it checks that the server there answers and says the port
here or what is wrong; one whose first check fails ends, so nothing is left listening.
"""

import errno
import fcntl
import hashlib
import json
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import remote
import runs

IDLE = float(os.environ.get("NIGHTDRIVE_FORWARD_IDLE") or 3600)     # s; a test waits less
CONNECT = 18        # s for ssh to log in: above its ConnectTimeout (remote.SSH_OPTS)
PROBE = 1.5         # s: ssh closes a connection the host refused within a round trip; a web server waits for a request
ANSWER = 22         # s open_port waits for the check: with the wait for a pause in typing, within open_address's 60
RETRY = 3           # s between logins after one that failed: a page that polls mustn't start one a second
TICK = 1            # s
SLEPT = 5           # s the clock that counts sleep may get ahead before ssh is taken for dead
# Never a shared connection (ControlMaster): the forward would be the master's, and stay or go with it. A forward of
# the user's own config that is taken already isn't ours to fail for
SSH_OPTS = ("-o", "ControlMaster=no", "-o", "ControlPath=none", "-o", "ExitOnForwardFailure=no",
            "-o", "StreamLocalBindUnlink=yes", "-o", "ForwardAgent=no", "-o", "ForwardX11=no")


def files(host, port):
    run = os.environ.get("XDG_RUNTIME_DIR")
    if not run:
        raise ValueError("There is no desktop session on the user's computer to open it in.")
    folder = Path(run) / "nightdrive/forwards"
    folder.mkdir(parents=True, exist_ok=True)
    folder.chmod(0o700)
    name = hashlib.sha256(f"{host} {port}".encode()).hexdigest()[:12]
    return {k: folder / f"{name}.{k}" for k in ("lock", "ctl", "ssh")}


# Asking

def ask(path):
    """The keeper's answer, None when there is none (or it just ended)"""
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(ANSWER)
        try:
            s.connect(str(path))
            return json.loads(s.makefile().readline())
        except TimeoutError:
            return {"error": "The connection took too long: try again."}
        except (OSError, ValueError):
            return None


def open_port(host, port):
    """The port here that is host's localhost:port, its keeper started when there is none; ValueError"""
    ctl = files(host, port)["ctl"]
    got = ask(ctl)
    end = time.monotonic() + 6
    while got is None and time.monotonic() < end:
        start(host, port)       # again each time: one that is just ending still has the lock and the unit's name
        tries = 8
        while got is None and tries:
            time.sleep(0.1)
            got, tries = ask(ctl), tries - 1
    if got is None:
        raise ValueError(f"The forward to {host} didn't start.")
    if got.get("error"):
        raise ValueError(got["error"])
    return got["port"]


def start(host, port):
    argv = [sys.executable, str(Path(__file__).resolve()), host, str(port)]
    if runs.systemd_here():
        env = {k: os.environ[k] for k in remote.MIRROR_ENV if k in os.environ}
        unit = files(host, port)["ctl"].stem
        # Nothing else when it fails: a plain process here would be the mirror's unit's, and end with it
        subprocess.run(["systemd-run", "--user", "--quiet", "--collect", f"--unit=nightdrive-forward-{unit}",
                        f"--description=Nightdrive Tasks: localhost:{port} on {host}",
                        *[f"--setenv={k}={v}" for k, v in env.items()], *argv],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        return
    subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


# Keeping

def listen(port):
    """The sockets listening on port of this computer's 127.0.0.1 and ::1 (one that has no IPv6: the first alone), on
    a free port when that one is taken on either, or is only root's"""
    for want in [port, *[0] * 20]:
        four = socket.socket(socket.AF_INET)
        four.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        six = None
        try:
            four.bind(("127.0.0.1", want))
            four.listen(64)
            got = four.getsockname()[1]
            try:
                six = socket.socket(socket.AF_INET6)
                six.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                six.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
                six.bind(("::1", got))
                six.listen(64)
            except OSError as e:
                if six:
                    six.close()
                if e.errno in (errno.EADDRINUSE, errno.EACCES):
                    raise
                six = None
            return got, [s for s in (four, six) if s]
        except OSError:
            four.close()
    raise ValueError("No free port on the user's computer.")


def slept():
    """Seconds this computer has slept since it started"""
    return time.clock_gettime(time.CLOCK_BOOTTIME) - time.clock_gettime(time.CLOCK_MONOTONIC)


class Keeper:
    def __init__(self, host, port):
        self.host, self.port = host, port
        self.f = files(host, port)
        self.ssh, self.said = None, []          # the ssh that runs, and the last lines it wrote
        self.connecting = threading.Lock()
        self.failed = (0.0, "")                 # when the last login failed, and why
        self.used = time.monotonic()
        self.live = 0                           # connections open now that got an answer
        self.counting = threading.Lock()
        self.opening = threading.Lock()
        self.here = 0                           # the port here, once it is open
        self.done = threading.Event()

    def hear(self, p):
        for line in p.stderr:
            self.said = (self.said + [line.decode("utf-8", "replace").strip()])[-5:]

    def upstream(self, again=False):
        """A connection to the host's port, ssh started first when it isn't there; ValueError. again: also right
        after one that failed"""
        with self.connecting:
            if self.ssh is None or self.ssh.poll() is not None:
                at, why = self.failed
                if not again and why and time.monotonic() - at < RETRY:
                    raise ValueError(why)
                try:
                    self.login()
                except ValueError as e:
                    self.failed = (time.monotonic(), str(e))
                    raise
            return self.dial()

    def dial(self):
        for left in (3, 2, 1, 0):
            s = socket.socket(socket.AF_UNIX)
            try:
                s.connect(str(self.f["ssh"]))
                return s
            except OSError as e:
                s.close()
                if not left:
                    raise ValueError(f"The ssh connection to {self.host} is down: {e.strerror}") from None
            time.sleep(0.05)                    # there, but ssh doesn't listen on it yet

    def login(self):
        self.f["ssh"].unlink(missing_ok=True)
        self.said = []
        p = self.ssh = subprocess.Popen(
            [*remote.SSH, *remote.SSH_OPTS, *SSH_OPTS, "-N", "-T", "-L", f"{self.f['ssh']}:localhost:{self.port}",
             "--", self.host],      # -- : a host is never an option (#4709)
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        hearing = threading.Thread(target=self.hear, args=(p,), daemon=True)
        hearing.start()
        end = time.monotonic() + CONNECT
        while p.poll() is None and time.monotonic() < end:
            if self.f["ssh"].exists():          # ssh listens only once it has logged in
                return
            time.sleep(0.05)
        self.hang_up()
        hearing.join(1)
        raise ValueError(f"Couldn't reach {self.host} over ssh: {self.said[-1] if self.said else 'no answer'}")

    def hang_up(self):
        if self.ssh and self.ssh.poll() is None:
            self.ssh.terminate()
            try:
                self.ssh.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.ssh.kill()
                self.ssh.wait()

    def check(self):
        """ValueError unless a server answers there: a connection the host refuses is closed at once"""
        with self.upstream(again=True) as s:
            s.settimeout(PROBE)
            try:
                if s.recv(1):
                    return
            except TimeoutError:
                return
            except OSError:
                pass
        time.sleep(0.1)                         # ssh's reason, by its own way
        if any("prohibited" in line for line in self.said):
            raise ValueError(f"{self.host}'s ssh server doesn't allow forwarding (AllowTcpForwarding in its "
                             "sshd_config), so its localhost can't be opened on the user's computer.")
        raise ValueError(f"Nothing answers on localhost:{self.port} on {self.host}. Start the server there first, in "
                         "the background so that it stays, and call this again.")

    # The browser's connections

    def count(self, n):
        with self.counting:
            self.live += n
            self.used = time.monotonic()

    def serve(self, conn):
        try:
            up = self.upstream()
        except ValueError:
            conn.close()
            return
        answered = []

        def pump(a, b, first=None):
            try:
                while data := a.recv(65536):
                    if first and not answered:
                        answered.append(True)
                        first()
                    b.sendall(data)
                b.shutdown(socket.SHUT_WR)
            except OSError:                     # one side is gone: so is the other
                for s in (a, b):
                    try:
                        s.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
        other = threading.Thread(target=pump, args=(conn, up), daemon=True)
        other.start()
        pump(up, conn, lambda: self.count(1))
        other.join()
        if answered:
            self.count(-1)
        conn.close()
        up.close()

    def accept(self, sock, do):
        while True:
            try:
                conn, _ = sock.accept()
            except OSError:
                if self.done.is_set():
                    return
                time.sleep(TICK)                # out of files for a moment
                continue
            threading.Thread(target=do, args=(conn,), daemon=True).start()

    def open(self):
        """The port here, listened on from the first time the server there has answered: before that, a host that is
        this same computer would be reached at our own port, and each connection would make the next"""
        with self.opening:
            if not self.here:
                self.here, socks = listen(self.port)
                for s in socks:
                    threading.Thread(target=self.accept, args=(s, self.serve), daemon=True).start()
        self.count(0)
        return self.here

    def answer(self, conn):
        try:
            self.check()
            said = {"port": self.open()}
        except ValueError as e:
            said = {"error": str(e)}
        try:
            conn.sendall((json.dumps(said) + "\n").encode())
        except OSError:
            pass
        conn.close()
        if not self.here:
            self.done.set()

    def run(self):
        self.f["ctl"].unlink(missing_ok=True)
        ctl = socket.socket(socket.AF_UNIX)
        ctl.bind(str(self.f["ctl"]))
        ctl.listen(8)
        threading.Thread(target=self.accept, args=(ctl, self.answer), daemon=True).start()
        asleep = slept()
        try:
            while not self.done.wait(min(TICK, IDLE)):
                if slept() - asleep > SLEPT:
                    asleep = slept()
                    self.hang_up()
                if not self.live and time.monotonic() - self.used > IDLE:
                    return
        finally:
            self.done.set()
            self.f["ctl"].unlink(missing_ok=True)
            self.hang_up()
            self.f["ssh"].unlink(missing_ok=True)


def main(host, port):
    import signal
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))       # systemctl stop: ssh ended with it
    k = Keeper(host, int(port))
    with open(k.f["lock"], "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return              # another keeps it
        k.run()


if __name__ == "__main__":
    main(*sys.argv[1:3])
