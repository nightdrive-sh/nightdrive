"""The Desktop view's screen sharing (vncshare.py, #4362), against a fake wayvnc, hyprctl and tailscale on PATH: the
answer, wayvnc's config and arguments, the relay and its gate, the stops by themselves, and the bar's state file.

    .github/ci/check.py --test config/companion/lib/vncshare_test.py
"""
import ipaddress
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import vncshare  # noqa: E402

STATUS = os.path.join(HERE, "..", "..", "topbar", "scripts", "status")
LOOPBACK = (ipaddress.ip_network("127.0.0.0/8"),)

# A wayvnc that writes down how it was started, makes its Unix socket (the last argument, after -u) and its control
# socket's path, and greets each client as an RFB server does
FAKE_WAYVNC = r'''#!/usr/bin/python3
import json, os, signal, socket, sys, threading
args = sys.argv[1:]
conf = args[args.index("-C") + 1]
with open(os.environ["FAKE_LOG"], "w") as f:
    json.dump({"args": args, "conf": open(conf).read(), "mode": oct(os.stat(conf).st_mode & 0o777)}, f)
if os.environ.get("FAKE_FAIL"):
    sys.exit(1)
open(args[args.index("-S") + 1], "w").close()
s = socket.socket(socket.AF_UNIX)
s.bind(args[-1])
s.listen()
signal.signal(signal.SIGTERM, lambda *_: os._exit(0))
def serve(c):
    c.sendall(b"RFB 003.008\n")
    while d := c.recv(100):
        c.sendall(d)
    c.close()
while True:
    c, _ = s.accept()
    threading.Thread(target=serve, args=(c,), daemon=True).start()
'''
FAKE_HYPRCTL = r'''#!/bin/sh
case "$*" in
  *getoption*kb_layout*) echo '{"str": "fi,us"}' ;;
  *getoption*kb_variant*) echo '{"str": ""}' ;;
  *monitors*) cat <<'EOF'
[{"name": "eDP-1", "make": "Apple", "model": "", "width": 3024, "height": 1964, "focused": false},
 {"name": "DP-2", "make": "Dell Inc.", "model": "U2723QE", "width": 3840, "height": 2160, "focused": true},
 {"name": "HEADLESS-IPAD", "width": 2752, "height": 2064, "focused": false}]
EOF
  ;;
esac
'''


class ShareTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        for name, text in (("wayvnc", FAKE_WAYVNC), ("hyprctl", FAKE_HYPRCTL)):
            p = os.path.join(self.bin, name)
            with open(p, "w") as f:
                f.write(text)
            os.chmod(p, 0o755)
        self.log = os.path.join(self.tmp, "wayvnc.json")
        self.env = {k: os.environ.get(k) for k in ("PATH", "XDG_RUNTIME_DIR", "FAKE_LOG", "FAKE_FAIL")}
        os.environ["PATH"] = self.bin + os.pathsep + os.environ.get("PATH", "")
        os.environ["XDG_RUNTIME_DIR"] = os.path.join(self.tmp, "run")
        os.environ["FAKE_LOG"] = self.log
        os.environ.pop("FAKE_FAIL", None)
        os.makedirs(os.environ["XDG_RUNTIME_DIR"])
        self.saved = {k: getattr(vncshare, k) for k in ("READY", "TICK", "GRACE", "CONNECT_WAIT")}
        vncshare.READY, vncshare.TICK, vncshare.GRACE, vncshare.CONNECT_WAIT = 0, 0.05, 0.3, 0.6
        self.refreshed = 0
        self.share = vncshare.Share(address=lambda: "127.0.0.1", networks=LOOPBACK, refresh=self.refresh)

    def refresh(self):
        self.refreshed += 1

    def tearDown(self):
        self.share.stop("the test ended")
        for k, v in self.saved.items():
            setattr(vncshare, k, v)
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp)

    def state_file(self):
        return os.path.join(vncshare.run_dir(), "state.json")

    def read_state(self):
        with open(self.state_file()) as f:
            return json.load(f)

    def connect(self, port):
        c = socket.create_connection(("127.0.0.1", port), timeout=3)
        self.addCleanup(c.close)
        return c

    def wait(self, cond, limit=3):
        end = time.monotonic() + limit
        while not cond() and time.monotonic() < end:
            time.sleep(0.02)
        return cond()

    def test_answer_and_wayvnc(self):
        a = self.share.start()
        # the focused screen first and by default; VNC Display's headless one isn't the desk's
        self.assertEqual(a["output"], "DP-2")
        self.assertEqual(a["outputs"], [
            {"name": "DP-2", "label": "Dell Inc. U2723QE", "width": 3840, "height": 2160},
            {"name": "eDP-1", "label": "Built-in display", "width": 3024, "height": 1964}])
        self.assertEqual((a["host"], a["username"]), ("127.0.0.1", "companion"))
        self.assertIn(a["port"], vncshare.PORTS)
        self.assertGreaterEqual(len(a["password"]), 16)
        with open(self.log) as f:
            log = json.load(f)
        args = log["args"]
        self.assertEqual(args[args.index("-o") + 1], "DP-2")
        self.assertIn("-r", args)
        self.assertEqual(args[-2], "-u")     # wayvnc on a Unix socket only: never a port of its own
        self.assertEqual(log["mode"], "0o600")
        conf = dict(line.split("=", 1) for line in log["conf"].splitlines())
        self.assertEqual(conf, {"enable_auth": "true", "relax_encryption": "true", "username": "companion",
                                "password": a["password"], "xkb_layout": "fi"})
        # the bar's mark: shared, not watched yet
        st = self.read_state()
        self.assertEqual((st["output"], st["watched"]), ("DP-2", False))
        self.assertGreaterEqual(self.refreshed, 1)

    def test_one_time_password_and_output(self):
        a = self.share.start("eDP-1")
        b = self.share.start("eDP-1")
        self.assertNotEqual(a["password"], b["password"])
        self.assertEqual(b["output"], "eDP-1")
        with self.assertRaises(ValueError):
            self.share.start("HEADLESS-IPAD")

    def test_relay_and_stop_after_leaving(self):
        a = self.share.start()
        c = self.connect(a["port"])
        self.assertEqual(c.recv(12), b"RFB 003.008\n")
        c.sendall(b"hello")
        self.assertEqual(c.recv(5), b"hello")
        self.assertTrue(self.wait(lambda: self.read_state()["watched"]))
        c.close()
        # GRACE after the last connection went: wayvnc and the state file go
        self.assertTrue(self.wait(lambda: self.share.state() is None))
        self.assertFalse(os.path.exists(self.state_file()))
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", a["port"]), timeout=1).close()

    def test_stops_when_nobody_comes(self):
        self.share.start()
        self.assertIsNotNone(self.share.state())
        self.assertTrue(self.wait(lambda: self.share.state() is None))

    def test_stops_when_wayvnc_exits(self):
        self.share.start()
        self.share.run["proc"].terminate()     # as the bar's mark does with wayvncctl wayvnc-exit
        self.assertTrue(self.wait(lambda: self.share.state() is None))

    def test_gate(self):
        """A peer outside the networks (here: not loopback; Tailscale's in the server) is closed unrelayed"""
        self.share.networks = (ipaddress.ip_network("100.64.0.0/10"),)
        a = self.share.start()
        c = self.connect(a["port"])
        self.assertEqual(c.recv(12), b"")
        self.assertFalse(self.share.run["seen"])
        self.assertTrue(self.share._allowed("100.101.1.2"))
        self.assertTrue(self.share._allowed("::ffff:100.101.1.2"))
        self.assertFalse(self.share._allowed("192.168.1.20"))

    def test_post(self):
        code, a = vncshare.post(self.share, ["start"], {"output": "eDP-1"})
        self.assertEqual((code, a["output"]), (200, "eDP-1"))
        self.assertEqual(vncshare.post(self.share, ["start"], {"output": "nope"})[0], 400)
        self.assertEqual(vncshare.post(self.share, ["start"], {"output": 3})[0], 400)
        self.assertEqual(vncshare.post(self.share, ["stop"], None), (200, {"ok": True}))
        self.assertIsNone(self.share.state())
        self.assertEqual(vncshare.post(self.share, ["other"], None)[0], 404)
        self.assertEqual(vncshare.post(vncshare.Demo(), ["start"], {})[0], 503)

    def test_unavailable(self):
        self.share.address = lambda: ""
        self.assertEqual(vncshare.post(self.share, ["start"], {})[0], 503)    # no Tailscale address
        self.share.address = lambda: "127.0.0.1"
        os.environ["FAKE_FAIL"] = "1"
        code, body = vncshare.post(self.share, ["start"], {})
        self.assertEqual((code, body["error"]), (503, "wayvnc didn't start"))
        self.assertIsNone(self.share.state())

    @unittest.skipUnless(shutil.which("jq"), "the bar's status script needs jq")
    def test_bar_mark(self):
        def mark():
            r = subprocess.run(["bash", STATUS, "screenshare"], capture_output=True, text=True)
            return json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {}
        self.assertFalse(mark().get("icon"))
        a = self.share.start()
        self.assertEqual((mark()["icon"], mark()["class"]), ("screen-share", "off"))
        c = self.connect(a["port"])
        c.recv(12)
        self.assertTrue(self.wait(lambda: mark().get("class") == "warning"))
        self.share.stop()
        self.assertFalse(mark().get("icon"))


if __name__ == "__main__":
    unittest.main()
