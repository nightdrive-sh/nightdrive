"""ssh and the viewer for `nightdrive connect` (#5057): the probe, and a session's tunnel, heartbeat and clean ending.

far.py goes to the other computer whole, base64 in the command line: the shell there (bash, zsh, fish) reads the line,
so the line is a fixed text, the base64 alphabet, and checked names only, never a quote of anything. The host comes
after `--`, so it never reads as an option.

The tunnel joins two Unix sockets, ours in XDG_RUNTIME_DIR/nightdrive/connect (0700; ssh makes the socket 0600 by its
StreamLocalBindMask) and wayvnc's there: no port listens anywhere, not on 127.0.0.1 either, where any user of this
computer could connect. TigerVNC's vncviewer takes the socket's path as its server.
"""
import base64
import collections
import os
import queue
import secrets
import shutil
import subprocess
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CONNECT_TIMEOUT = 10   # s for ssh to reach the computer
PROBE_TIMEOUT = 25     # s for the whole probe
READY_WAIT = 25        # s from ssh's start to wayvnc's READY
BEAT = 5               # s between heartbeats (far.py gives up after BEAT_TIMEOUT, 20)
ALIVE = ["-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=3"]   # ssh here notices a dead link in ~15 s
# Our own connection, never a ControlMaster's shared one: its end must be this session's end
OWN = ["-o", "BatchMode=yes", "-o", f"ConnectTimeout={CONNECT_TIMEOUT}", "-o", "ControlMaster=no",
       "-o", "ControlPath=none", "-T"]


class ConnectError(Exception):
    """Said to the user on one line: what failed and what to do."""


class Unreachable(ConnectError):
    """The computer didn't answer at all (off, asleep, away): wake may help."""


def far_command(*args):
    """The command line for ssh: far.py in base64 and its arguments (already checked: [A-Za-z0-9._-])."""
    with open(os.path.join(HERE, "far.py"), "rb") as f:
        code = base64.b64encode(f.read()).decode()
    boot = "import base64,sys;exec(base64.b64decode(sys.argv[1]))"
    return " ".join(["python3", "-Ic", f"'{boot}'", code, *args])


def ssh_error(host, stderr, code):
    """A failed ssh's stderr as one line for the user; Unreachable when the computer never answered."""
    err = stderr.strip().splitlines()
    last = err[-1] if err else f"exit {code}"
    low = stderr.lower()
    if "permission denied" in low or "host key verification failed" in low or "too many authentication" in low:
        return ConnectError(f"ssh didn't log in to {host}: run `ssh {host}` once by hand (a key, its fingerprint)")
    if "could not resolve" in low:
        return ConnectError(f"No computer called {host}: check the name (`nightdrive connect` lists yours)")
    if any(w in low for w in ("timed out", "no route", "connection refused", "unreachable", "network is down")):
        return Unreachable(f"{host} doesn't answer: it is off, asleep or offline ({last})")
    if code == 127 or "python3: command not found" in low or "no such file" in low and "python3" in low:
        return ConnectError(f"{host} has no python3: install it there (`sudo dnf install python3`)")
    return ConnectError(f"ssh {host} failed: {last}")


