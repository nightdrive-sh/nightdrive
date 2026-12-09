#!/usr/bin/env python3
"""nightdrive wake (#4826): `.github/ci/check.py --test config/wake/wake_test.py`. The magic packet's bytes; learn's
reading of a machine (a wired card before Wi-Fi, wake-on-lan and the command to turn it on, the router's MAC); the
file (mode 600, others' keys kept); and the command end to end with a fake ssh on PATH: the packet sent here at home
and through the helper away (the helper's command line really run by sh, so its quoting is tested) arrives on a UDP
port of 127.0.0.1, and the wait ends when a TCP port there starts answering. Nothing leaves this computer."""

import json
import os
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import learn  # noqa: E402
import packet  # noqa: E402
import route  # noqa: E402
import store  # noqa: E402

MAC = "9c:6b:00:2a:21:3e"
ROUTER = "60:22:32:7a:d7:d3"

# What REMOTE_SCRIPT prints on a desktop with a cable and Wi-Fi on the same LAN, Wi-Fi holding the default route
ADDR = [
    {"ifname": "lo", "address": "00:00:00:00:00:00",
     "addr_info": [{"family": "inet", "local": "127.0.0.1", "prefixlen": 8, "scope": "host"}]},
    {"ifname": "wlp0s20f3", "address": "aa:bb:cc:dd:ee:01",
     "addr_info": [{"family": "inet", "local": "192.168.1.176", "prefixlen": 24, "broadcast": "192.168.1.255",
                    "scope": "global"}]},
    {"ifname": "enp110s0", "address": MAC.upper(),
     "addr_info": [{"family": "inet", "local": "192.168.1.175", "prefixlen": 24, "broadcast": "192.168.1.255",
                    "scope": "global"}]},
    {"ifname": "tailscale0", "address": "",
     "addr_info": [{"family": "inet", "local": "100.100.151.23", "prefixlen": 32, "scope": "global"}]},
]
ROUTES = [{"dst": "default", "gateway": "192.168.1.1", "dev": "wlp0s20f3", "metric": 600},
          {"dst": "default", "gateway": "192.168.1.1", "dev": "enp110s0", "metric": 100}]
NEIGH = [{"dst": "192.168.1.1", "dev": "enp110s0", "lladdr": ROUTER, "state": ["REACHABLE"]}]
LINKS = "lo\t772\t0\t0\nwlp0s20f3\t1\t1\t1\nenp110s0\t1\t0\t1\ntailscale0\t65534\t0\t0"


def remote_out(wol="magic", addr=ADDR, links=LINKS, end=True):
    return (f"@@addr\n{json.dumps(addr)}\n@@route\n{json.dumps(ROUTES)}\n@@neigh\n{json.dumps(NEIGH)}\n"
            f"@@links\n{links}\n@@wol\nenp110s0\tuuid-1\t{wol}\n" + ("@@end\n" if end else ""))


FAKE_SSH = r"""#!/usr/bin/env python3
import json, os, subprocess, sys
args = sys.argv[1:]
if "-G" in args:
    print("hostname " + os.environ["FAKE_SSH_HOST"]); print("port " + os.environ["FAKE_SSH_PORT"]); sys.exit(0)
i = args.index("--")
host, cmd = args[i + 1], " ".join(args[i + 2:])
with open(os.environ["FAKE_SSH_LOG"], "a") as f:
    f.write(json.dumps({"host": host, "cmd": cmd}) + "\n")
if os.environ.get("FAKE_SSH_FAIL"):
    print("ssh: connect to host " + host + ": Connection timed out", file=sys.stderr); sys.exit(255)
if cmd == "sh -s":
    sys.stdin.read(); print(open(os.environ["FAKE_SSH_LEARN"]).read(), end=""); sys.exit(0)
if "/proc/net/arp" in cmd:
    print(os.environ.get("FAKE_SSH_ARP", "")); sys.exit(0)
sys.exit(subprocess.run(["sh", "-c", cmd]).returncode)   # the helper's send, as its shell would run it
"""


