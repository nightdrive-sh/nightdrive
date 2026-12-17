#!/usr/bin/env python3
"""A page opened here for a session on another computer (#4644): `.github/ci/check.py --test
plugins/tasks/lib/remote_open_test.py`. The session's open_address call, made as the mirror makes it, through
Nightdrive's own MCP server: one card that names the host, then none; its localhost over remote_forward.py, which
logs in again after a dropped link, keeps off a port in use here and ends when unused.

Nothing of the desktop is touched: gio, qs and hyprctl are stand-ins that write down what they get, and "ssh" is one
that does what `-L SOCKET:localhost:PORT` asks, on this computer, which so is the host too."""
import http.server
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

FAKE_SSH = f"""#!{sys.executable}
import os, socket, sys, threading
a = sys.argv[1:]
host, (path, _, port) = a[-1], a[a.index("-L") + 1].split(":")
open(os.environ["FAKE_LOG"] + "/ssh", "a").write(f"{{os.getpid()}} {{host}} {{port}}\\n")
if host == "nowhere":
    sys.exit("ssh: Could not resolve hostname nowhere")
s = socket.socket(socket.AF_UNIX)
s.bind(path)
s.listen()
def pump(x, y):
    try:
        while d := x.recv(65536):
            y.sendall(d)
        y.shutdown(socket.SHUT_WR)
    except OSError:
        pass
while True:
    c, _ = s.accept()
    try:
        if host == "closed":
            raise OSError("administratively prohibited")
        up = socket.create_connection(("127.0.0.1", int(port)))
    except OSError as e:
        print("channel 2: open failed:", e, file=sys.stderr, flush=True)
        c.close()
        continue
    for x, y in ((c, up), (up, c)):
        threading.Thread(target=pump, args=(x, y), daemon=True).start()
"""
# Shows the card (writes it down) and allows it
FAKE_QS = f"""#!{sys.executable}
import hashlib, os, sys
what, arg = sys.argv[4:6]
if what == "open":
    data = open(arg).read()
    open(os.environ["FAKE_LOG"] + "/cards", "a").write(data + "\\n")
    print("shown", hashlib.md5(data.encode()).hexdigest())
elif what == "answer":
    print("allow")
"""
FAKE_GIO = """#!/bin/sh
echo "$2 ${NIGHTDRIVE_REMOTE_HOST-}" >> "$FAKE_LOG/gio"
"""
FAKE_HYPRCTL = """#!/bin/sh
case "$*" in *clients*) echo '[]' ;; *activewindow*) echo '{}' ;; *) echo false ;; esac
"""


class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = f"{self.headers['Host']} {self.path}".encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def get(url):
    """The page at a .localhost address: a browser takes it to this computer by itself, Python where the system does"""
    name, _, port = url.split("/")[2].partition(":")
    req = urllib.request.Request(url.replace(name, "127.0.0.1", 1), headers={"Host": f"{name}:{port}"})
    return urllib.request.urlopen(req, timeout=10).read().decode()


