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
# A Hyprland that remembers its headless outputs (FAKE_MONITORS): one made takes its size and scale from the state file's
# line, as virtual-display.lua does at the reload, with workspace 9 and a window on it. Every call goes in FAKE_CALLS.
FAKE_HYPRCTL = r'''#!/usr/bin/python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ["FAKE_CALLS"], "a") as f:
    f.write(" ".join(args) + "\n")
mons_file = os.environ["FAKE_MONITORS"]
mons = json.load(open(mons_file)) if os.path.exists(mons_file) else []
desk = [{"name": "eDP-1", "make": "Apple", "model": "", "width": 3024, "height": 1964, "scale": 2.0,
         "activeWorkspace": {"id": 1}, "focused": False},
        {"name": "DP-2", "make": "Dell Inc.", "model": "U2723QE", "width": 3840, "height": 2160, "scale": 1.5,
         "activeWorkspace": {"id": 2}, "focused": True},
        {"name": "HEADLESS-IPAD", "width": 2752, "height": 2064, "scale": 2.0, "activeWorkspace": {"id": 8},
         "focused": False}]
text = " ".join(args)
if "getoption" in text and "kb_layout" in text:
    print('{"str": "fi,us"}')
elif "getoption" in text:
    print('{"str": ""}')
elif args[1:2] == ["monitors"]:
    print(json.dumps(desk + mons))
elif args[1:2] == ["workspaces"]:
    print(json.dumps([{"id": 9, "monitor": m["name"]} for m in mons]))
elif args[1:2] == ["clients"]:
    print(json.dumps([{"address": "0xabc", "workspace": {"id": 9}}] if mons else []))
elif args[:3] == ["output", "create", "headless"] and not os.environ.get("FAKE_NO_OUTPUT"):
    for line in open(os.environ["FAKE_STATE"]):
        w = line.split()
        if w[:1] == [args[3]]:
            width, height = w[1].split("@")[0].split("x")
            mons.append({"name": args[3], "width": int(width), "height": int(height), "scale": float(w[2]),
                         "activeWorkspace": {"id": 9}})
    json.dump(mons, open(mons_file, "w"))
elif args[:2] == ["output", "remove"]:
    json.dump([m for m in mons if m["name"] != args[2]], open(mons_file, "w"))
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
        self.env = {k: os.environ.get(k) for k in ("PATH", "XDG_RUNTIME_DIR", "FAKE_LOG", "FAKE_FAIL", "FAKE_CALLS",
                                                    "FAKE_MONITORS", "FAKE_STATE", "FAKE_NO_OUTPUT")}
        os.environ["PATH"] = self.bin + os.pathsep + os.environ.get("PATH", "")
        os.environ["XDG_RUNTIME_DIR"] = os.path.join(self.tmp, "run")
        os.environ["FAKE_LOG"] = self.log
        os.environ.pop("FAKE_FAIL", None)
        os.environ.pop("FAKE_NO_OUTPUT", None)
        self.calls = os.environ["FAKE_CALLS"] = os.path.join(self.tmp, "hyprctl.log")
        os.environ["FAKE_MONITORS"] = os.path.join(self.tmp, "monitors.json")
        os.environ["FAKE_STATE"] = os.path.join(self.tmp, "state", "virtual-displays")
        self.saved_headless = {k: getattr(vncshare.headless, k) for k in ("STATE", "SETTLE", "MAKE_STEP")}
        vncshare.headless.STATE, vncshare.headless.SETTLE, vncshare.headless.MAKE_STEP = \
            os.environ["FAKE_STATE"], 0, 0.01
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
        for k, v in self.saved_headless.items():
            setattr(vncshare.headless, k, v)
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
        self.assertEqual((a["host"], a["username"], a["mode"]), ("127.0.0.1", "companion", "mirror"))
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
        # the file only once wayvnc has exited, a moment after state() is None
        self.assertTrue(self.wait(lambda: not os.path.exists(self.state_file())))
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

    # -- Extend (#4395): a screen of the device's size

    def monitor(self):
        """Extend's screen as the fake Hyprland has it: (width, height, scale), or None"""
        try:
            with open(os.environ["FAKE_MONITORS"]) as f:
                mons = json.load(f)
        except FileNotFoundError:
            return None
        m = next((m for m in mons if m["name"] == vncshare.EXTEND_OUTPUT), None)
        return m and (m["width"], m["height"], m["scale"])

    def state_lines(self):
        try:
            with open(vncshare.headless.STATE) as f:
                return [line for line in f.read().splitlines() if not line.startswith("#")]
        except FileNotFoundError:
            return []

    def hyprctl_calls(self):
        with open(self.calls) as f:
            return f.read()

    def test_extend_makes_and_shares_its_screen(self):
        code, a = vncshare.post(self.share, ["start"], {"mode": "extend", "width": 2360, "height": 1640, "scale": 2})
        self.assertEqual((code, a["output"], a["mode"]), (200, "HEADLESS-COMPANION", "extend"))
        self.assertEqual(self.monitor(), (2360, 1640, 2.0))
        self.assertEqual(self.state_lines(), ["HEADLESS-COMPANION 2360x1640@60 2 beside 9"])
        with open(self.log) as f:
            args = json.load(f)["args"]
        self.assertEqual(args[args.index("-o") + 1], "HEADLESS-COMPANION")
        # the desk's screens are still the outputs listed; not this one, nor VNC Display's
        self.assertEqual([o["name"] for o in a["outputs"]], ["DP-2", "eDP-1"])
        self.assertEqual(self.read_state()["output"], "HEADLESS-COMPANION")
        vncshare.post(self.share, ["stop"], {})
        # gone with its line, its window moved to the main screen's workspace first
        self.assertIsNone(self.monitor())
        self.assertEqual(self.state_lines(), [])
        calls = self.hyprctl_calls()
        self.assertIn('window = "address:0xabc"', calls)
        self.assertLess(calls.index("address:0xabc"), calls.index("output remove HEADLESS-COMPANION"))

    def test_extend_phone_is_away_and_sizes_fit_the_scale(self):
        self.share.start(extend=vncshare.extend_size({"width": 1179, "height": 2556, "scale": 3}))
        self.assertEqual(self.state_lines(), ["HEADLESS-COMPANION 1179x2556@60 3 away 9"])
        self.assertEqual(vncshare.extend_size({"width": 1001.4, "height": 777, "scale": 2.0}), (1000, 776, 2))
        self.assertEqual(vncshare.extend_size({"width": 1000, "height": 800, "scale": 2.6}), (999, 798, 3))
        for bad in ({"width": 1000}, {"width": "1000", "height": 800, "scale": 2},
                    {"width": 100, "height": 800, "scale": 1}, {"width": True, "height": 800, "scale": 1}):
            self.assertEqual(vncshare.post(self.share, ["start"], dict(bad, mode="extend"))[0], 400, bad)
        self.assertEqual(vncshare.post(self.share, ["start"], {"mode": "sideways"})[0], 400)
        self.assertEqual(vncshare.post(vncshare.Demo(), ["start"], {"mode": "extend", "width": 1000,
                                                                     "height": 800, "scale": 2})[0], 503)

    def test_extend_removed_when_nobody_comes_or_leaves(self):
        self.share.start(extend=(2360, 1640, 2))
        self.assertTrue(self.wait(lambda: self.share.state() is None))
        self.assertTrue(self.wait(lambda: self.monitor() is None))   # removed right after
        a = self.share.start(extend=(2360, 1640, 2))
        c = self.connect(a["port"])
        c.recv(12)
        self.assertTrue(self.wait(lambda: self.read_state()["watched"]))
        self.assertIsNotNone(self.monitor())
        c.close()
        self.assertTrue(self.wait(lambda: self.share.state() is None))
        self.assertTrue(self.wait(lambda: self.monitor() is None))   # removed right after
        self.assertTrue(self.wait(lambda: self.state_lines() == []))

    def test_extend_removed_when_wayvnc_exits_or_mirror_follows(self):
        self.share.start(extend=(2360, 1640, 2))
        self.share.run["proc"].terminate()
        self.assertTrue(self.wait(lambda: self.share.state() is None))
        self.assertTrue(self.wait(lambda: self.monitor() is None))   # removed right after
        self.share.start(extend=(2360, 1640, 2))
        a = self.share.start("eDP-1")      # mirror replaces it: the virtual screen goes
        self.assertEqual(a["output"], "eDP-1")
        self.assertIsNone(self.monitor())
        self.assertEqual(self.state_lines(), [])

    def test_extend_stops_when_its_screen_goes(self):
        self.share.start(extend=(2360, 1640, 2))
        subprocess.run(["hyprctl", "output", "remove", "HEADLESS-COMPANION"], check=True)   # the Displays window
        self.assertTrue(self.wait(lambda: self.share.state() is None))
        self.assertTrue(self.wait(lambda: self.state_lines() == []))

    def test_extend_fails_cleanly(self):
        os.environ["FAKE_FAIL"] = "1"       # wayvnc dies: the screen made for it goes too
        code, body = vncshare.post(self.share, ["start"], {"mode": "extend", "width": 2360, "height": 1640, "scale": 2})
        self.assertEqual((code, body["error"]), (503, "wayvnc didn't start"))
        self.assertIsNone(self.monitor())
        self.assertEqual(self.state_lines(), [])
        os.environ.pop("FAKE_FAIL")
        os.environ["FAKE_NO_OUTPUT"] = "1"  # Hyprland makes no output
        vncshare.headless.MAKE_TRIES, saved = 3, vncshare.headless.MAKE_TRIES
        try:
            code, body = vncshare.post(self.share, ["start"], {"mode": "extend", "width": 2360, "height": 1640,
                                                               "scale": 2})
        finally:
            vncshare.headless.MAKE_TRIES = saved
        self.assertEqual((code, body["error"]), (503, "The virtual screen couldn't be made"))
        self.assertEqual(self.state_lines(), [])

    def test_left_over_screen_removed_at_start(self):
        """A server that died with Extend's screen: the next one removes it"""
        self.share.start(extend=(2360, 1640, 2))
        run, self.share.run = self.share.run, None     # as if the server had died (its wayvnc with it)
        run["proc"].terminate()
        run["sock"].close()
        vncshare.Share(address=lambda: "127.0.0.1", networks=LOOPBACK, refresh=self.refresh)
        self.assertIsNone(self.monitor())
        self.assertEqual(self.state_lines(), [])

    def test_state_file_keeps_vnc_displays_lines(self):
        os.makedirs(os.path.dirname(vncshare.headless.STATE))
        with open(vncshare.headless.STATE, "w") as f:
            f.write("# Virtual screens\nHEADLESS-IPAD 2752x2064@60 2 beside 9\n")
        self.share.start(extend=(1600, 1200, 2))
        self.assertEqual(self.state_lines(), ["HEADLESS-IPAD 2752x2064@60 2 beside 9",
                                              "HEADLESS-COMPANION 1600x1200@60 2 beside 8"])
        self.share.stop()
        with open(vncshare.headless.STATE) as f:
            self.assertEqual(f.read(), "# Virtual screens\nHEADLESS-IPAD 2752x2064@60 2 beside 9\n")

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
