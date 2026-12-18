"""Tests for hypr/scripts/wifi-reset: a wedged Wi-Fi firmware found in the kernel log and reset by a rebind (#5472).

A made-up sysfs tree (WIFI_RESET_SYS) holds the Wi-Fi interface, its PCI device and driver; fake journalctl, nmcli,
pkexec, modprobe and notify-send stand in for the system's, so nothing touches the real device or the desktop.
"""
import json
import os
import subprocess
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wifi-reset")
PCI = "0000:01:00.0"
FW = "brcmfmac: brcmf_c_preinit_dcmds: Firmware: BCM4388/4 wl0: Jun 11 2023 version 23.20.95.0"
JOINPREF = "ieee80211 phy0: brcmf_c_set_joinpref_default: Set join_pref error (-52)"
ESCAN = "ieee80211 phy0: brcmf_run_escan: error (-52)"
ETHERADDR = "ieee80211 phy0: brcmf_c_set_cur_etheraddr: Setting cur_etheraddr failed, -52"

# journalctl: prints $FAKE/journal's lines matching -g's pattern (a PCRE; Python's re reads these the same), and logs
# its arguments, so the test sees the window asked for
FAKE_JOURNALCTL = r"""#!/usr/bin/python3 -I
import os, re, sys
d = os.environ["FAKE"]
open(d + "/journalctl.args", "w").write(" ".join(sys.argv[1:]))
pat = sys.argv[sys.argv.index("-g") + 1]
for line in open(d + "/journal").read().splitlines():
    if re.search(pat, line): print(line)
"""
FAKE_NMCLI = """#!/bin/bash
[[ $* == "-t -f DEVICE,STATE device" ]] && { cat "$FAKE/devices"; exit 0; }
echo "nmcli $*" >> "$FAKE/log"
"""
# pkexec keeps the environment here (the real one clears it), so the root half finds the made-up tree; $FAKE/pkexec.rc
# stands for a dismissed prompt (126)
FAKE_PKEXEC = """#!/bin/bash
echo "pkexec $*" >> "$FAKE/log"
[[ -f $FAKE/pkexec.rc ]] && exit "$(cat "$FAKE/pkexec.rc")"
exec "$@"
"""
FAKE_LOGGER = """#!/bin/bash
echo "$(basename "$0") $*" >> "$FAKE/log"
"""


class WifiResetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.fake = os.path.join(t, "fake")
        self.sys = os.path.join(t, "sys")
        bindir = os.path.join(t, "bin")
        for d in (self.fake, bindir):
            os.makedirs(d)
        for name, body in (("journalctl", FAKE_JOURNALCTL), ("nmcli", FAKE_NMCLI), ("pkexec", FAKE_PKEXEC),
                           ("modprobe", FAKE_LOGGER), ("notify-send", FAKE_LOGGER)):
            p = os.path.join(bindir, name)
            with open(p, "w") as f:
                f.write(body)
            os.chmod(p, 0o755)
        self.build_sys()
        self.journal([FW, JOINPREF])
        self.device_state("disconnected")
        self.env = {"PATH": bindir + ":/usr/bin:/bin", "FAKE": self.fake, "HOME": t, "WIFI_RESET_SYS": self.sys}

    def tearDown(self):
        self.tmp.cleanup()

    def build_sys(self):
        s = self.sys
        drv = os.path.join(s, "bus/pci/drivers/brcmfmac")
        dev = os.path.join(s, "devices/pci0000:00/0000:00:00.0", PCI)
        iface = os.path.join(s, "class/net/wld0")
        for d in (drv, dev, os.path.join(iface, "wireless"), os.path.join(s, "module/brcmfmac/holders/brcmfmac_wcc"),
                  os.path.join(s, "class/net/lo")):
            os.makedirs(d)
        os.symlink(os.path.join(s, "bus/pci"), os.path.join(dev, "subsystem"))
        os.symlink(drv, os.path.join(dev, "driver"))
        os.symlink(dev, os.path.join(iface, "device"))
        os.symlink(dev, os.path.join(drv, PCI))
        os.symlink(os.path.join(s, "module/brcmfmac"), os.path.join(drv, "module"))
        for f in ("bind", "unbind"):
            open(os.path.join(drv, f), "w").close()
        self.drv = drv

    def journal(self, lines):
        with open(os.path.join(self.fake, "journal"), "w") as f:
            f.write("\n".join(lines) + "\n")

    def device_state(self, state):
        with open(os.path.join(self.fake, "devices"), "w") as f:
            f.write(f"wld0:{state}\nlo:connected (externally)\n")

    def log(self):
        p = os.path.join(self.fake, "log")
        return open(p).read() if os.path.exists(p) else ""

    def run_script(self, *args):
        return subprocess.run([SCRIPT, *args], env=self.env, capture_output=True, text=True, timeout=60)

    def check(self):
        r = self.run_script("check")
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    # check

    def test_healthy_start_is_not_stuck(self):
        # join_pref -52 comes on every healthy start: not a sign
        c = self.check()
        self.assertEqual(c, {"stuck": False, "iface": "wld0", "driver": "brcmfmac", "device": PCI})

    def test_escan_error_while_disconnected_is_stuck(self):
        self.journal([FW, JOINPREF, ESCAN])
        self.assertTrue(self.check()["stuck"])
        # only the last minutes, this boot, the kernel's lines
        args = open(os.path.join(self.fake, "journalctl.args")).read()
        self.assertIn("-k -b --since -15min", args)

    def test_etheraddr_error_is_stuck(self):
        self.journal([FW, ETHERADDR])
        self.assertTrue(self.check()["stuck"])

    def test_connected_is_not_stuck(self):
        self.journal([FW, ESCAN])
        self.device_state("connected")
        self.assertFalse(self.check()["stuck"])

    def test_signs_before_the_firmware_loaded_again_dont_count(self):
        # after a reset the old firmware's errors are still in the journal
        self.journal([FW, ESCAN, ETHERADDR, FW, JOINPREF])
        self.assertFalse(self.check()["stuck"])

    def test_other_driver_is_never_stuck(self):
        os.remove(os.path.join(self.sys, "devices/pci0000:00/0000:00:00.0", PCI, "driver"))
        other = os.path.join(self.sys, "bus/pci/drivers/iwlwifi")
        os.makedirs(other)
        os.symlink(other, os.path.join(self.sys, "devices/pci0000:00/0000:00:00.0", PCI, "driver"))
        self.journal([ESCAN])
        c = self.check()
        self.assertFalse(c["stuck"])
        self.assertEqual(c["driver"], "iwlwifi")

    def test_no_wifi(self):
        import shutil
        shutil.rmtree(os.path.join(self.sys, "class/net/wld0"))
        self.assertEqual(self.check(), {"stuck": False, "iface": "", "driver": "", "device": ""})

    # reset

    def test_reset_rebinds_the_pci_device(self):
        r = self.run_script("reset", "--notify")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(open(os.path.join(self.drv, "unbind")).read(), PCI + "\n")
        self.assertEqual(open(os.path.join(self.drv, "bind")).read(), PCI + "\n")
        log = self.log()
        self.assertIn(f"pkexec {os.path.realpath(SCRIPT)} --as-root {PCI} brcmfmac", log)
        self.assertNotIn("modprobe", log)
        self.assertIn("nmcli device wifi rescan", log)
        self.assertIn("notify-send -a Wi-Fi -i lucide:wifi Wi-Fi was reset", log)

    def test_refused_bind_reloads_the_module_and_its_holders(self):
        os.remove(os.path.join(self.drv, "bind"))
        os.makedirs(os.path.join(self.drv, "bind"))   # writing to it fails
        r = self.run_script("reset")
        self.assertEqual(r.returncode, 0, r.stderr)
        log = self.log()
        self.assertIn("modprobe -r brcmfmac_wcc brcmfmac", log)
        self.assertIn("modprobe brcmfmac\n", log)
        self.assertNotIn("notify-send", log)          # only with --notify

    def test_dismissed_prompt_changes_nothing(self):
        with open(os.path.join(self.fake, "pkexec.rc"), "w") as f:
            f.write("126")
        r = self.run_script("reset", "--notify")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(open(os.path.join(self.drv, "unbind")).read(), "")
        self.assertNotIn("notify-send", self.log())  # the user's own choice

    def test_root_half_refuses_a_made_up_device(self):
        for dev, drv in (("../../../etc/passwd", "brcmfmac"), (PCI, "../x"), ("0000:02:00.0", "brcmfmac")):
            r = self.run_script("--as-root", dev, drv)
            self.assertEqual(r.returncode, 1, (dev, drv))
        self.assertEqual(open(os.path.join(self.drv, "unbind")).read(), "")


if __name__ == "__main__":
    unittest.main()