def probe(host):
    """far.py's probe there, as a dict (an error is raised, said for the user)."""
    import json
    cmd = ["ssh", *OWN, "--", host, far_command("probe")]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=PROBE_TIMEOUT, stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        raise ConnectError("ssh isn't installed here: sudo dnf install openssh-clients") from None
    except subprocess.TimeoutExpired:
        raise Unreachable(f"{host} doesn't answer: it is off, asleep or offline") from None
    if p.returncode != 0:
        raise ssh_error(host, p.stderr, p.returncode)
    try:
        return json.loads(p.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise ConnectError(f"{host} answered something else than expected: {p.stdout.strip()[:120]!r}") from None


def local_dir():
    base = os.environ.get("XDG_RUNTIME_DIR", "")
    if not base or not os.path.isdir(base):
        raise ConnectError("No runtime folder here (XDG_RUNTIME_DIR): run it in your desktop session")
    d = os.path.join(base, "nightdrive", "connect")
    os.makedirs(d, mode=0o700, exist_ok=True)
    os.chmod(d, 0o700)
    return d


def sweep(folder):
    """Sockets of an earlier run that was killed outright (its pid file names a process that is gone)."""
    for f in os.listdir(folder):
        if not f.endswith(".pid"):
            continue
        p = os.path.join(folder, f)
        try:
            with open(p) as fh:
                os.kill(int(fh.read().strip()), 0)
            continue
        except (OSError, ValueError):
            pass
        for ext in (".pid", ".sock"):
            try:
                os.remove(p[:-4] + ext)
            except OSError:
                pass


def viewer():
    """TigerVNC's vncviewer, or a ConnectError saying how to get it."""
    v = shutil.which("vncviewer")
    if not v:
        raise ConnectError("No VNC viewer here: sudo dnf install tigervnc (nightdrive update installs it too)")
    return v


class Session:
    """One look at a computer's screen: ssh with the tunnel and far.py's serve, then the viewer. end() undoes it all,
    whichever side went first, and is safe to call again."""

    def __init__(self, host, rundir, output, say, viewer=""):
        self.host, self.output, self.say, self.viewer = host, output, say, viewer
        self.id = secrets.token_hex(8)
        folder = local_dir()
        sweep(folder)
        self.local = os.path.join(folder, self.id + ".sock")
        self.pidfile = os.path.join(folder, self.id + ".pid")
        self.remote = f"{rundir}/nightdrive-connect/{self.id}.sock"
        self.ssh = self.view = None
        self.lines = queue.Queue()
        self.err = []
        self.done = threading.Event()

    def start(self):
        with open(self.pidfile, "w") as f:
            f.write(str(os.getpid()))
        cmd = ["ssh", *OWN, *ALIVE, "-o", "ExitOnForwardFailure=yes", "-o", "StreamLocalBindUnlink=yes",
               "-L", f"{self.local}:{self.remote}", "--", self.host, far_command("serve", self.id, self.output,
                                                                    *([self.viewer] if self.viewer else []))]
        # A session of its own: Ctrl+C in the terminal reaches us, and we end ssh in order (the heartbeat's EOF first)
        self.ssh = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    text=True, start_new_session=True)
        threading.Thread(target=self._read, args=(self.ssh.stdout, self.lines.put), daemon=True).start()
        threading.Thread(target=self._read, args=(self.ssh.stderr, self.err.append), daemon=True).start()
        threading.Thread(target=self._beat, daemon=True).start()
        end = time.monotonic() + READY_WAIT
        while True:
            try:
                line = self.lines.get(timeout=max(0.1, end - time.monotonic()))
            except queue.Empty:
                line = None
            if line == "WOKE":
                self.say(f"{self.host}'s screen was off: turned it on")
                continue
            if line == "READY":
                break
            if line and line.startswith("EXIT "):
                raise ConnectError(f"{self.host}: {line[5:]}")
            if line is None:   # stdout closed (ssh ending: its exit comes just after) or the wait ran out
                try:
                    code = self.ssh.wait(max(0.1, min(3, end - time.monotonic())))
                except subprocess.TimeoutExpired:
                    code = None
                if code is None and time.monotonic() < end:
                    continue
                time.sleep(0.2)   # stderr's last line
                if code is None:
                    raise ConnectError(f"{self.host} didn't start sharing its screen in {READY_WAIT} s")
                raise ssh_error(self.host, "\n".join(self.err), code)

    def _read(self, stream, put):
        for line in stream:
            put(line.rstrip("\n"))
        if put == self.lines.put:
            put(None)

    def _beat(self):
        while not self.done.wait(BEAT):
            try:
                self.ssh.stdin.write("\n")
                self.ssh.stdin.flush()
            except (OSError, ValueError):
                return

    def watch(self, args):
        """The viewer on the tunnel, until it closes or ssh ends. Returns the reason, for the user."""
        self.view = subprocess.Popen([viewer(), *args, self.local], stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        said = collections.deque(maxlen=5)   # the viewer's own last lines, read as they come (a full pipe stops it)
        threading.Thread(target=self._read, args=(self.view.stderr, said.append), daemon=True).start()
        while True:
            if self.view.poll() is not None:
                return self._why(self.view.returncode, said)
            if self.ssh.poll() is not None:
                return "lost"
            try:
                line = self.lines.get(timeout=0.3)
            except queue.Empty:
                continue
            if line and line.startswith("EXIT "):
                return line[5:]

    def _why(self, code, said):
        """The viewer's end: "closed" by the user, or what failed. ssh may refuse to carry it (the far sshd's
        AllowStreamLocalForwarding off): it says so only once the viewer's connection opens a channel."""
        time.sleep(0.2)
        if any("open failed" in e or "prohibited" in e for e in self.err):
            return f"FAIL {self.host}'s ssh won't forward its screen: AllowStreamLocalForwarding is off in its sshd_config"
        if code != 0:
            last = next((ln for ln in reversed(said) if ln.strip()), f"exit {code}")
            return f"FAIL the viewer stopped: {last.strip()[:200]}"
        return "closed"

    def end(self):
        self.done.set()
        if self.view and self.view.poll() is None:
            self.view.terminate()
            try:
                self.view.wait(3)
            except subprocess.TimeoutExpired:
                self.view.kill()
        if self.ssh and self.ssh.poll() is None:
            # EOF first: far.py stops wayvnc and removes its files at once, before ssh goes
            try:
                self.ssh.stdin.close()
            except OSError:
                pass
            try:
                self.ssh.wait(3)
            except subprocess.TimeoutExpired:
                self.ssh.terminate()
                try:
                    self.ssh.wait(3)
                except subprocess.TimeoutExpired:
                    self.ssh.kill()
        for p in (self.local, self.pidfile):
            try:
                os.remove(p)
            except OSError:
                pass