class Open(unittest.TestCase):
    IDLE = "60"

    def setUp(self):
        # Short: a Unix socket's path is at most 107 characters
        self.tmp = tempfile.TemporaryDirectory(prefix="nd", dir="/tmp")
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        bin_ = self.home / "bin"
        bin_.mkdir()
        (self.home / "run").mkdir(mode=0o700)
        for name, text in (("ssh", FAKE_SSH), ("qs", FAKE_QS), ("gio", FAKE_GIO), ("hyprctl", FAKE_HYPRCTL)):
            (bin_ / name).write_text(text)
            (bin_ / name).chmod(0o755)
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("XDG_", "NIGHTDRIVE_", "CLAUDE")) and k != "WAYLAND_DISPLAY"}
        self.env.update(HOME=str(self.home), XDG_RUNTIME_DIR=str(self.home / "run"), FAKE_LOG=str(self.home),
                        PATH=f"{bin_}:{self.env['PATH']}", NIGHTDRIVE_TASKS_SSH=str(bin_ / "ssh"),
                        NIGHTDRIVE_FORWARD_IDLE=self.IDLE)
        conf = self.home / ".config/nightdrive"
        conf.mkdir(parents=True)
        (conf / "claude-access.json").write_text(json.dumps(
            {"version": 2, "level": "normal", "areas": {"apps-files": {"modify": "allow"}}}))
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.end_keepers)

    def keepers(self):
        out = []
        for p in Path("/proc").glob("[0-9]*"):
            try:
                if b"remote_forward.py" in (p / "cmdline").read_bytes() \
                        and f"FAKE_LOG={self.home}".encode() in (p / "environ").read_bytes().split(b"\0"):
                    out.append(int(p.name))
            except OSError:
                pass
        return out

    def end_keepers(self):
        for pid in self.keepers():
            os.kill(pid, signal.SIGTERM)
        self.until(lambda: not self.keepers())

    def until(self, what):
        end = time.time() + 15
        while time.time() < end:
            if what():
                return True
            time.sleep(0.1)
        self.fail("It didn't come in 15 s")

    def open(self, url, host="devbox"):
        """The call as the mirror makes it: (whether it failed, its text)"""
        p = subprocess.run([sys.executable, "-c", f"import sys, json; sys.path.insert(0, {str(HERE)!r}); "
                            "import remote_calls; print(json.dumps(remote_calls.apply('s', {'name': 'open_address', "
                            "'arguments': {'url': sys.argv[1]}}, sys.argv[2])))", url, host],
                           env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        got = json.loads(p.stdout)
        return bool(got.get("isError")), got["content"][0]["text"]

    def log(self, name):
        path = self.home / name
        return path.read_text().splitlines() if path.exists() else []

    def allowed(self):
        path = self.home / ".config/nightdrive/claude-allowed.json"
        return json.loads(path.read_text())["allowed"].get("open_address") if path.exists() else None

    def test_a_dev_server_after_one_allow(self):
        failed, text = self.open(f"http://localhost:{self.port}/shop?a=1")
        self.assertFalse(failed, text)
        url, _, leaked = self.log("gio")[0].partition(" ")
        self.assertEqual(leaked, "")        # the browser isn't told of the host
        self.assertTrue(url.startswith("http://devbox.localhost:"), url)
        self.assertNotIn(f":{self.port}/", url)     # in use here (the host is this computer): another port
        self.assertEqual(get(url), f"{url.split('/')[2]} /shop?a=1")
        card = json.loads(self.log("cards")[0])
        shown = {f["label"]: f["text"] for f in card["fields"]}
        self.assertEqual((shown["Asked by"], shown["Address"]),
                         ("A session on devbox", f"http://localhost:{self.port}/shop?a=1"))
        self.assertIn(f"Port {self.port} of devbox", shown["Opens"])
        self.assertIn(f"localhost:{self.port} on devbox without asking", card["note"])
        self.assertEqual(self.allowed(), [f"localhost:{self.port} on devbox"])
        # Again: no card, the same forward
        self.assertFalse(self.open(f"http://127.0.0.1:{self.port}/two")[0])
        self.assertEqual((len(self.log("cards")), len(self.log("ssh")), len(self.keepers())), (1, 1, 1))
        # Another host's same port asks
        self.assertFalse(self.open(f"http://localhost:{self.port}/", "other")[0])
        self.assertEqual(len(self.log("cards")), 2)
        # The link drops: the next request logs in again, at the same address
        os.kill(int(self.log("ssh")[0].split()[0]), signal.SIGKILL)
        time.sleep(0.3)
        self.assertIn("/shop", get(url))
        self.assertEqual(len(self.log("ssh")), 3)

    def test_this_computers_own_allow_isnt_the_hosts(self):
        (self.home / ".config/nightdrive/claude-allowed.json").write_text(json.dumps(
            {"version": 1, "allowed": {"open_address": [f"localhost:{self.port}"]}}))
        self.open(f"http://localhost:{self.port}/")
        self.assertEqual(len(self.log("cards")), 1)

    def test_an_address_as_it_is(self):
        failed, text = self.open("http://192.0.2.7:8080/x")
        self.assertFalse(failed, text)
        self.assertEqual(self.log("gio"), ["http://192.0.2.7:8080/x "])
        self.assertEqual(self.allowed(), ["192.0.2.7:8080"])
        self.assertEqual((self.log("ssh"), [f["label"] for f in json.loads(self.log("cards")[0])["fields"]]),
                         ([], ["Asked by", "Address"]))

    def test_refused_without_a_card(self):
        for url in ("mailto:a@b.example", "file:///srv/index.html", "http://a@localhost/"):
            self.assertTrue(self.open(url)[0], url)
        self.assertTrue(self.open("http://localhost:3000/", "")[0])
        self.assertEqual((self.log("cards"), self.log("gio")), ([], []))

    def test_what_is_wrong_there(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            free = s.getsockname()[1]
        for host, says in (("devbox", "Nothing answers"), ("closed", "AllowTcpForwarding"),
                           ("nowhere", "Could not resolve hostname")):
            with self.subTest(host):
                failed, text = self.open(f"http://localhost:{free}/", host)
                self.assertTrue(failed)
                self.assertIn(says, text)
        self.assertEqual(self.log("gio"), [])
        self.until(lambda: not self.keepers())      # nothing is left listening


class Ends(Open):
    """Unused for IDLE s the forward ends, ssh with it; a page that keeps a connection open keeps it"""
    IDLE = "1.5"
    test_a_dev_server_after_one_allow = test_this_computers_own_allow_isnt_the_hosts = None
    test_an_address_as_it_is = test_refused_without_a_card = test_what_is_wrong_there = None

    def test_unused(self):
        self.assertFalse(self.open(f"http://localhost:{self.port}/")[0])
        port = int(self.log("gio")[0].split()[0].split(":")[2].strip("/"))
        Page.protocol_version = "HTTP/1.1"
        try:
            with socket.create_connection(("127.0.0.1", port)) as s:
                s.sendall(b"GET / HTTP/1.1\r\nHost: x\r\n\r\n")
                self.assertIn(b"200", s.recv(1000))
                time.sleep(4)
                self.assertEqual(len(self.keepers()), 1)
        finally:
            Page.protocol_version = "HTTP/1.0"
        self.until(lambda: not self.keepers())
        with self.assertRaises(ProcessLookupError):
            os.kill(int(self.log("ssh")[0].split()[0]), 0)
        self.assertEqual([p.suffix for p in (self.home / "run/nightdrive/forwards").iterdir()], [".lock"])


class Listen(unittest.TestCase):
    def test_a_port_free_on_both_addresses(self):
        import remote_forward
        got, socks = remote_forward.listen(0)
        for s in socks:
            self.assertIn(s.getsockname()[0], ("127.0.0.1", "::1"))
            s.close()
        again, socks = remote_forward.listen(got)
        self.assertEqual(again, got)        # free here: the host's own number
        other, more = remote_forward.listen(got)
        self.assertNotEqual(other, got)
        if len(socks) == 2:                 # taken on ::1 alone is taken: a browser may try that first
            socks[0].close()
            third, even_more = remote_forward.listen(got)
            self.assertNotEqual(third, got)
            more += even_more
        for s in socks + more:
            s.close()


if __name__ == "__main__":
    unittest.main()