def free_port(kind=socket.SOCK_STREAM):
    with socket.socket(socket.AF_INET, kind) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Parts(unittest.TestCase):
    def test_magic_packet(self):
        p = packet.magic("9C-6B-00-2A-21-3E")
        self.assertEqual(len(p), 102)
        self.assertEqual(p[:6], b"\xff" * 6)
        self.assertEqual(p[6:12], bytes.fromhex("9c6b002a213e"))
        self.assertEqual(p[6:], p[6:12] * 16)

    def test_bad_mac_and_address(self):
        for bad in ("", "9c:6b:00:2a:21", "zz:6b:00:2a:21:3e", "00:00:00:00:00:00", "9c6b002a213e; rm -rf /"):
            with self.assertRaises(packet.PacketError):
                packet.norm_mac(bad)
        for bad in ("", "192.168.1", "1.2.3.4 x", "$(reboot)"):
            with self.assertRaises(packet.PacketError):
                packet.check_addr(bad)

    def test_names(self):
        self.assertEqual(store.check_name(" nightdrive-pc "), "nightdrive-pc")
        for bad in ("-oProxyCommand=touch x", "a b", "pc;id", "", "x" * 64):
            with self.assertRaises(store.WakeError):
                store.check_name(bad)

    def test_learn_takes_the_wired_card(self):
        f = learn.parse(remote_out())
        self.assertEqual((f["iface"], f["mac"], f["ip"], f["prefix"], f["broadcast"]),
                         ("enp110s0", MAC, "192.168.1.175", 24, "192.168.1.255"))
        self.assertEqual(f["gateway_mac"], ROUTER)
        self.assertTrue(learn.wol_on(f))

    def test_learn_wol_off_gives_the_command(self):
        f = learn.parse(remote_out(wol="default"))
        self.assertFalse(learn.wol_on(f))
        self.assertEqual(learn.fix_command(f), "sudo nmcli connection modify uuid-1 802-3-ethernet.wake-on-lan magic"
                                               " && sudo nmcli device reapply enp110s0")

    def test_learn_without_a_cable(self):
        with self.assertRaises(store.WakeError):
            learn.parse(remote_out(links=LINKS.replace("enp110s0\t1\t0\t1", "enp110s0\t1\t0\t0")))
        with self.assertRaises(store.WakeError):
            learn.parse(remote_out(end=False))
        f = learn.parse(remote_out(links=""), iface="wlp0s20f3")   # asked for by name, it is taken
        self.assertEqual(f["iface"], "wlp0s20f3")

    def test_home_by_router(self):
        m = {"mac": MAC, "ip": "192.168.1.175", "prefix": 24, "gateway_mac": ROUTER}
        os.environ[route.GATEWAY_ENV] = ROUTER.upper()
        try:
            self.assertTrue(route.is_home(m))
            os.environ[route.GATEWAY_ENV] = "e0:63:da:21:96:f2"
            self.assertFalse(route.is_home(m))
            os.environ[route.ADDRS_ENV] = "100.1.2.3 192.168.1.20"
            self.assertTrue(route.is_home(dict(m, gateway_mac="")))   # no router learned: the subnet
        finally:
            os.environ.pop(route.GATEWAY_ENV, None)
            os.environ.pop(route.ADDRS_ENV, None)

    def test_wait_gives_up(self):
        t = [0]
        orig = route.answers
        route.answers = lambda targets, timeout=1.5: t[0] >= 5
        try:
            self.assertEqual(route.wait([], 10, clock=lambda: t[0], sleep=lambda s: t.__setitem__(0, t[0] + 1)), 5)
        finally:
            route.answers = orig
        t[0] = 0
        route.answers = lambda targets, timeout=1.5: False
        try:
            self.assertIsNone(route.wait([], 3, clock=lambda: t[0], sleep=lambda s: t.__setitem__(0, t[0] + 1)))
        finally:
            route.answers = orig


