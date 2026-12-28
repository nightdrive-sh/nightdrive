"""Tests for hypr/scripts/bt-control: Bluetooth on or off and a paired device connected, for Claude's bluetooth_power
and bluetooth_connect (#5542) and the menu's switch (#6188), and the undo that puts them back.

A fake bluetoothctl keeps the adapter and the devices in a JSON file, so nothing touches the user's real Bluetooth.
"""
import json
import os
import subprocess
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bt-control")

# State: {powered, blocked, hard, stuck (the block stays), gone (no adapter while blocked), error, devices: [{mac, name, connected, bonded, answers}]}. Logs what changed to $FAKE.log.
FAKE_BLUETOOTHCTL = r"""#!/usr/bin/python3 -I
import json, os, sys
path = os.environ["FAKE"]
st = json.load(open(path))
args = sys.argv[1:]
def log(t): open(path + ".log", "a").write(t + "\n")
def dev(mac): return next((d for d in st["devices"] if d["mac"] == mac), None)
if args == ["show"] and st.get("gone") and st.get("blocked"):
    print("No default controller available")
elif args == ["show"]:
    print("Controller 00:11:22:33:44:55 (public)\n\tPowered: " + ("yes" if st["powered"] else "no"))
elif args[:1] == ["power"]:
    if args[1] == "on" and (st.get("blocked") or st.get("hard") or st.get("error")):
        print("Failed to set power on: " + st.get("error", "org.bluez.Error.Blocked"))
    else:
        st["powered"] = args[1] == "on"
        if not st["powered"]:
            for d in st["devices"]: d["connected"] = False
        log("power " + args[1])
elif args == ["devices", "Paired"]:
    for d in st["devices"]: print("Device %s %s" % (d["mac"], d["name"]))
elif args[:1] == ["info"]:
    d = dev(args[1])
    print("Device %s\n\tName: %s\n\tBonded: %s\n\tConnected: %s" % (d["mac"], d["name"],
          "yes" if d.get("bonded", True) else "no", "yes" if d["connected"] and st["powered"] else "no"))
elif args[:1] == ["connect"]:
    d = dev(args[1])
    if st["powered"] and d.get("answers", True):
        d["connected"] = True; log("connect " + d["mac"]); print("Connection successful")
    else:
        print("Failed to connect: org.bluez.Error.Failed br-connection-page-timeout")
elif args[:1] == ["disconnect"]:
    d = dev(args[1]); d["connected"] = False; log("disconnect " + d["mac"])
json.dump(st, open(path, "w"))
"""

FAKE_RFKILL = r"""#!/usr/bin/python3 -I
import json, os, sys
path = os.environ["FAKE"]
st = json.load(open(path))
if sys.argv[1:2] == ["list"]:
    print("0: hci0: Bluetooth\n\tSoft blocked: " + ("yes" if st.get("blocked") else "no")
          + "\n\tHard blocked: " + ("yes" if st.get("hard") else "no"))
elif sys.argv[1:] == ["unblock", "bluetooth"]:
    st["blocked"] = bool(st.get("stuck"))
    open(path + ".log", "a").write("unblock\n")
json.dump(st, open(path, "w"))
"""

AIRPODS = "AA:BB:CC:DD:EE:01"
MOUSE = "AA:BB:CC:DD:EE:02"
SPEAKER = "AA:BB:CC:DD:EE:03"


class BtControlTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        bindir = os.path.join(self.tmp.name, "bin")
        os.mkdir(bindir)
        for name, body in (("bluetoothctl", FAKE_BLUETOOTHCTL), ("rfkill", FAKE_RFKILL),
                           ("systemctl", "#!/bin/sh\nexit 0\n"), ("sleep", "#!/bin/sh\nexit 0\n")):
            with open(os.path.join(bindir, name), "w") as f:
                f.write(body)
            os.chmod(os.path.join(bindir, name), 0o755)
        self.fake = os.path.join(self.tmp.name, "bt.json")
        self.state({"powered": True, "devices": [
            {"mac": AIRPODS, "name": "Jane's AirPods Pro", "connected": False},
            {"mac": MOUSE, "name": "MX Master 3", "connected": True},
            {"mac": SPEAKER, "name": "Kitchen speaker", "connected": False, "answers": False},
        ]})
        self.env = {"PATH": bindir + ":/usr/bin:/bin", "FAKE": self.fake, "HOME": self.tmp.name}

    def tearDown(self):
        self.tmp.cleanup()

    def state(self, st=None):
        if st is not None:
            with open(self.fake, "w") as f:
                json.dump(st, f)
        with open(self.fake) as f:
            return json.load(f)

    def device(self, mac):
        return next(d for d in self.state()["devices"] if d["mac"] == mac)

    def run_script(self, *args):
        return subprocess.run([SCRIPT, *args], env=self.env, capture_output=True, text=True)

    def ok(self, *args):
        r = self.run_script(*args)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_connect_by_part_of_name(self):
        out = self.ok("connect", "--", "airpods")
        self.assertEqual(out, {"name": "Jane's AirPods Pro", "mac": AIRPODS, "was": "disconnected",
                               "now": "connected", "power_was": "on"})
        self.assertTrue(self.device(AIRPODS)["connected"])

    def test_connect_by_mac_any_case(self):
        self.assertEqual(self.ok("connect", AIRPODS.lower())["mac"], AIRPODS)

    def test_connect_powers_on_and_undo_powers_off(self):
        st = self.state(); st["powered"] = False; self.state(st)
        out = self.ok("connect", "AirPods")
        self.assertEqual((out["power_was"], out["now"]), ("off", "connected"))
        self.assertTrue(self.state()["powered"])
        self.ok("restore", out["mac"], out["was"], out["power_was"])
        self.assertFalse(self.state()["powered"])

    def test_connect_lifts_rfkill_block(self):
        st = self.state(); st["powered"] = False; st["blocked"] = True; self.state(st)
        self.ok("connect", "AirPods")
        with open(self.fake + ".log") as f:
            self.assertIn("unblock", f.read())

    def off(self, **more):
        self.state({**self.state(), "powered": False, **more})

    def refused(self):
        r = self.run_script("power", "on")
        self.assertEqual((r.returncode, r.stdout), (1, ""))
        self.assertEqual(r.stderr.count("\n"), 1, r.stderr)      # one line: the menu shows it as it is
        return r.stderr

    def test_power_on_lifts_soft_block(self):
        self.off(blocked=True)
        self.assertEqual(self.ok("power", "on"), {"was": "off", "now": "on"})
        self.assertFalse(self.state()["blocked"])

    def test_power_on_when_the_block_hides_the_adapter(self):
        self.off(blocked=True, gone=True)
        self.assertEqual(self.ok("power", "on")["now"], "on")

    def test_hard_block_is_said(self):
        self.off(hard=True)
        self.assertIn("hardware switch", self.refused())
        self.off(hard=True, blocked=True, stuck=True, gone=True)
        self.assertIn("hardware switch", self.refused())

    def test_block_that_stays_is_said(self):
        self.off(blocked=True, stuck=True)
        self.assertIn("couldn't be lifted", self.refused())

    def test_other_failure_gives_its_reason(self):
        self.off(error="org.bluez.Error.Busy")
        self.assertIn("org.bluez.Error.Busy", self.refused())

    def test_power_off_leaves_a_block_alone(self):
        self.off(blocked=True)
        self.ok("power", "off")
        self.assertTrue(self.state()["blocked"])

    def test_undo_disconnects_what_it_connected(self):
        out = self.ok("connect", "AirPods")
        self.ok("restore", out["mac"], out["was"], out["power_was"])
        self.assertFalse(self.device(AIRPODS)["connected"])
        self.assertTrue(self.state()["powered"])

    def test_disconnect_and_undo_reconnects(self):
        out = self.ok("disconnect", "MX Master")
        self.assertEqual((out["was"], out["now"]), ("connected", "disconnected"))
        self.ok("restore", out["mac"], out["was"], out["power_was"])
        self.assertTrue(self.device(MOUSE)["connected"])

    def test_device_not_answering_leaves_power_as_it_was(self):
        st = self.state(); st["powered"] = False; self.state(st)
        r = self.run_script("connect", "Kitchen")
        self.assertEqual(r.returncode, 1)
        self.assertIn("doesn't answer", r.stderr)
        self.assertFalse(self.state()["powered"])

    def test_unknown_device_names_the_paired_ones(self):
        r = self.run_script("connect", "Sony")
        self.assertEqual(r.returncode, 1)
        self.assertIn("No paired device is called Sony", r.stderr)
        self.assertIn("MX Master 3", r.stderr)

    def test_ambiguous_part_refused(self):
        r = self.run_script("connect", "e")
        self.assertEqual(r.returncode, 1)
        self.assertIn("could be", r.stderr)
        self.assertFalse(os.path.exists(self.fake + ".log"))

    def test_unbonded_device_refused(self):
        st = self.state(); st["devices"][0]["bonded"] = False; self.state(st)
        r = self.run_script("connect", "AirPods")
        self.assertEqual(r.returncode, 1)
        self.assertIn("pair it again", r.stderr)

    def test_power_off_and_undo(self):
        out = self.ok("power", "off")
        self.assertEqual(out, {"was": "on", "now": "off"})
        self.assertEqual(self.ok("power", out["was"])["now"], "on")

    def test_restore_checks_its_arguments(self):
        self.assertEqual(self.run_script("restore", "--x", "connected", "on").returncode, 1)
        self.assertEqual(self.run_script("restore", AIRPODS, "maybe", "on").returncode, 1)

    def test_no_bluetooth_service(self):
        with open(os.path.join(self.tmp.name, "bin", "systemctl"), "w") as f:
            f.write("#!/bin/sh\nexit 3\n")
        r = self.run_script("power", "on")
        self.assertEqual(r.returncode, 1)
        self.assertIn("isn't available", r.stderr)


if __name__ == "__main__":
    unittest.main()
