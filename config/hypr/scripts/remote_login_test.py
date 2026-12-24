#!/usr/bin/env python3
"""remote-login (#1741): no network is trusted by itself, and a trusted cable holds only behind the router it was
allowed at. nmcli, ip, firewall-cmd, systemctl and notify-send are stand-ins in PATH over a state folder, so nothing
touches the real network or firewall; notify-send answers with $ANSWER and logs its question."""
import fcntl
import json
import os
import subprocess
import tempfile
import time
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "remote-login")
ZONE = "nightdrive-home"
DEFAULT = "FedoraWorkstation"

# State: conns.json {uuid: {type, dev, name, zone}}, mac (the gateway's now), monitor (nmcli monitor's lines)
NMCLI = r'''#!/usr/bin/env python3
import json, os, sys
st = os.environ["FAKE"]; path = os.path.join(st, "conns.json")
conns = json.load(open(path)); a = sys.argv[1:]
def save(): json.dump(conns, open(path, "w"))
if a[0] == "monitor":
    try: os.rename(os.path.join(st, "monitor"), os.path.join(st, "seen"))
    except FileNotFoundError:      # started again after its end (#5926), now with nothing to say
        open(os.path.join(st, "again"), "w").close(); os.execvp("sleep", ["sleep", "0.5"])
    print(open(os.path.join(st, "seen")).read(), end=""); sys.exit(0)
if a[:2] == ["connection", "modify"]:
    conns[a[2]]["zone"] = a[4]; save(); sys.exit(0)
if a[:2] == ["device", "reapply"]: sys.exit(0)
if a[:4] == ["-t", "-f", "TYPE,UUID", "connection"]:
    kinds = {"wifi": "802-11-wireless", "ethernet": "802-3-ethernet"}
    for u, c in conns.items(): print(kinds[c["type"]] + ":" + u)
    sys.exit(0)
if a[0] == "-g" and a[2:4] == ["connection", "show"]:
    c = conns[a[4]]
    print({"connection.zone": c["zone"], "GENERAL.DEVICES": c["dev"], "connection.id": c["name"],
           "connection.type": {"wifi": "802-11-wireless", "ethernet": "802-3-ethernet"}[c["type"]]}[a[1]]); sys.exit(0)
if a[0] == "-g" and a[2:4] == ["device", "show"]:
    u, c = next((u, c) for u, c in conns.items() if c["dev"] == a[4])
    print(c["type"]); print(u); print(c["name"]); sys.exit(0)
sys.exit(2)
'''
IP = r'''#!/bin/bash
case "$*" in
  *"route show default"*) echo "default via 10.0.0.1 proto dhcp metric 100" ;;
  *"neigh show"*) echo "10.0.0.1 lladdr $(cat "$FAKE/mac") REACHABLE" ;;
esac
'''
FIREWALL = f'''#!/bin/bash
case "$*" in --get-default-zone) echo {DEFAULT} ;; *--query-service=ssh*) exit 1 ;; *--get-zones*) echo {ZONE} ;; esac
exit 0
'''
NOTIFY = '''#!/bin/bash
echo "$*" >> "$FAKE/asked"
echo "${ANSWER:-}"
'''