class Command(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        os.makedirs(f"{d}/bin")
        with open(f"{d}/bin/ssh", "w") as f:
            f.write(FAKE_SSH)
        os.chmod(f"{d}/bin/ssh", 0o755)
        with open(f"{d}/learn.out", "w") as f:
            f.write(remote_out())
        self.udp_port, self.tcp_port = free_port(socket.SOCK_DGRAM), free_port()
        self.log = f"{d}/ssh.log"
        self.env = {"HOME": d, "PATH": f"{d}/bin:" + os.environ.get("PATH", "/usr/bin:/bin"),
                    "FAKE_SSH_HOST": "127.0.0.1", "FAKE_SSH_PORT": str(self.tcp_port), "FAKE_SSH_LOG": self.log,
                    "FAKE_SSH_LEARN": f"{d}/learn.out", packet.PORT_ENV: str(self.udp_port),
                    route.GATEWAY_ENV: ROUTER, route.ADDRS_ENV: "10.0.0.2"}
        self.file = os.path.join(d, ".config/nightdrive/wake.json")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args, **env):
        p = subprocess.run([sys.executable, os.path.join(HERE, "cli.py"), *args], capture_output=True, text=True,
                           env=dict(self.env, **env), timeout=30)
        data = json.loads(p.stdout.strip().splitlines()[-1]) if "--json" in args and p.stdout.strip() else None
        return p.returncode, data, p

    def put(self, **extra):
        os.makedirs(os.path.dirname(self.file), exist_ok=True)
        m = {"mac": MAC, "ip": "127.0.0.1", "prefix": 8, "broadcast": "127.0.0.1", "gateway_mac": ROUTER}
        m.update(extra)
        with open(self.file, "w") as f:
            json.dump({"machines": {"pc": m}, "later": {"kept": True}}, f)

    def listen(self, answer=True):
        """A UDP socket for the packet; once it arrives, a TCP port that answers as a woken machine's ssh."""
        u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        u.bind(("127.0.0.1", self.udp_port))
        u.settimeout(15)
        got = []

        def serve():
            try:
                got.append(u.recv(200))
                while True:   # the repeats
                    u.settimeout(0.5)
                    got.append(u.recv(200))
            except OSError:
                pass
            if got and answer:
                t = socket.socket()
                t.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                t.bind(("127.0.0.1", self.tcp_port))
                t.listen()
                self.addCleanup(t.close)
            u.close()
        th = threading.Thread(target=serve, daemon=True)
        th.start()
        return got

    def ssh_calls(self):
        try:
            with open(self.log) as f:
                return [json.loads(line) for line in f]
        except FileNotFoundError:
            return []

    def test_learn_with_helper(self):
        rc, data, p = self.run_cli("learn", "pc", "--via", "ha", "--json", FAKE_SSH_ARP=MAC)
        self.assertEqual(rc, 0, p.stderr)
        self.assertEqual((data["via"], data["wol"], data["machine"]["mac"]), ("ha", True, MAC))
        self.assertEqual(stat.S_IMODE(os.stat(self.file).st_mode), 0o600)
        self.assertEqual([c["host"] for c in self.ssh_calls()], ["pc", "ha"])
        rc, data, _ = self.run_cli("learn", "pc", "--json", FAKE_SSH_ARP=MAC)   # the helper is kept, checked again
        self.assertEqual((rc, data["via"]), (0, "ha"))

    def test_learn_helper_not_on_the_network(self):
        rc, data, _ = self.run_cli("learn", "pc", "--via", "ha", "--json", FAKE_SSH_ARP="")
        self.assertEqual(rc, 1)
        self.assertEqual(data["via"], "")
        self.assertIn("doesn't see", data["via_error"])
        self.assertIn("pc", json.load(open(self.file))["machines"])   # learned, without the helper

    def test_learn_unreachable(self):
        rc, data, p = self.run_cli("learn", "pc", "--json", FAKE_SSH_FAIL="1")
        self.assertEqual(rc, 1)
        self.assertIn("ssh pc failed", data["error"])
        self.assertFalse(os.path.exists(self.file))

    def test_wake_at_home(self):
        self.put(via="ha")
        got = self.listen()
        rc, data, p = self.run_cli("pc", "--json", "--timeout", "20")
        self.assertEqual(rc, 0, p.stderr)
        self.assertEqual((data["route"], data["sent"], data["awake"], data["already"]), ("direct", True, True, False))
        self.assertEqual(got[0], packet.magic(MAC))
        self.assertEqual(len(got), packet.REPEAT)
        self.assertEqual(self.ssh_calls(), [])   # the helper isn't needed at home
        self.assertEqual(json.load(open(self.file))["later"], {"kept": True})

    def test_wake_away_through_the_helper(self):
        self.put(via="ha")
        got = self.listen()
        rc, data, p = self.run_cli("pc", "--json", "--timeout", "20", **{route.GATEWAY_ENV: "e0:63:da:21:96:f2"})
        self.assertEqual(rc, 0, p.stderr)
        self.assertEqual((data["route"], data["via"], data["awake"]), ("via", "ha", True))
        self.assertEqual(got[0], packet.magic(MAC))
        self.assertEqual(self.ssh_calls()[0]["host"], "ha")

    def test_away_without_helper(self):
        self.put()
        rc, data, _ = self.run_cli("pc", "--json", **{route.GATEWAY_ENV: ""})
        self.assertEqual(rc, 1)
        self.assertIn("--via HOST", data["error"])

    def test_no_answer(self):
        self.put()
        got = self.listen(answer=False)
        rc, data, _ = self.run_cli("pc", "--json", "--timeout", "1")
        self.assertEqual(rc, 2)
        self.assertEqual((data["sent"], data["awake"]), (True, False))
        self.assertTrue(got)

    def test_already_awake(self):
        self.put()
        t = socket.socket()
        t.bind(("127.0.0.1", self.tcp_port))
        t.listen()
        self.addCleanup(t.close)
        rc, data, _ = self.run_cli("pc", "--json")
        self.assertEqual((rc, data["already"], data["sent"]), (0, True, False))

    def test_unknown_list_forget(self):
        rc, data, _ = self.run_cli("nas", "--json")
        self.assertEqual(rc, 1)
        self.assertIn("wake learn nas", data["error"])
        rc, data, _ = self.run_cli("-oProxyCommand=x", "--json")
        self.assertNotEqual(rc, 0)
        self.put(via="ha")
        rc, data, _ = self.run_cli("list", "--json")
        self.assertEqual([(m["name"], m["via"], m["home"]) for m in data["machines"]], [("pc", "ha", True)])
        rc, data, _ = self.run_cli("forget", "PC", "--json")
        self.assertEqual((rc, data["name"]), (0, "pc"))
        self.assertEqual(json.load(open(self.file)), {"machines": {}, "later": {"kept": True}})


if __name__ == "__main__":
    unittest.main()
