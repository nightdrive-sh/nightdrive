#!/usr/bin/env python3
"""nightdrive connect (#5057): `.github/ci/check.py --test config/connect/connect_test.py`. The command end to end with
stand-ins on PATH: ssh runs the far end's command line with sh (so its quoting is really tested) and joins the two
sockets with a link, hyprctl answers for a made-up desktop, wayvnc listens on its socket until it is stopped, and
vncviewer connects to the socket it is given. The far end and this end share one throwaway runtime folder. Checked:
which screen is shared and how (its own control socket, no port), that every way of ending (the window closed, Ctrl+C,
ssh lost) leaves no wayvnc and no socket on either side, the one-line errors, the list, and names that would be
options or commands. Nothing leaves this computer."""

import json
import os
import re
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CLI = os.path.join(HERE, "cli.py")
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import lib  # noqa: E402

FAKE_SSH = r"""#!/usr/bin/env python3
import os, signal, subprocess, sys, threading, time
args = sys.argv[1:]
i = args.index("--")
host, cmd = args[i + 1], " ".join(args[i + 2:])
fwd = args[args.index("-L") + 1].split(":") if "-L" in args else None
with open(os.environ["T"] + "/ssh.log", "a") as f:
    f.write(repr(args) + "\n")
if host == "down":
    sys.stderr.write("ssh: connect to host down port 22: Connection timed out\n"); sys.exit(255)
if host == "denied":
    sys.stderr.write("jari@denied: Permission denied (publickey).\n"); sys.exit(255)
if fwd and os.environ.get("FWD_REFUSED"):
    # A far sshd with AllowStreamLocalForwarding off: ssh listens here all the same, and says so once a channel opens
    import socket
    l = socket.socket(socket.AF_UNIX); l.bind(fwd[0]); l.listen(1)
    def refuse():
        c, _ = l.accept(); sys.stderr.write("channel 2: open failed: administratively prohibited: open failed\n")
        sys.stderr.flush(); c.close()
    threading.Thread(target=refuse, daemon=True).start()
elif fwd:
    # ssh makes the local socket before the command runs: a link to the far one stands in for the tunnel
    os.symlink(fwd[1], fwd[0])
p = subprocess.Popen(["sh", "-c", cmd])
die = os.environ.get("SSH_DIES")
if die:
    # Counted from the viewer's start, not ssh's own: on a busy machine the share takes longer than that to begin
    began, up = time.time(), os.environ["T"] + "/viewer.up"
    def cut():
        while not (os.path.exists(up) and os.path.getmtime(up) >= began - 0.1):
            time.sleep(0.1)
        time.sleep(float(die)); p.send_signal(signal.SIGHUP); os._exit(255)
    threading.Thread(target=cut, daemon=True).start()
sys.exit(p.wait())
"""

FAKE_HYPRCTL = r"""#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
T = os.environ["T"]
if a[:1] == ["instances"]:
    print("[]" if os.path.exists(T + "/nodesktop") else
          json.dumps([{"instance": "sig1", "time": 1, "pid": 1, "wl_socket": "wayland-1"}]))
elif "monitors" in a:
    assert os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") == "sig1"
    off = os.path.exists(T + "/dpmsoff")
    if os.path.exists(T + "/badname"):
        print(json.dumps([{"name": "x;touch pwned", "focused": True, "dpmsStatus": True}])); sys.exit()
    made = json.load(open(T + "/made")) if os.path.exists(T + "/made") else None
    print(json.dumps([{"name": "DP-1", "focused": False, "dpmsStatus": True, "width": 2560, "height": 1440, "x": 0, "y": 0},
                      {"name": "HDMI-A-1", "focused": True, "dpmsStatus": not off, "width": 3840, "height": 2160,
                       "scale": 1.25, "x": 2560, "y": 0, "activeWorkspace": {"id": 1, "name": "1"}},
                      {"name": "HEADLESS-ipad", "focused": False, "dpmsStatus": True, "width": 10, "height": 10,
                       "x": -10000, "y": 0}] + ([made] if made else [])))
elif a[:1] == ["eval"]:
    open(T + "/eval.log", "a").write(a[1] + "\n")
    import re
    m = re.search(r'output = "(\S+)", mode = "(\d+)x(\d+)@60", scale = ([\d.]+), position = "(\d+)x(\d+)"', a[1])
    if os.path.exists(T + "/nolua"):
        print("unknown request"); sys.exit()
    if m:
        json.dump({"name": m[1], "width": int(m[2]), "height": int(m[3]), "scale": float(m[4]), "x": int(m[5]),
                   "y": int(m[6]), "focused": False, "dpmsStatus": True}, open(T + "/rule", "w"))
        if os.path.exists(T + "/made"):
            os.replace(T + "/rule", T + "/made")
    print("ok")
elif a[:2] == ["output", "create"]:
    os.replace(T + "/rule", T + "/made")
elif a[:2] == ["output", "remove"]:
    os.remove(T + "/made"); open(T + "/removed.log", "a").write(a[2] + "\n")
elif "getoption" in a:
    print(json.dumps({"str": "fi,us"}))
elif a[:1] == ["dispatch"]:
    open(T + "/dispatch.log", "a").write(repr(a[1:]) + "\n"); print("ok")
"""

