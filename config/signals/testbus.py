"""A broker of the tests' own, in a throwaway runtime dir: broker_test.py and signals_perf_test.py share it.

Not a test itself (no _test in the name). The dir is made under /tmp, not the test's HOME: a Unix socket's path may be
at most 107 bytes, and a deep temp folder runs past it.
"""
import json, os, shutil, signal, socket, subprocess, sys, tempfile, time

STOP_S = 10      # the broker stops at once; this is a loaded machine's slack, not its usual time
HERE = os.path.dirname(os.path.abspath(__file__))
CLI = os.path.realpath(os.path.join(HERE, "../hypr/scripts/signals"))


class Bus:
    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="sig", dir="/tmp")
        self.dir = os.path.join(self.root, "nightdrive")
        # HOME too: the rules file is ~/.local/state/nightdrive/rules.json, and the runner starts as a plain child
        self.env = {**os.environ, "XDG_RUNTIME_DIR": self.root, "HOME": self.root, "NIGHTDRIVE_RULES_DIRECT": "1",
                    "NIGHTDRIVE_RULES_NOTIFY": "true"}
        self.proc = None

    def start(self):
        self.proc = subprocess.Popen([sys.executable, "-I", "-X", "faulthandler", os.path.join(HERE, "broker.py"), "--dir", self.dir],
                                     stderr=subprocess.PIPE, text=True, env=self.env)
        sock = os.path.join(self.dir, "signals.sock")
        for _ in range(200):
            if os.path.exists(sock) and os.path.exists(os.path.join(self.dir, "emit.sock")):
                return self
            time.sleep(0.01)
        raise RuntimeError("the broker didn't start: " + (self.proc.stderr.read() if self.proc.poll() else ""))

    def stop(self):
        """The broker's journal lines (stderr), once it has stopped. One that doesn't stop is killed, never left
        running: it holds the test's output, and check.py would wait for that until its timeout (#4046)."""
        err = ""
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                err = self.proc.communicate(timeout=STOP_S)[1]
            except subprocess.TimeoutExpired:
                # SIGABRT first: faulthandler (-X faulthandler) prints where it hung, then SIGKILL in any case
                self.proc.send_signal(signal.SIGABRT)
                try:
                    err = self.proc.communicate(timeout=STOP_S)[1]
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    err = self.proc.communicate(timeout=STOP_S)[1]
                shutil.rmtree(self.root, ignore_errors=True)
                raise RuntimeError(f"the broker didn't stop in {STOP_S} s of SIGTERM; killed it:\n{err}")
        shutil.rmtree(self.root, ignore_errors=True)
        return err

    def down(self, kill=False):
        """The broker gone and its dir kept, for a start() again in the same place: a restart (#3801). kill is a
        crash's SIGKILL, which saves nothing as it goes; its sockets stay behind, removed here so start() waits for
        the new ones rather than take the old ones for them."""
        if kill:
            self.proc.kill()
        else:
            self.proc.terminate()
        err = self.proc.communicate(timeout=STOP_S)[1]
        for name in ("signals.sock", "emit.sock"):
            try:
                os.unlink(os.path.join(self.dir, name))
            except FileNotFoundError:
                pass
        return err

    def stream(self):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.connect(os.path.join(self.dir, "signals.sock"))
        s.settimeout(2)
        return s, s.makefile("rwb")

    def send(self, f, cmd):
        f.write(json.dumps(cmd).encode() + b"\n")
        f.flush()

    def ask(self, cmd):
        s, f = self.stream()
        with s, f:
            self.send(f, cmd)
            return json.loads(f.readline())

    def watcher(self, patterns=None):
        """A stream that watches; the broker has taken the watch once this returns (a recent round trip after it)."""
        s, f = self.stream()
        self.send(f, {"op": "watch", "patterns": patterns or ["*"]})
        self.send(f, {"op": "nothing"})       # its error line comes back only after the watch is in place
        assert not json.loads(f.readline())["ok"]
        return s, f

    def datagram(self, msg):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        with s:
            s.sendto(json.dumps(msg).encode(), os.path.join(self.dir, "emit.sock"))

    def rules_file(self):
        return os.path.join(self.root, ".local/state/nightdrive/rules.json")

    def write_rules(self, rules):
        """Rules straight into the file, then a reload: what `rules add` does, without its checks."""
        os.makedirs(os.path.dirname(self.rules_file()), exist_ok=True)
        with open(self.rules_file(), "w") as f:
            json.dump({"rules": rules}, f)
        assert self.ask({"op": "reload"}) == {"ok": True}

    def cli(self, *args, **kw):
        return subprocess.run([CLI, *args], env=self.env, capture_output=True, text=True, timeout=10, **kw)