class RemoteLogin(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.st = self.tmp.name
        bin_ = os.path.join(self.st, "bin"); os.mkdir(bin_)
        for name, body in (("nmcli", NMCLI), ("ip", IP), ("firewall-cmd", FIREWALL), ("notify-send", NOTIFY),
                           ("systemctl", "#!/bin/bash\nexit 0\n"), ("ping", "#!/bin/bash\nexit 0\n")):
            p = os.path.join(bin_, name)
            with open(p, "w") as f: f.write(body)
            os.chmod(p, 0o755)
        self.env = {"PATH": bin_ + ":/usr/bin:/bin", "HOME": self.st, "FAKE": self.st,
                    "XDG_RUNTIME_DIR": self.st, "XDG_STATE_HOME": os.path.join(self.st, "state")}
        self.conns({})
        self.mac("aa:aa:aa:aa:aa:aa")

    def tearDown(self):
        self.tmp.cleanup()

    def conns(self, c):
        with open(os.path.join(self.st, "conns.json"), "w") as f: json.dump(c, f)

    def zone(self, uuid):
        return json.load(open(os.path.join(self.st, "conns.json")))[uuid]["zone"]

    def mac(self, m):
        with open(os.path.join(self.st, "mac"), "w") as f: f.write(m)

    def run_(self, *args, answer=""):
        return subprocess.run([SCRIPT, *args], env={**self.env, "ANSWER": answer}, capture_output=True, text=True,
                              timeout=20)

    def watch(self, dev, answer=""):
        with open(os.path.join(self.st, "monitor"), "w") as f: f.write(f"{dev}: connected\n")
        again = os.path.join(self.st, "again")
        if os.path.exists(again): os.remove(again)
        p = subprocess.Popen([SCRIPT, "watch"], env={**self.env, "ANSWER": answer, "NIGHTDRIVE_REMOTE_LOGIN_RETRY": "0.1"},
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # nmcli's end isn't the watcher's: it listens again, and only then is every line before it handled
        self.assertTrue(self.wait(lambda: os.path.exists(again)), "nmcli monitor wasn't started again")
        p.kill(); p.wait()
        with open(os.path.join(self.env["XDG_RUNTIME_DIR"], "remote-login-watch.lock")) as f:
            fcntl.flock(f, fcntl.LOCK_EX)      # its reading half goes once that monitor ends: the next watch needs the lock

    def asked(self):
        p = os.path.join(self.st, "asked")
        return open(p).read().splitlines() if os.path.exists(p) else []

    def wait(self, cond):
        # The question runs in the background: give it a moment
        for _ in range(100):
            if cond(): return True
            time.sleep(0.05)
        return False

    def test_cable_behind_the_same_router_stays_trusted(self):
        self.conns({"w1": {"type": "ethernet", "dev": "eth0", "name": "Wired connection 1", "zone": ""}})
        self.assertEqual(self.run_("allow", "w1").returncode, 0)
        self.assertEqual(self.zone("w1"), ZONE)
        self.watch("eth0")
        time.sleep(0.3)
        self.assertEqual(self.zone("w1"), ZONE)
        self.assertEqual(self.asked(), [])

    def test_cable_behind_another_router_asks_again(self):
        self.conns({"w1": {"type": "ethernet", "dev": "eth0", "name": "Wired connection 1", "zone": ""}})
        self.run_("allow", "w1")
        self.mac("bb:bb:bb:bb:bb:bb")
        self.watch("eth0", answer="deny")
        self.assertTrue(self.wait(lambda: self.asked()))
        self.assertIn("Wired connection 1", self.asked()[0])
        self.assertTrue(self.wait(lambda: self.zone("w1") == DEFAULT))

    def test_allowed_again_keeps_the_new_router(self):
        self.conns({"w1": {"type": "ethernet", "dev": "eth0", "name": "Wired connection 1", "zone": ZONE}})
        self.watch("eth0", answer="allow")   # trusted before #1741, no router kept: asks once
        self.assertTrue(self.wait(lambda: self.asked()))
        self.assertTrue(self.wait(lambda: os.path.exists(os.path.join(self.st, "state/nightdrive/remote-login-gateways"))))
        self.assertEqual(self.zone("w1"), ZONE)
        open(os.path.join(self.st, "asked"), "w").close()
        self.watch("eth0")
        time.sleep(0.3)
        self.assertEqual(self.asked(), [])

    def test_trusted_wifi_is_not_asked(self):
        self.conns({"h": {"type": "wifi", "dev": "wlan0", "name": "Home", "zone": ZONE}})
        self.watch("wlan0")
        time.sleep(0.3)
        self.assertEqual(self.asked(), [])

    def test_on_trusts_nothing_and_asks(self):
        self.conns({"c": {"type": "wifi", "dev": "wlan0", "name": "Cafe", "zone": ""},
                    "h": {"type": "wifi", "dev": "wlan1", "name": "Home", "zone": ZONE}})
        r = self.run_("on", answer="deny")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.wait(lambda: self.zone("c") == DEFAULT))
        self.assertEqual(len(self.asked()), 1)
        self.assertIn("Cafe", self.asked()[0])
        self.assertEqual(self.zone("h"), ZONE)


if __name__ == "__main__":
    unittest.main()
