"""Tests for hypr/scripts/network-connect (`network connect`, `network back`): joining a Wi-Fi network for Claude's
network_connect and network_join (#5542), the keep card's way back and the undo.

A fake nmcli keeps the radio, the saved profiles and the networks in range in a JSON file, and a stand-in for
keep.py answers as the user would, so nothing touches the user's real networks or puts a card on their screen.
"""
import json
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "network")

# State: {radio, profiles: [{uuid, ssid, active, ts, psk}], air: [{ssid, security, password}]}; changes go to
# $FAKE.log. `device wifi connect` adds a profile, as nmcli does, and drops it again when the password is wrong.
FAKE_NMCLI = r"""#!/usr/bin/python3 -I
import json, os, sys
path = os.environ["FAKE"]
st = json.load(open(path))
def log(t): open(path + ".log", "a").write(t + "\n")
def save(): json.dump(st, open(path, "w"))
args, fields, escape, ask = sys.argv[1:], None, True, False
while args and args[0].startswith("-"):
    a = args.pop(0)
    if a == "-e": escape = args.pop(0) != "no"
    elif a in ("-g", "-f"): fields = args.pop(0)
    elif a == "--wait": args.pop(0)
    elif a == "--ask": ask = True
    elif a == "-s": pass
def esc(v): return v.replace("\\", "\\\\").replace(":", "\\:") if escape else v
def prof(uuid): return next((p for p in st["profiles"] if p["uuid"] == uuid), None)
def up(p):
    for q in st["profiles"]: q["active"] = False
    p["active"] = True
if args == ["general"]:
    print("connected")
elif args == ["radio", "wifi"]:
    print("enabled" if st["radio"] else "disabled")
elif args[:2] == ["radio", "wifi"]:
    st["radio"] = args[2] == "on"
    if not st["radio"]:
        for p in st["profiles"]: p["active"] = False
    log("radio " + args[2])
elif args[:2] == ["connection", "show"] and args[2:3] == ["uuid"]:
    p = prof(args[3])
    if not p: sys.exit(10)
    print(esc(p.get("psk", "")) if fields == "802-11-wireless-security.psk" else esc(p["ssid"]))
elif args[:2] == ["connection", "show"]:
    for p in st["profiles"]:
        if "--active" in args and not (p["active"] and st["radio"]): continue
        row = {"UUID": p["uuid"], "TYPE": "802-11-wireless", "TIMESTAMP": str(p.get("ts", 0))}
        print(":".join(row[f] for f in fields.split(",")))
elif args[:3] == ["device", "wifi", "list"]:
    if st["radio"]:
        for n in st["air"]: print(esc(n["ssid"]) + ":" + (n["security"] or "--"))
elif args[:3] == ["device", "wifi", "connect"]:
    ssid = args[3]
    pw = sys.stdin.read().rstrip("\n") if ask else ""
    net = next((n for n in st["air"] if n["ssid"] == ssid), None)
    if not st["radio"] or not net:
        print("Error: No network with SSID '%s' found." % ssid, file=sys.stderr); sys.exit(10)
    if net["security"] and pw != net["password"]:
        print("Error: Connection activation failed: Secrets were required, but not provided.", file=sys.stderr)
        save(); sys.exit(4)
    p = {"uuid": "u-new-%d" % len(st["profiles"]), "ssid": ssid, "active": False, "ts": 999, "psk": pw}
    st["profiles"].append(p); up(p); log("add " + ssid + (" pw=" + pw if pw else ""))
elif args[:2] == ["connection", "edit"]:
    for line in sys.stdin.read().split("\n"):
        if line.startswith("set 802-11-wireless-security.psk "):
            prof(args[3])["psk"] = line.split(" ", 2)[2]
    print("Connection 'x' (%s) successfully updated." % args[3])
elif args[:2] == ["connection", "up"]:
    p = prof(args[3])
    net = next((n for n in st["air"] if n["ssid"] == p["ssid"]), None)
    if not st["radio"] or not net or (net["security"] and p.get("psk") != net["password"]):
        print("Error: Connection activation failed.", file=sys.stderr); sys.exit(4)
    up(p); log("up " + p["uuid"])
elif args[:2] == ["connection", "down"]:
    prof(args[3])["active"] = False; log("down " + args[3])
elif args[:2] == ["connection", "delete"]:
    st["profiles"] = [p for p in st["profiles"] if p["uuid"] != args[3]]; log("delete " + args[3])
else:
    sys.exit(2)
save()
"""

