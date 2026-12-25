#!/usr/bin/env python3
"""Settings' Wi-Fi (#5874): joining a network with its password, forgetting and leaving one, and the switch. Every one is made up
(testnet.py)."""
# verify-scans: config/settings/*.qml config/settings/*.js config/settings/testnet.py config/settings/pages/*.json config/quickshell/prefs/* config/quickshell/WifiState.qml config/quickshell/WifiStuck.qml config/quickshell/BluetoothState.qml config/quickshell/BluetoothDevices.js config/quickshell/Nmcli.js config/quickshell/TailscaleState.qml config/hypr/scripts/places config/hypr/scripts/places.py config/hypr/scripts/wifi-saved config/hypr/scripts/wifi-info config/settings/netcase.py
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from netcase import ASKED, Net  # noqa: E402
from moved_test import Window, appkeys  # noqa: E402


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Wifi(Net):
    def test_joining_with_a_password(self):
        w = Window(self)
        s = self.wifi(w)
        self.assertEqual(self.names(s), ["Wi-Fi", "Home", "Office", "Neighbour", "Cafe: Guest", "Network settings…"])
        self.to(w, "Neighbour")
        s = w.app.press("Return", quiet=300)
        self.assertIn("Password for Neighbour", s["texts"])
        self.type(w, "wrong one")
        s = w.app.press("Return", quiet=300)
        self.assertFalse(any("wrong one" in t for t in s["texts"]))
        w.says(ASKED, "refused Neighbour [wrong one]")
        w.shows("Secrets were required")                    # on its own row, which now has a profile to forget
        w.shows("Saved")
        w.app.press("d", quiet=300)
        w.app.press("Return", quiet=300)
        w.says(ASKED + " | tail -1", "forgot Neighbour")
        w.app.until(lambda s: "Saved" not in w.picked(s))
        w.app.press("Return", quiet=300)
        self.type(w, "open sesame")
        w.app.press("Return")
        w.says(ASKED + " | tail -1", "joined Neighbour [open sesame]")
        s = w.app.until(lambda s: self.names(s)[1] == "Neighbour", 10)
        self.assertIn("Neighbour", w.picked(s))             # it moved up, and the pick with it

    def test_saved_open_and_leaving(self):
        w = Window(self)
        self.wifi(w)
        self.to(w, "Cafe: Guest")
        w.app.press("Return")
        w.says(ASKED, "joined Cafe: Guest []")
        self.to(w, "Office")
        w.app.press("Return")
        w.says(ASKED + " | tail -1", "joined Office [open sesame]")
        w.app.until(lambda s: self.names(s)[1] == "Office", 10)
        s = w.app.press("Return", quiet=300)                # its own page
        self.assertEqual(self.names(s)[-2:], ["Disconnect", "Forget network"])
        s = w.app.until(lambda s: any("192.0.2.20" in r["text"] for r in s["rows"]), 15)
        self.assertTrue(any("203.0.113.7" in r["text"] for r in s["rows"]), s["rows"])
        self.to(w, "Local IP")
        s = w.app.press("Return", quiet=300)
        self.assertIn("Local IP copied", s["texts"])
        self.assertEqual(w.sh("cat ~/copied"), "192.0.2.20")
        self.to(w, "Router")
        w.app.press("c")
        w.says("cat ~/copied", "192.0.2.1")
        self.to(w, "Disconnect")
        w.app.press("Return")
        w.says(ASKED + " | tail -1", "left Office")
        s = w.app.until(lambda s: "Disconnect" not in self.names(s) and "Office" in self.names(s), 10)
        self.assertIn("Office", w.picked(s))                # its page closed, back on its row

    def test_the_switch_and_a_stuck_chip(self):
        w = Window(self)
        self.wifi(w)
        w.app.press("g", "g", "Return")
        w.says(ASKED, "radio off")
        s = w.app.until(lambda s: len(s["rows"]) == 2, 8)
        self.assertEqual(self.names(s), ["Wi-Fi", "Network settings…"])
        w.says("grep -c 'refreshModule wifi' ~/called", "1")
        w.app.press("Return")
        w.says(ASKED + " | tail -1", "radio on")
        w.sh("touch ~/stuck")
        self.to(w, "Reset Wi-Fi")
        w.app.press("Return")
        w.says(ASKED + " | tail -1", "reset")
        w.app.until(lambda s: "Reset Wi-Fi" not in self.names(s), 10)


if __name__ == "__main__":
    unittest.main()