FAKE_WAYVNC = r"""#!/usr/bin/env python3
import os, signal, socket, sys
T = os.environ["T"]
if "--version" in sys.argv:
    print("wayvnc: 0.10.2"); sys.exit(0)
a = sys.argv[1:]
open(T + "/wayvnc.args", "w").write(repr(a))
open(T + "/wayvnc.pid", "w").write(str(os.getpid()))
open(T + "/wayvnc.env", "w").write(os.environ.get("WAYLAND_DISPLAY", ""))
s = socket.socket(socket.AF_UNIX); s.bind(a[a.index("-u") + 1]); s.listen(4)
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
while True:
    c, _ = s.accept(); c.sendall(b"RFB 003.008\n")
"""

FAKE_VIEWER = r"""#!/usr/bin/env python3
import os, socket, sys, time
T = os.environ["T"]
open(T + "/viewer.args", "w").write(repr(sys.argv[1:]))
c = socket.socket(socket.AF_UNIX); c.connect(sys.argv[-1])
got = c.recv(1) if "--packed" in sys.argv else b""   # farpack.py's: a zstd stream
if got == b"Z":
    from compression import zstd
    got = zstd.ZstdDecompressor().decompress(c.recv(100))
else:
    got = c.recv(12)
if not got:
    sys.stderr.write("CConn: End of stream\n"); sys.exit(1)
open(T + "/viewer.got", "wb").write(got)
open(T + "/viewer.up", "w").write("")
for line in os.environ.get("VIEW_SAYS", "").split("|"):   # view.py's sizes
    print(line, flush=True); time.sleep(0.4)
time.sleep(float(os.environ.get("VIEW_SECS", "1")))
if os.environ.get("FAR_ENDS"):   # wayvnc there ends, which closes the viewer's connection before far.py says why
    import signal
    os.kill(int(open(T + "/wayvnc.pid").read()), signal.SIGTERM)
    sys.exit(2)
if os.environ.get("VIEW_FAIL2"):   # view.py's own end after the screen came: an error, the far side silent
    sys.stderr.write(os.environ["VIEW_FAIL2"] + "\n"); sys.exit(2)
"""

TAILSCALE = r"""#!/bin/sh
cat "$T/tailscale.json"
"""