# keep.py's stand-in: $FAKE_KEPT yes keeps it; otherwise it runs the way back, as keep.py does on Esc or no answer
FAKE_KEEP = r"""import json, os, subprocess, sys
args = sys.argv[1:]
extra = json.loads(args[args.index("--with") + 1])
revert = args[args.index("--") + 1:]
open(os.environ["FAKE"] + ".log", "a").write("asked " + args[args.index("--title") + 1] + "\n")
if os.environ.get("FAKE_KEPT") == "yes":
    print(json.dumps({**extra, "kept": True}))
else:
    subprocess.run(revert, stdout=subprocess.DEVNULL, check=True)
    print(json.dumps({**extra, "kept": False, "reason": "timeout"}))
"""

HOME_UUID = "11111111-aaaa-bbbb-cccc-000000000001"
CAFE_UUID = "11111111-aaaa-bbbb-cccc-000000000002"


class NetworkConnectTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        bindir = os.path.join(self.tmp.name, "bin")
        os.mkdir(bindir)
        for name, body in (("nmcli", FAKE_NMCLI), ("sleep", "#!/bin/sh\nexit 0\n")):
            with open(os.path.join(bindir, name), "w") as f:
                f.write(body)
            os.chmod(os.path.join(bindir, name), 0o755)
        keep = os.path.join(self.tmp.name, "keep.py")
        with open(keep, "w") as f:
            f.write(FAKE_KEEP)
        self.fake = os.path.join(self.tmp.name, "net.json")
        self.state({"radio": True, "profiles": [
            {"uuid": HOME_UUID, "ssid": "Home", "active": True, "ts": 500, "psk": "homepw"},
            {"uuid": CAFE_UUID, "ssid": "Cafe:Guest", "active": False, "ts": 100, "psk": "cafepw"},
        ], "air": [
            {"ssid": "Home", "security": "WPA2", "password": "homepw"},
            {"ssid": "Cafe:Guest", "security": "WPA2", "password": "cafepw"},
            {"ssid": "Library", "security": "", "password": ""},
            {"ssid": "Hotel", "security": "WPA2", "password": "hotel123"},
        ]})
        self.env = {"PATH": bindir + ":/usr/bin:/bin", "FAKE": self.fake, "HOME": self.tmp.name,
                    "NIGHTDRIVE_KEEP_CMD": keep, "FAKE_KEPT": "yes",
                    "XDG_RUNTIME_DIR": os.path.join(self.tmp.name, "run")}
        os.mkdir(self.env["XDG_RUNTIME_DIR"], 0o700)

    def tearDown(self):
        self.tmp.cleanup()

    def state(self, st=None):
        if st is not None:
            with open(self.fake, "w") as f:
                json.dump(st, f)
        with open(self.fake) as f:
            return json.load(f)

    def active(self):
        st = self.state()
        return [p["ssid"] for p in st["profiles"] if p["active"] and st["radio"]]

    def log(self):
        try:
            with open(self.fake + ".log") as f:
                return f.read().split("\n")[:-1]
        except FileNotFoundError:
            return []

    def run_script(self, *args, stdin=None):
        return subprocess.run([SCRIPT, *args], env=self.env, capture_output=True, text=True, input=stdin)

    def ok(self, *args, stdin=None):
        r = self.run_script(*args, stdin=stdin)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_saved_network_kept(self):
        out = self.ok("connect", "--keep", "--", "Cafe:Guest")
        self.assertEqual(out, {"ssid": "Cafe:Guest", "was": "Home", "was_uuid": HOME_UUID, "wifi_was": "on",
                               "new": False, "new_uuid": "none", "kept": True})
        self.assertEqual(self.active(), ["Cafe:Guest"])
        self.assertIn("asked Keep Wi-Fi Cafe:Guest?", self.log())

    def test_undo_goes_back_to_the_network_before(self):
        out = self.ok("connect", "--keep", "--", "Cafe:Guest")
        self.ok("back", out["was_uuid"], out["wifi_was"])
        self.assertEqual(self.active(), ["Home"])

    def test_not_kept_goes_back_and_fails(self):
        self.env["FAKE_KEPT"] = "no"
        r = self.run_script("connect", "--keep", "--", "Cafe:Guest")
        self.assertEqual(r.returncode, 1)
        self.assertIn("didn't keep Cafe:Guest", r.stderr)
        self.assertEqual(self.active(), ["Home"])

    def test_open_network_added_and_forgotten_when_not_kept(self):
        self.env["FAKE_KEPT"] = "no"
        r = self.run_script("connect", "--keep", "--", "Library")
        self.assertEqual(r.returncode, 1)
        self.assertEqual([p["ssid"] for p in self.state()["profiles"]], ["Home", "Cafe:Guest"])
        self.assertEqual(self.active(), ["Home"])

    def test_secured_unsaved_network_needs_password(self):
        r = self.run_script("connect", "--keep", "--", "Hotel")
        self.assertEqual(r.returncode, 1)
        self.assertIn("needs its password", r.stderr)
        self.assertIn("network_join", r.stderr)
        self.assertEqual(self.active(), ["Home"])
        self.assertNotIn("asked", " ".join(self.log()))

    def test_not_in_range(self):
        r = self.run_script("connect", "Nowhere")
        self.assertEqual(r.returncode, 1)
        self.assertIn("isn't in range", r.stderr)

    def test_password_on_stdin(self):
        out = self.ok("connect", "--password", "--keep", "--", "Hotel", stdin="hotel123")
        self.assertTrue(out["new"])
        self.assertEqual(self.active(), ["Hotel"])
        self.assertIn("add Hotel pw=hotel123", self.log())

    def test_wrong_password_leaves_it_as_it_was(self):
        r = self.run_script("connect", "--password", "--keep", "--", "Hotel", stdin="wrong")
        self.assertEqual(r.returncode, 1)
        self.assertIn("password was wrong", r.stderr)
        self.assertEqual(self.active(), ["Home"])
        self.assertEqual(len(self.state()["profiles"]), 2)

    def test_radio_off_turned_on_and_undo_turns_it_off(self):
        st = self.state(); st["radio"] = False; st["profiles"][0]["active"] = False; self.state(st)
        out = self.ok("connect", "--keep", "--", "Library")
        self.assertEqual((out["was"], out["was_uuid"], out["wifi_was"]), (None, "none", "off"))
        self.assertEqual(self.active(), ["Library"])
        self.ok("back", out["was_uuid"], out["wifi_was"])
        self.assertFalse(self.state()["radio"])

    def test_already_connected_asks_nothing(self):
        out = self.ok("connect", "--keep", "--", "Home")
        self.assertNotIn("kept", out)
        self.assertNotIn("asked", " ".join(self.log()))

    def test_undo_forgets_the_network_it_added(self):
        # Review of #5542: a profile left behind would join the open network again by itself
        out = self.ok("connect", "--keep", "--", "Library")
        self.ok("back", out["was_uuid"], out["wifi_was"], "--forget", out["new_uuid"])
        self.assertEqual([p["ssid"] for p in self.state()["profiles"]], ["Home", "Cafe:Guest"])
        self.assertEqual(self.active(), ["Home"])

    def test_wrong_password_for_saved_network_puts_the_old_one_back(self):
        # Review of #5542: the current network's good password was overwritten, and back couldn't join it again
        r = self.run_script("connect", "--password", "--keep", "--", "Home", stdin="typo")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.state()["profiles"][0]["psk"], "homepw")
        self.assertEqual(self.active(), ["Home"])
        self.assertEqual(self.psk_files(), [])

    def test_new_password_not_kept_puts_the_old_one_back(self):
        st = self.state(); st["air"][1]["password"] = "newcafe"; self.state(st)
        self.env["FAKE_KEPT"] = "no"
        r = self.run_script("connect", "--password", "--keep", "--", "Cafe:Guest", stdin="newcafe")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.state()["profiles"][1]["psk"], "cafepw")
        self.assertEqual(self.active(), ["Home"])
        self.assertEqual(self.psk_files(), [])

    def test_new_password_kept(self):
        st = self.state(); st["air"][1]["password"] = "newcafe"; self.state(st)
        self.ok("connect", "--password", "--keep", "--", "Cafe:Guest", stdin="newcafe")
        self.assertEqual(self.state()["profiles"][1]["psk"], "newcafe")
        self.assertEqual(self.psk_files(), [])

    def psk_files(self):
        return [n for n in os.listdir(self.env["XDG_RUNTIME_DIR"]) if n.startswith("nightdrive-psk")]

    def test_back_refuses_odd_arguments(self):
        self.assertEqual(self.run_script("back", "--x", "on").returncode, 1)
        self.assertEqual(self.run_script("back", HOME_UUID, "maybe").returncode, 1)

    def test_password_never_an_argument(self):
        with open(os.path.join(HERE, "network-connect")) as f:
            lines = [ln for ln in f if "$pw" in ln and "nmcli" in ln]
        self.assertEqual(lines, [])


if __name__ == "__main__":
    unittest.main()
