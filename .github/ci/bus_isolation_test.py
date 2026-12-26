"""No test run reaches the user's signal bus (Dashboard #3816).

Tests sent inbox.new "Have a look" to the user's own bus from a test run, where a rule of theirs (inbox.new → an
alarm) would have gone off. Two guards hold it, and this file proves both:
- tests.py gives each test the throwaway home as XDG_RUNTIME_DIR, so a sender finds no emit.sock there;
- a sender given a bare environment (a test's subprocess without XDG_RUNTIME_DIR) sends nothing, rather than fall back
  to /run/user/UID, which is the user's bus.
Every file that names the bus's sockets is listed below: a new sender fails test_every_sender_is_listed until it is.
"""
# verify-scans-text: emit.sock signals.sock
import fnmatch
import importlib.util
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "config/signals"))
import tests  # noqa: E402
import testbus  # noqa: E402

CLI = os.path.join(ROOT, "config/hypr/scripts/signals")

# Senders with a send(topic, data) of their own over signal_send.py, tried here without XDG_RUNTIME_DIR.
SENDERS = [
    "config/inbox/signal_emit.py",
    "plugins/calendar/lib/signal_emit.py",
    "plugins/contacts/lib/signal_emit.py",
    "plugins/controllers/lib/bus.py",
    "plugins/mail/lib/signal_emit.py",
    "plugins/notes/lib/signal_emit.py",
    "plugins/podcasts/lib/news.py",
    "plugins/recorder/lib/signal_emit.py",
    "plugins/tasks/lib/signal_emit.py",
    "plugins/deck/lib/deck_signals.py",
    "plugins/ferry/lib/ferry_signals.py",
    "config/hypr/scripts/net_signals.py",
    "config/hypr/scripts/ts_peers.py",
    "config/companion/lib/devices.py",     # send(topic, kind, data, key)
]
# Files that name the sockets but reach them otherwise, with how this file holds them.
OTHERS = {
    "config/signals/wire.py": "the paths every `signals` client uses: test_wire_without_runtime_dir",
    "config/signals/signal_send.py": "through wire.emit_path(), by every sender above",
    "config/signals/request.py": "through wire.stream_path()",
    "config/signals/broker.py": "the bus itself, in the dir it is given (wire.runtime_dir() or --dir)",
    "config/signals/testbus.py": "the tests' own bus",
    "config/sandbox/crash/bus.py": "sandbox crash's own, run only in its container, on the container's bus: it reads "
                                   "states and emits one, user.crashtest; test_crash_without_runtime_dir",
    "plugins/podcasts/lib/testfeeds.py": "the tests' own: a socket it binds in a folder of its own under /tmp",
    "config/signals/sensors/*.py": "given their dir by wire.runtime_dir() or --dir",
    "config/hypr/scripts/theme": "a script, not importable: test_no_fallback reads it",
    "config/hypr/scripts/place_check.py": "only reads signals.sock's time, to see when the bus started",
    "config/signals/remind_hub.py": "only looks whether signals.sock is there, and only in XDG_RUNTIME_DIR",
    "config/quickshell/SignalSocket.qml": "Quickshell.env(\"XDG_RUNTIME_DIR\") with no fallback: test_no_fallback",
}
# Files that may name /run/user: they read, or it is another socket's dir
FALLBACK = re.compile(r"/run/user/[{$\"']")
FALLBACK_OK = {"config/hypr/scripts/place_check.py", "config/signals/sensors/hyprland.py"}


def socket_files():
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.decode()
    found = []
    for f in out.split("\0"):
        if not f or f.endswith(("_test.py", ".md")) or f.startswith(".github/"):
            continue
        if os.path.islink(os.path.join(ROOT, f)):
            continue
        try:
            with open(os.path.join(ROOT, f), errors="replace") as fh:
                text = fh.read()
        except (OSError, UnicodeDecodeError):
            continue
        if "emit.sock" in text or "signals.sock" in text:
            found.append(f)
    return found


class Recorder:
    """socket.socket that keeps every address it is asked to reach and reaches none."""
    reached = []

    def __init__(self, *a, **kw):
        pass

    def sendto(self, data, addr):
        Recorder.reached.append(addr)

    def connect(self, addr):
        Recorder.reached.append(addr)

    def __getattr__(self, name):
        return lambda *a, **kw: None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def load(path):
    """The file as a fresh module, its folder on the path for its siblings (devices.py imports access)."""
    folder = os.path.dirname(os.path.join(ROOT, path))
    sys.path.insert(0, folder)
    try:
        spec = importlib.util.spec_from_file_location("sender_" + path.replace("/", "_")[:-3], os.path.join(ROOT, path))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path.remove(folder)