class Connect(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = self.tmp.name
        self.bin = os.path.join(self.t, "bin")
        self.run_dir = os.path.join(self.t, "run")
        os.makedirs(self.bin)
        os.makedirs(self.run_dir, mode=0o700)
        for name, text in (("ssh", FAKE_SSH), ("hyprctl", FAKE_HYPRCTL), ("wayvnc", FAKE_WAYVNC),
                           ("vncviewer", FAKE_VIEWER), ("tailscale", TAILSCALE)):
            self.tool(name, text)
        # Only our stand-ins and the few tools they need: not a real wayvnc or vncviewer this computer may have
        for tool in ("sh", "python3", "cat"):
            os.symlink(shutil.which(tool), os.path.join(self.bin, tool))
        # TigerVNC's vncviewer, the stand-in on PATH: not view.py, which would open a real window where GTK 3 is
        # installed (test_our_viewer_gets_a_title_and_the_socket puts the stand-in in view.py's place)
        self.env = {"PATH": self.bin, "HOME": self.t, "T": self.t, "NIGHTDRIVE_CONNECT_VIEWER": "tigervnc",
                    "XDG_RUNTIME_DIR": self.run_dir, "LANG": "C.UTF-8"}

    def tearDown(self):
        pid = self.read("wayvnc.pid")
        if pid:
            try:
                os.kill(int(pid), signal.SIGKILL)
            except OSError:
                pass
        self.tmp.cleanup()

    def tool(self, name, text):
        p = os.path.join(self.bin, name)
        with open(p, "w") as f:
            f.write(text)
        os.chmod(p, 0o755)

    def read(self, name):
        try:
            with open(os.path.join(self.t, name)) as f:
                return f.read()
        except OSError:
            return ""

    def connect(self, *args, env=None, timeout=40):
        return subprocess.run([sys.executable, "-I", CLI, *args], env=dict(self.env, **(env or {})),
                              capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)

    def assert_clean(self):
        """Nothing left on either side: wayvnc gone, both folders empty."""
        pid = self.read("wayvnc.pid")
        if pid:
            time.sleep(0.3)
            with self.assertRaises(OSError, msg="wayvnc still runs"):
                os.kill(int(pid), 0)
        for folder in ("nightdrive/connect", "nightdrive-connect"):
            d = os.path.join(self.run_dir, folder)
            self.assertEqual(sorted(set(os.listdir(d) if os.path.isdir(d) else []) - {"hosts"}), [], folder)
        hosts = os.path.join(self.run_dir, "nightdrive", "connect", "hosts")   # only the lock files stay (here.py)
        self.assertEqual([f for f in os.listdir(hosts) if not f.endswith(".lock")] if os.path.isdir(hosts) else [], [])

    def test_shares_the_focused_screen_over_sockets_and_cleans_up(self):
        r = self.connect("pc")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Closed", r.stdout)
        self.assertEqual(self.read("viewer.got"), "RFB 003.008\n")   # the viewer reached wayvnc through the tunnel
        a = eval(self.read("wayvnc.args"))   # noqa: S307 - our own stand-in's repr
        self.assertEqual(a[a.index("-o") + 1], "HDMI-A-1")
        self.assertIn("-R", a)   # the viewer's window never resizes the screen
        far = os.path.join(self.run_dir, "nightdrive-connect")
        # Its own control socket, beside VNC Display's and Companion's, and a Unix socket, no address
        self.assertTrue(a[a.index("-S") + 1].startswith(far + "/"))
        self.assertTrue(a[a.index("-u") + 1].startswith(far + "/"))
        self.assertTrue(a[a.index("-C") + 1].startswith(far + "/"))
        self.assertEqual(self.read("wayvnc.env"), "wayland-1")
        v = eval(self.read("viewer.args"))   # noqa: S307
        self.assertTrue(v[-1].startswith(os.path.join(self.run_dir, "nightdrive", "connect") + "/"))
        self.assertIn("-RemoteResize=0", v)
        self.assert_clean()
        self.assertEqual(stat.S_IMODE(os.stat(far).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.run_dir, "nightdrive", "connect")).st_mode), 0o700)

    def test_output_and_json(self):
        r = self.connect("pc", "--output", "DP-1", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        j = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual((j["output"], j["outputs"], j["ended"]), ("DP-1", ["DP-1", "HDMI-A-1"], "closed"))
        r = self.connect("pc", "--output", "DP-9")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no screen called DP-9: it has DP-1, HDMI-A-1", r.stderr)

    def ours(self, **env):
        """view.py's place taken by the stand-in: the window then has a screen of its own there (#5071)."""
        return dict(env, NIGHTDRIVE_CONNECT_VIEWER=os.path.join(self.bin, "vncviewer"))

    def shared(self):
        a = eval(self.read("wayvnc.args"))   # noqa: S307
        return a[a.index("-o") + 1]

    def test_our_window_has_a_screen_of_its_own_size(self):
        open(os.path.join(self.t, "dpmsoff"), "w").close()   # the computer's own screen: it may stay off
        r = self.connect("pc", "--json", env=self.ours(VIEW_SAYS="SIZE 1600x900@2|SIZE 9x9@2; touch pwned|x"))
        self.assertEqual(r.returncode, 0, r.stderr)
        j = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual((j["window"], j["output"]), (True, "HDMI-A-1"))
        name = self.shared()
        self.assertRegex(name, r"^HEADLESS-CONNECT-[0-9a-f]{8}$")
        rules = [ln for ln in self.read("eval.log").splitlines() if "hl.monitor(" in ln]
        self.assertTrue(all(f'output = "{name}"' in ln for ln in rules))   # never a rule for another screen
        # Right of the rightmost one (2560 + 3840 / 1.25), then at the size the window said
        self.assertIn('position = "5632x0"', rules[0])
        self.assertIn('mode = "1600x900@60", scale = 2,', rules[-1])
        self.assertNotIn('"HDMI-A-1"', self.read("dispatch.log"))
        self.assertEqual(self.read("removed.log"), name + "\n")
        self.assert_clean()

    def test_its_own_screen_when_asked_or_when_it_cant_make_one(self):
        r = self.connect("pc", "--output", "own", "--json", env=self.ours())
        j = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual((j["window"], j["output"], self.shared()), (False, "HDMI-A-1", "HDMI-A-1"), r.stderr)
        self.assertEqual(self.read("eval.log"), "")
        open(os.path.join(self.t, "nolua"), "w").close()   # a Hyprland with another config, or an older one
        r = self.connect("pc", env=self.ours())
        self.assertEqual((r.returncode, self.shared()), (0, "HDMI-A-1"), r.stderr)
        self.assertIn("its own one instead", r.stdout)
        self.assertNotIn("--own", self.read("viewer.args"))
        self.assert_clean()

    def test_a_far_side_stopped_or_failing_takes_its_screen_away(self):
        for env in ({"FAR_ENDS": "1"}, {"SSH_DIES": "3", "VIEW_SECS": "60"}):
            r = self.connect("pc", env=self.ours(**env))
            self.assertEqual(r.returncode, 0, r.stderr)
            end = time.monotonic() + 10
            while os.path.exists(os.path.join(self.t, "made")) and time.monotonic() < end:
                time.sleep(0.1)
            self.assertFalse(os.path.exists(os.path.join(self.t, "made")), env)
            self.assert_clean()

    def test_the_same_computer_again_ends_its_look_left_behind(self):
        """Its link lost, the far side waits for a heartbeat yet: the next one takes the workspace back first."""
        far = os.path.join(HERE, "far.py")
        sid = "0123abcd0123abcd"
        p = subprocess.Popen([sys.executable, far, "serve", sid, "HDMI-A-1", "desk", "1600x900@1"], env=self.env,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.assertEqual(p.stdout.readline(), "READY\n")
        base = os.path.join(self.run_dir, "nightdrive-connect", sid)
        end = time.monotonic() + 5
        while not os.path.exists(base + ".json") and time.monotonic() < end:
            time.sleep(0.05)
        with open(os.path.join(self.t, "tailscale.json"), "w") as f:
            json.dump({"Self": {"UserID": 1, "DNSName": "desk.tail.ts.net."}, "Peer": {}}, f)
        r = self.connect("pc", env=self.ours())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("stopped sharing", p.communicate(timeout=10)[0])
        removed = self.read("removed.log").split()
        self.assertEqual((len(removed), removed[0]), (2, "HEADLESS-CONNECT-0123abcd"))
        self.assert_clean()

    def test_a_far_side_killed_outright_takes_wayvnc_along(self):
        sid = "0123abcd0123abcd"
        p = subprocess.Popen([sys.executable, os.path.join(HERE, "far.py"), "serve", sid, "HDMI-A-1", "desk",
                              "1600x900@1"], env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.assertEqual(p.stdout.readline(), "READY\n")
        p.kill()
        p.communicate()
        r = self.connect("pc", env=self.ours())   # sweeps the screen left there
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read("removed.log").split()[0], "HEADLESS-CONNECT-0123abcd")
        self.assert_clean()

    def test_screen_off_is_turned_on_by_its_own_name(self):
        open(os.path.join(self.t, "dpmsoff"), "w").close()
        r = self.connect("pc")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("screen was off: turned it on", r.stdout)
        self.assertIn('monitor = "HDMI-A-1"', self.read("dispatch.log"))

    def test_ctrl_c_ends_both_sides(self):
        p = subprocess.Popen([sys.executable, "-I", CLI, "pc"], env=dict(self.env, VIEW_SECS="60"),
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        end = time.monotonic() + 20
        while not os.path.exists(os.path.join(self.t, "viewer.up")) and time.monotonic() < end:
            time.sleep(0.1)
        p.send_signal(signal.SIGINT)
        out, err = p.communicate(timeout=20)
        self.assertIn("Stopped", out, err)
        self.assert_clean()

    def test_one_window_per_computer(self):
        p = subprocess.Popen([sys.executable, "-I", CLI, "pc"], env=dict(self.env, VIEW_SECS="60"),
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            end = time.monotonic() + 20
            while not os.path.exists(os.path.join(self.t, "viewer.up")) and time.monotonic() < end:
                time.sleep(0.1)
            for args in (["PC", "--json"], ["pc", "--detach", "--json"]):   # its name in any case, and the menu's way
                r = self.connect(*args, timeout=10)
                self.assertEqual(r.returncode, 0, r.stderr)
                j = json.loads(r.stdout.strip().splitlines()[-1])
                self.assertEqual((j["opened"], j["already"]), (True, True))
            self.assertEqual(self.read("ssh.log").count("serve"), 1)   # no second session
            viewer = [ln for ln in self.read("dispatch.log").splitlines() if "pid:" in ln]
            self.assertEqual(len(viewer), 2, self.read("dispatch.log"))   # its window brought forward each time
            r = self.connect("pc", "--output", "DP-1")   # another of its screens: said, not quietly ignored
            self.assertEqual(r.returncode, 1)
            self.assertIn("HDMI-A-1 is open here already", r.stderr)
            with open(os.path.join(self.t, "tailscale.json"), "w") as f:
                json.dump({"Peer": {"a": {"DNSName": "pc.ts.net.", "OS": "linux", "Online": True},
                                    "b": {"DNSName": "lap.ts.net.", "OS": "linux", "Online": True}}}, f)
            rows = {m["name"]: m for m in json.loads(self.connect("--json").stdout)["machines"]}
            self.assertEqual((rows["pc"]["open"], rows["lap"]["open"]), (True, False))   # ✕ on its row
            self.assertIs(rows["pc"]["connecting"], False)   # its window is there
            r = self.connect("close", "pc", "--json", timeout=20)   # Close: the session ends on both sides
            self.assertEqual(json.loads(r.stdout), {"closed": "pc"}, r.stderr)
            out, _ = p.communicate(timeout=20)
            self.assertIn("Stopped", out)
        finally:
            if p.poll() is None:
                p.send_signal(signal.SIGINT)
                p.communicate(timeout=20)
        self.assert_clean()   # its claim gone too
        self.assertIn("has no window here", self.connect("close", "pc").stderr)
        r = self.connect("pc")   # and the next one opens as before
        self.assertIn("Closed", r.stdout, r.stderr)

    def test_a_killed_session_never_blocks_the_next(self):
        p = subprocess.Popen([sys.executable, "-I", CLI, "pc"], env=dict(self.env, VIEW_SECS="60"),
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.monotonic() + 20
        while not os.path.exists(os.path.join(self.t, "viewer.up")) and time.monotonic() < end:
            time.sleep(0.1)
        p.kill()   # no ending of its own: its record stays, its lock goes with it
        p.wait()
        r = self.connect("pc")
        self.assertIn("Closed", r.stdout, r.stderr)

    def test_a_session_still_starting_or_an_old_record_are_told_apart(self):
        hosts = os.path.join(self.run_dir, "nightdrive", "connect", "hosts")
        os.makedirs(hosts, mode=0o700)
        # A record left by a killed session (its pid not the lock's holder): the next connect opens all the same
        with open(os.path.join(hosts, "pc.json"), "w") as f:
            json.dump({"pid": os.getpid(), "output": "HDMI-A-1", "view": os.getpid()}, f)
        r = self.connect("pc")
        self.assertIn("Closed", r.stdout, r.stderr)
        # The lock held, its record not written yet: that session is starting, and no second one starts
        code = ("import fcntl, os, time; fd = os.open(%r, os.O_RDWR | os.O_CREAT); fcntl.flock(fd, fcntl.LOCK_EX);"
                "print('held', flush=True); time.sleep(30)") % os.path.join(hosts, "pc.lock")
        p = subprocess.Popen([sys.executable, "-I", "-c", code], stdout=subprocess.PIPE, text=True)
        try:
            p.stdout.readline()
            serves = self.read("ssh.log").count("serve")
            r = self.connect("pc", "--json")
            self.assertEqual(json.loads(r.stdout)["already"], True, r.stderr)
            self.assertEqual(self.read("ssh.log").count("serve"), serves)
        finally:
            p.kill()
            p.wait()

    def test_two_at_once_open_one(self):
        import here   # noqa: E402 - beside lib
        folder = os.path.join(self.t, "claims")
        os.makedirs(folder)
        code = ("import sys; sys.path.insert(0, %r); import here, time; r = here.claim(%r, 'pc');"
                "print('mine' if r is None else 'theirs', flush=True); time.sleep(1.5)") % (HERE, folder)
        ps = [subprocess.Popen([sys.executable, "-I", "-c", code], stdout=subprocess.PIPE, text=True) for _ in range(6)]
        got = sorted(p.communicate(timeout=20)[0].strip() for p in ps)
        self.assertEqual(got, ["mine"] + ["theirs"] * 5)
        self.assertIsNone(here.running(folder, "pc"))   # all ended: free again

    def test_lost_link_ends_the_viewer(self):
        r = self.connect("pc", env={"VIEW_SECS": "60", "SSH_DIES": "3"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Lost the link to pc", r.stdout)
        self.assert_clean()

    def test_our_viewer_gets_a_title_and_the_socket(self):
        r = self.connect("pc", env=self.ours())
        self.assertEqual(r.returncode, 0, r.stderr)
        v = eval(self.read("viewer.args"))   # noqa: S307
        self.assertEqual(v[:2], ["--title", "pc"])   # a screen of its own: none of its screens' names
        self.assertRegex(v[v.index("--own") + 1], r"^\d+x\d+@1$")
        r = self.connect("pc", "--output", "own", env=self.ours())
        self.assertEqual(r.returncode, 0, r.stderr)
        v = eval(self.read("viewer.args"))   # noqa: S307
        self.assertEqual(v[:2], ["--title", "pc · HDMI-A-1"])   # two screens there: which one
        # its scale from the far screen's own (#5065): auto by default
        self.assertEqual(v[2:8], ["--scale", "auto", "--far-scale", "1.25", "--name", "pc"])
        self.assertTrue(v[-1].startswith(os.path.join(self.run_dir, "nightdrive", "connect") + "/"))
        self.assertIn("--packed", v)   # farpack.py's socket there, which packs what wayvnc says
        self.assertTrue(re.search(r"\.sock:/\S+\.zst'", self.read("ssh.log")), "the tunnel goes to it")
        self.assertEqual(self.read("viewer.got"), "RFB 003.008\n")
        self.assert_clean()

    def test_stats_are_shown_as_they_come(self):
        says = {"VIEW_SAYS": "STATS 58 fps, 90 Mb/s|"}
        r = self.connect("pc", "--stats", env=self.ours(**says))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("\n58 fps, 90 Mb/s\n", r.stdout)
        self.assertIn("--stats", eval(self.read("viewer.args")))   # noqa: S307
        a = eval(self.read("wayvnc.args"))   # noqa: S307
        self.assertEqual(a[a.index("-f") + 1], "60")   # wayvnc's own ceiling is 30
        self.assert_clean()

    def test_a_scale_given_is_remembered_for_that_computer(self):
        env = {"NIGHTDRIVE_CONNECT_VIEWER": os.path.join(self.bin, "vncviewer")}
        r = self.connect("pc", "--scale", "1.50", env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(eval(self.read("viewer.args"))[2:4], ["--scale", "1.5"])   # noqa: S307
        r = self.connect("pc", env=env)
        self.assertEqual(eval(self.read("viewer.args"))[2:4], ["--scale", "1.5"])   # noqa: S307
        r = self.connect("pc", "--scale", "huge", env=env)
        self.assertEqual(r.returncode, 1)
        self.assertIn("--scale: a scale is auto, fit or a number", r.stderr)
        self.assert_clean()

    def test_the_far_side_ending_is_said_not_the_viewer_failing(self):
        # view.py exits 2 when the connection closes from there; far.py's EXIT comes a moment later and says why
        r = self.connect("pc", env={"NIGHTDRIVE_CONNECT_VIEWER": os.path.join(self.bin, "vncviewer"),
                                    "FAR_ENDS": "1"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("pc ended it", r.stdout)
        self.assertNotIn("viewer stopped", r.stdout + r.stderr)
        self.assert_clean()

    def test_our_viewers_own_reason_is_kept(self):
        r = self.connect("pc", env={"NIGHTDRIVE_CONNECT_VIEWER": os.path.join(self.bin, "vncviewer"),
                                    "VIEW_FAIL2": "Unsupported encoding 99"})
        self.assertEqual(r.returncode, 1)
        self.assertIn("pc closed the connection (Unsupported encoding 99)", r.stderr)
        self.assert_clean()

    def test_viewer_choice(self):
        env = dict(os.environ)
        try:
            os.environ["NIGHTDRIVE_CONNECT_VIEWER"] = ""
            os.environ["PATH"] = self.bin
            if lib.has_gtk():
                self.assertEqual(lib.viewer("pc")[-3:], [lib.VIEW, "--title", "pc"])
            else:   # TigerVNC's, at the screen's own size
                self.assertIn("-RemoteResize=0", lib.viewer("pc"))
            os.remove(os.path.join(self.bin, "vncviewer"))
            os.environ["NIGHTDRIVE_CONNECT_VIEWER"] = "tigervnc"
            with self.assertRaisesRegex(lib.ConnectError, "sudo dnf install gtk3"):
                lib.viewer("pc")
        finally:
            os.environ.clear()
            os.environ.update(env)

    def test_errors_are_one_line_saying_what_to_do(self):
        cases = [("down", "down doesn't answer"), ("denied", "run `ssh denied` once by hand")]
        for host, want in cases:
            r = self.connect(host)
            self.assertEqual(r.returncode, 1)
            self.assertIn(want, r.stderr)
            self.assertEqual(len(r.stderr.strip().splitlines()), 1, r.stderr)
        open(os.path.join(self.t, "nodesktop"), "w").close()
        r = self.connect("pc")
        self.assertIn("Nobody is logged in to pc's desktop", r.stderr)
        os.remove(os.path.join(self.t, "nodesktop"))
        os.remove(os.path.join(self.bin, "wayvnc"))
        self.assertIn("pc has no wayvnc: run `nightdrive update` there", self.connect("pc").stderr)

    def test_a_refused_forward_or_a_failed_viewer_is_said(self):
        r = self.connect("pc", env={"FWD_REFUSED": "1"})
        self.assertEqual(r.returncode, 1)
        self.assertIn("AllowStreamLocalForwarding is off", r.stderr)
        self.assert_clean()

    def test_a_far_failure_is_said_at_once(self):
        # Its folder taken by a file: far.py fails with a traceback, no EXIT line, and ssh ends
        open(os.path.join(self.run_dir, "nightdrive-connect"), "w").close()
        start = time.monotonic()
        r = self.connect("pc")
        self.assertEqual(r.returncode, 1)
        self.assertLess(time.monotonic() - start, 10)

    def test_a_screen_name_from_the_far_end_is_checked_too(self):
        open(os.path.join(self.t, "badname"), "w").close()
        r = self.connect("pc")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Its screen's name", r.stderr)
        self.assertEqual(self.read("ssh.log").count("serve"), 0)

    def test_no_viewer_asks_nothing_of_the_other_computer(self):
        os.remove(os.path.join(self.bin, "vncviewer"))
        r = self.connect("pc", "--json")
        self.assertEqual(r.returncode, 1)
        self.assertIn("sudo dnf install gtk3", json.loads(r.stdout)["error"])
        self.assertEqual(self.read("ssh.log"), "")

    def test_a_learned_machine_that_is_off_is_offered_a_wake(self):
        os.makedirs(os.path.join(self.t, ".config", "nightdrive"))
        with open(os.path.join(self.t, ".config", "nightdrive", "wake.json"), "w") as f:
            json.dump({"machines": {"down": {"mac": "9c:6b:00:2a:21:3e", "ip": "192.0.2.5"}}}, f)
        r = self.connect("down")   # stdin isn't a terminal: no question, the way to say yes instead
        self.assertIn("wake it with --wake", r.stderr)

    def test_names_never_become_options_or_commands(self):
        for args in (["-oProxyCommand=touch x"], ["pc", "--output", "x;touch pwned"], ["a b"]):
            r = self.connect(*args)
            self.assertNotEqual(r.returncode, 0)
            self.assertEqual(self.read("ssh.log"), "", args)
        # The line the far shell reads: a fixed text, the base64 alphabet and checked names only
        line = lib.far_command("serve", "0123abcd0123abcd", "HDMI-A-1", "-", "2400x1400@1.25")
        _, boot, rest = line.split("'")
        self.assertRegex(boot, r"^import base64,sys;[A-Za-z0-9_.,;=()\[\]\"]+$")   # nothing a shell reads inside '…'
        self.assertRegex(rest, r"^( [A-Za-z0-9+/=]+){3} serve 0123abcd0123abcd HDMI-A-1 - 2400x1400@1\.25$")
        self.assertLess(len(line), 128 * 1024)   # one argument of the far sshd's `sh -c`: the kernel's most

    def test_list_is_your_own_computers(self):
        with open(os.path.join(self.t, "tailscale.json"), "w") as f:
            json.dump({"Self": {"UserID": 1}, "Peer": {
                "a": {"DNSName": "pc.tail.ts.net.", "OS": "linux", "Online": True, "UserID": 1, "TailscaleIPs": ["100.1.1.1"]},
                "b": {"DNSName": "iphone.tail.ts.net.", "OS": "iOS", "Online": True, "UserID": 1},
                "c": {"DNSName": "laptop.tail.ts.net.", "OS": "linux", "Online": False, "UserID": 1},
                "d": {"DNSName": "theirs.tail.ts.net.", "OS": "linux", "Online": True, "UserID": 2}}}, f)
        os.makedirs(os.path.join(self.t, ".config", "nightdrive"))
        with open(os.path.join(self.t, ".config", "nightdrive", "wake.json"), "w") as f:
            json.dump({"machines": {"laptop": {"mac": "9c:6b:00:2a:21:3e"}}}, f)
        rows = {r["name"]: r for r in json.loads(self.connect("--json").stdout)["machines"]}
        self.assertEqual(set(rows), {"pc", "iphone", "laptop"})
        self.assertEqual([rows[n]["connect"] for n in ("pc", "iphone", "laptop")], [True, False, False])
        self.assertTrue(rows["laptop"]["wake"])
        self.assertIn("off, can wake", self.connect().stdout)


if __name__ == "__main__":
    unittest.main()
