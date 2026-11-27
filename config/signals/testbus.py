"""A broker of the tests' own, in a throwaway runtime dir: broker_test.py and signals_perf_test.py share it.

Not a test itself (no _test in the name). The dir is made under /tmp, not the test's HOME: a Unix socket's path may be
at most 107 bytes, and a deep temp folder runs past it.
"""
import json, os, shutil, socket, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
CLI = os.path.realpath(os.path.join(HERE, "../hypr/scripts/signals"))


class Bus:
    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="sig", dir="/tmp")
        self.dir = os.path.join(self.root, "nightdrive")
        self.env = {**os.environ, "XDG_RUNTIME_DIR": self.root}
        self.proc = None

    def start(self):
        self.proc = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "broker.py"), "--dir", self.dir],
                                     stderr=subprocess.PIPE, text=True)
        sock = os.path.join(self.dir, "signals.sock")
        for _ in range(200):
            if os.path.exists(sock) and os.path.exists(os.path.join(self.dir, "emit.sock")):
                return self
            time.sleep(0.01)
        raise RuntimeError("the broker didn't start: " + (self.proc.stderr.read() if self.proc.poll() else ""))

    def stop(self):
        """The broker's journal lines (stderr), once it has stopped."""
        err = ""
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            err = self.proc.communicate(timeout=5)[1]
        shutil.rmtree(self.root, ignore_errors=True)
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

    def cli(self, *args, **kw):
        return subprocess.run([CLI, *args], env=self.env, capture_output=True, text=True, timeout=10, **kw)