class Listed(unittest.TestCase):
    def test_every_sender_is_listed(self):
        for f in socket_files():
            listed = f in SENDERS or any(fnmatch.fnmatch(f, p) for p in OTHERS)
            self.assertTrue(listed, f"{f} names the bus's sockets: list it in SENDERS or OTHERS here, and make sure it "
                                    "sends nothing without XDG_RUNTIME_DIR")

    def test_no_fallback(self):
        """No sender falls back to /run/user/UID: there the user's bus is. Code builds that path from the uid
        (f"/run/user/{os.getuid()}", "${XDG_RUNTIME_DIR:-/run/user/$UID}", "/run/user/" + …); a comment names it."""
        bad = []
        for f in socket_files():
            with open(os.path.join(ROOT, f)) as fh:
                if f not in FALLBACK_OK and FALLBACK.search(fh.read()):
                    bad.append(f)
        self.assertEqual(bad, [], "these fall back to /run/user/UID for the bus")


class BareEnvironment(unittest.TestCase):
    """A sender in a test's bare environment: no XDG_RUNTIME_DIR, nothing reached."""

    def setUp(self):
        env = {k: v for k, v in os.environ.items() if k != "XDG_RUNTIME_DIR"}
        self.env = mock.patch.dict(os.environ, env, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        Recorder.reached = []

    def test_senders(self):
        for path in SENDERS:
            Recorder.reached = []
            with self.subTest(path), mock.patch("socket.socket", Recorder):
                mod = load(path)
                if path.endswith("devices.py"):
                    mod.send("test.isolation", "event", {}, "k")
                else:
                    mod.send("test.isolation", {})
                self.assertEqual(Recorder.reached, [], f"{path} reached for the bus without XDG_RUNTIME_DIR")

    def test_wire_without_runtime_dir(self):
        import wire
        for f in (wire.runtime_dir, wire.emit_path, wire.stream_path):
            with self.assertRaises(FileNotFoundError):
                f()

    def test_crash_without_runtime_dir(self):
        """sandbox crash's emit goes through ask(), to a path that is never there, whatever the current folder is."""
        mod = load("config/sandbox/crash/bus.py")
        self.assertEqual(mod.SOCK, "/nonexistent/nightdrive/signals.sock")
        self.assertEqual(mod.ask("emit", msg={"t": "test.isolation", "kind": "event", "data": {}}), {})

    def test_signals_command(self):
        """`signals emit` with neither XDG_RUNTIME_DIR nor HOME: no bus, so -q exits 1 (before #3816 it reached
        /run/user/UID and exited 0)."""
        r = subprocess.run([sys.executable, "-I", CLI, "emit", "test.isolation", "-q"], capture_output=True, text=True,
                           env={"PATH": os.environ.get("PATH", "/usr/bin")}, timeout=10)
        self.assertEqual(r.returncode, 1, r.stderr)


class NotUtf8(unittest.TestCase):
    def test_senders(self):
        """A name that isn't UTF-8 (read with surrogateescape) goes out as ?, never as an exception in the source
        (#4684)."""
        with tempfile.TemporaryDirectory(dir="/tmp") as d, mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": d}):
            os.mkdir(os.path.join(d, "nightdrive"))
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as bus:
                bus.bind(os.path.join(d, "nightdrive/emit.sock"))
                bus.settimeout(2)
                for path in SENDERS:
                    with self.subTest(path):
                        mod, data = load(path), {"name": "k\udce4ynti.pdf"}
                        mod.send("test.utf8", *(("event", data, "k") if path.endswith("devices.py") else (data,)))
                        self.assertEqual(json.loads(bus.recv(65536))["data"], {"name": "k?ynti.pdf"})


class TestRun(unittest.TestCase):
    """The case of #3816 again: the inbox tests run as check.py runs them while a bus is the user's (this process's
    XDG_RUNTIME_DIR). Nothing of theirs may reach it."""

    FILES = ["config/mcp/inbox_tools_test.py", "config/companion/lib/inbox_test.py"]

    def test_nothing_reaches_the_users_bus(self):
        bus = testbus.Bus().start()
        self.addCleanup(bus.stop)
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": bus.root}):
            s, f = bus.watcher()
            with s, f:
                # the bus is the one a sender in this environment would find
                r = subprocess.run([sys.executable, "-I", CLI, "emit", "test.marker", "-q"], timeout=10)
                self.assertEqual(r.returncode, 0)
                self.assertEqual(json.loads(f.readline())["t"], "test.marker")
                for test in self.FILES:
                    _, ok, _, _, _, out = tests.run_one(ROOT, test)
                    self.assertTrue(ok, out[-2000:])
                with tempfile.TemporaryDirectory() as home:
                    r = subprocess.run([CLI, "emit", "test.end", "-q"], env=tests.isolated_env(home), timeout=10)
                self.assertEqual(r.returncode, 1, "a command in the tests' environment reached the bus")
                bus.datagram({"t": "test.end", "kind": "event", "src": "test", "data": {}})
                self.assertEqual(json.loads(f.readline())["t"], "test.end", "a test run's signal reached the bus")


if __name__ == "__main__":
    unittest.main()
