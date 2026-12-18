"""Tests for hypr/scripts/wifi-saved: saved Wi-Fi profiles found by their SSID, not their name (#4754).

A fake nmcli keeps the profiles in a JSON file and escapes ':' and '\\' in `-g` values unless `-e no` is given, as
nmcli 1.56 does, so nothing touches the user's real networks.
"""
import json
import os
import subprocess
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wifi-saved")

# Profiles: [{uuid, name, type, ssid, active, ts}]. Handles the calls wifi-saved makes; `down`/`delete`/`up`, the
# editor's psk and `device wifi connect` log to $FAKE.log (with what came on stdin), and a uuid listed in $FAKE.fail
# fails as nmcli would.
FAKE_NMCLI = r"""#!/usr/bin/python3 -I
import json, os, sys
path = os.environ["FAKE"]
profs = json.load(open(path))
args = sys.argv[1:]
escape = True
fields = None
terse = False
while args and args[0].startswith("-"):
    a = args.pop(0)
    if a == "-e": escape = args.pop(0) != "no"
    elif a in ("-g", "-f"): fields = args.pop(0)
    elif a == "-t": terse = True
    elif a == "--wait": args.pop(0)
def esc(v): return v.replace("\\", "\\\\").replace(":", "\\:") if escape else v
fails = open(path + ".fail").read().split() if os.path.exists(path + ".fail") else []
if args[:2] == ["connection", "show"] and len(args) >= 4 and args[2] == "uuid":
    p = next((p for p in profs if p["uuid"] == args[3]), None)
    if not p: sys.exit(10)
    print(esc(p["ssid"]) if p["type"] == "802-11-wireless" else "")
elif args[:2] == ["connection", "show"]:
    for p in profs:
        if "--active" in args and not p["active"]: continue
        row = {"UUID": p["uuid"], "TYPE": p["type"], "TIMESTAMP": str(p.get("ts", 0))}
        print(":".join(row[f] for f in (fields or "UUID,TYPE").split(",")))
elif args[:2] == ["connection", "edit"]:
    # The editor's lines on stdin; a save prints nmcli's (C locale) message, as nmcli 1.56 does
    uuid, psk, saved = args[3], None, False
    for line in sys.stdin.read().split("\n"):
        if line.startswith("set 802-11-wireless-security.psk "): psk = line.split(" ", 2)[2]
        elif line == "save persistent" and uuid not in fails: saved = True
    if os.environ.get("LC_ALL") != "C": saved = False
    if saved:
        print("Connection 'x' (%s) successfully updated." % uuid)
        open(path + ".log", "a").write("psk " + uuid + " " + psk + "\n")
    else:
        print("Error: failed to update connection: 802-11-wireless-security.psk: property is invalid")
elif args[:2] == ["device", "wifi"]:
    stdin = sys.stdin.read().rstrip("\n") if "--ask" in sys.argv else ""
    open(path + ".log", "a").write("add " + args[3] + ("" if not stdin else " pw=" + stdin) + "\n")
elif args[:2] == ["connection", "up"]:
    uuid = args[3]
    if uuid in fails:
        print("Error: Connection activation failed.", file=sys.stderr); sys.exit(4)
    open(path + ".log", "a").write("up " + uuid + "\n")
elif args[:2] == ["connection", "down"] or args[:2] == ["connection", "delete"]:
    uuid = args[3]
    if uuid in fails:
        print("Error: '%s' failed." % uuid, file=sys.stderr); sys.exit(10)
    open(path + ".log", "a").write(args[1] + " " + uuid + "\n")
else:
    sys.exit(2)
"""

PROFILES = [
    {"uuid": "u-home", "name": "Home 1", "type": "802-11-wireless", "ssid": "Home", "active": True},
    {"uuid": "u-cafe", "name": "Cafe", "type": "802-11-wireless", "ssid": "Cafe:Guest", "active": False, "ts": 100},
    {"uuid": "u-cafe2", "name": "Cafe 1", "type": "802-11-wireless", "ssid": "Cafe:Guest", "active": False, "ts": 300},
    {"uuid": "u-cafe3", "name": "Cafe 2", "type": "802-11-wireless", "ssid": "Cafe:Guest", "active": False, "ts": 0},
    {"uuid": "u-back", "name": "Back", "type": "802-11-wireless", "ssid": "Back\\slash", "active": False},
    {"uuid": "u-eth", "name": "Wired", "type": "802-3-ethernet", "ssid": "", "active": True},
]


class WifiSavedTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        bindir = os.path.join(self.tmp.name, "bin")
        os.mkdir(bindir)
        with open(os.path.join(bindir, "nmcli"), "w") as f:
            f.write(FAKE_NMCLI)
        os.chmod(os.path.join(bindir, "nmcli"), 0o755)
        self.fake = os.path.join(self.tmp.name, "profiles.json")
        with open(self.fake, "w") as f:
            json.dump(PROFILES, f)
        self.env = {"PATH": bindir + ":/usr/bin:/bin", "FAKE": self.fake, "HOME": self.tmp.name}

    def tearDown(self):
        self.tmp.cleanup()

    def run_script(self, *args, stdin=None):
        return subprocess.run([SCRIPT, *args], env=self.env, capture_output=True, text=True, input=stdin)

    def log(self):
        try:
            return open(self.fake + ".log").read().split("\n")[:-1]
        except FileNotFoundError:
            return []

    def test_ssids_by_stored_ssid_unescaped(self):
        r = self.run_script("ssids")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.split("\n")[:-1], ["Home", "Cafe:Guest", "Cafe:Guest", "Cafe:Guest", "Back\\slash"])

    def test_disconnect_profile_named_differently(self):
        r = self.run_script("disconnect", "Home")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.log(), ["down u-home"])

    def test_disconnect_not_active_fails_with_message(self):
        r = self.run_script("disconnect", "Cafe:Guest")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Not connected", r.stderr)
        self.assertEqual(self.log(), [])

    def test_forget_ssid_with_colon_deletes_every_profile(self):
        r = self.run_script("forget", "Cafe:Guest")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.log(), ["delete u-cafe", "delete u-cafe2", "delete u-cafe3"])

    def test_forget_ssid_with_backslash(self):
        r = self.run_script("forget", "Back\\slash")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.log(), ["delete u-back"])

    def test_forget_unknown_fails_with_message(self):
        r = self.run_script("forget", "Nowhere")
        self.assertEqual(r.returncode, 1)
        self.assertIn("No saved network", r.stderr)

    def test_failed_delete_reported(self):
        with open(self.fake + ".fail", "w") as f:
            f.write("u-cafe\n")
        r = self.run_script("forget", "Cafe:Guest")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stderr.strip(), "Error: 'u-cafe' failed.")
        self.assertEqual(self.log(), ["delete u-cafe2", "delete u-cafe3"])


    # connect (#5473): a network with a profile is brought up by its UUID, never added again as "Cafe 3"
    def test_connect_known_ups_last_used_profile(self):
        r = self.run_script("connect", "Cafe:Guest")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.log(), ["up u-cafe2"])

    def test_connect_known_by_stored_ssid_not_name(self):
        r = self.run_script("connect", "Home")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.log(), ["up u-home"])

    def test_connect_known_with_password_updates_it(self):
        r = self.run_script("connect", "Cafe:Guest", "--password", stdin="new pass:w\\rd\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.log(), ["psk u-cafe2 new pass:w\\rd", "up u-cafe2"])

    def test_connect_password_not_in_arguments(self):
        # The fake logs its argv nowhere, so check the script: the password goes through the editor's stdin only
        src = open(SCRIPT).read()
        self.assertNotIn("wifi-sec.psk \"$", src)
        self.assertNotIn("password \"$", src)

    def test_connect_failed_password_save_does_not_connect(self):
        with open(self.fake + ".fail", "w") as f:
            f.write("u-cafe2\n")
        r = self.run_script("connect", "Cafe:Guest", "--password", stdin="short\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("property is invalid", r.stderr)
        self.assertEqual(self.log(), [])

    def test_connect_failed_up_reported(self):
        with open(self.fake + ".fail", "w") as f:
            f.write("u-home\n")
        r = self.run_script("connect", "Home")
        self.assertEqual(r.returncode, 1)
        self.assertIn("activation failed", r.stderr)

    def test_connect_new_network_adds_one(self):
        r = self.run_script("connect", "Elsewhere")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.log(), ["add Elsewhere"])

    def test_connect_new_network_password_on_stdin(self):
        r = self.run_script("connect", "Elsewhere", "--password", stdin="secret123\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.log(), ["add Elsewhere pw=secret123"])


if __name__ == "__main__":
    unittest.main()
