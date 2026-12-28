#!/usr/bin/env python3
"""Settings' Bluetooth (#5874): connecting, pairing and scanning, and a radio that doesn't turn. Every one is made up
(testnet.py)."""
# verify-scans: config/settings/*.qml config/settings/*.js config/settings/testnet.py config/settings/pages/*.json config/quickshell/prefs/* config/quickshell/WifiState.qml config/quickshell/WifiStuck.qml config/quickshell/BluetoothState.qml config/quickshell/BluetoothDevices.js config/quickshell/Nmcli.js config/quickshell/TailscaleState.qml config/hypr/scripts/places config/hypr/scripts/bt-control config/hypr/scripts/places.py config/hypr/scripts/wifi-saved config/hypr/scripts/wifi-info config/settings/netcase.py
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import testnet  # noqa: E402
from netcase import ASKED, Net  # noqa: E402
from moved_test import Window, appkeys  # noqa: E402


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Bluetooth(Net):
    def test_a_radio_that_does_not_turn_says_why(self):
        w = Window(self, {"bluetoothctl": testnet.BLUETOOTHCTL.replace('elif args[0] == "power":', 'elif args[0] == "power":\n    sys.exit("Failed to set power: org.bluez.Error.Blocked")')})
        w.go("bluetooth", "bluetooth-on")
        w.app.until(lambda s: "MX Keys" in self.names(s), 8)
        w.app.press("Return")
        w.shows("Error.Blocked")
        self.assertTrue(w.app.until(lambda s: "MX Keys" in self.names(s), 8))      # on, as it was
        # One that can't be disconnected keeps saying so, though the list is read again
        self.change(w, "bt.json", lambda b: None)
        w.sh("sed -i 's/^    d = bt\\[\"devices\"\\]\\[args\\[1\\]\\]/    sys.exit(\"Failed to disconnect\")/' ~/.local/bin/bluetoothctl")
        self.to(w, "MX Keys")
        w.app.press("Return")
        w.shows("Failed to disconnect")
        w.app.state(4000)
        self.assertIn("Failed to disconnect", w.picked(w.app.state()))

    def test_a_blocked_radio(self):
        w = Window(self)
        self.change(w, "bt.json", lambda b: b.update(on=False, soft=True))
        w.go("bluetooth", "bluetooth-on")
        w.app.until(lambda s: "MX Keys" not in self.names(s), 8)
        w.app.press("Return")
        w.says(ASKED, "power on")      # the soft block is lifted first
        self.assertTrue(w.app.until(lambda s: "MX Keys" in self.names(s), 8))
        # A hardware switch can't be: the row says so, until the radio is on
        self.change(w, "bt.json", lambda b: b.update(on=False, hard=True))
        w.app.until(lambda s: "MX Keys" not in self.names(s), 8)
        w.app.press("Return")
        w.shows("hardware switch")
        w.app.state(4000)
        self.assertIn("hardware switch", w.picked(w.app.state()))
        self.change(w, "bt.json", lambda b: b.update(on=True, hard=False))
        self.assertTrue(w.app.until(lambda s: "MX Keys" in self.names(s) and "hardware switch" not in w.picked(s), 8))

    def test_bluetooth(self):
        w = Window(self)
        w.go("bluetooth", "bluetooth-devices")
        s = w.app.until(lambda s: "MX Keys" in self.names(s), 8)
        self.assertEqual(self.names(s), ["Bluetooth", "MX Keys", "Xbox Controller", "Headphones", "Speaker", "Scan for devices",
                                         "Show unnamed devices", "Bluetooth settings…"])
        s = self.to(w, "Headphones")
        self.assertIn("80%", w.picked(s))
        w.app.press("Return")
        w.says(ASKED, "disconnect 02:00:00:00:00:12")
        w.app.until(lambda s: "80%" in w.picked(s))
        s = self.to(w, "Speaker")
        w.app.press("Return")
        w.shows("page-timeout")
        self.change(w, "bt.json", lambda b: b["devices"]["02:00:00:00:00:13"].update(connected=True))
        w.app.until(lambda s: "page-timeout" not in w.picked(s), 8)      # it connected by itself: no longer so
        self.to(w, "Xbox")
        w.app.press("Return")
        w.says(ASKED + " | tail -1", "pair 02:00:00:00:00:14 --again")
        self.to(w, "Scan")
        w.app.press("Return")
        s = w.app.until(lambda s: "New Mouse" in self.names(s), 8)
        self.assertIn("Scan for devices", w.picked(s))
        self.to(w, "New Mouse")
        w.app.press("Return")
        w.says(ASKED + " | tail -1", "pair 02:00:00:00:00:16")
        w.app.until(lambda s: "Connected" in w.picked(s), 8)
        self.assertIn("New Mouse", w.picked(w.app.state()))      # among the paired now, the pick with it
        self.to(w, "Show unnamed")
        w.app.press("Return")
        self.assertTrue(w.app.until(lambda s: any("02-00" in n for n in self.names(s)), 8))
        w.app.press("g", "g", "Return")
        w.says(ASKED + " | tail -1", "power off")
        s = w.app.until(lambda s: "MX Keys" not in self.names(s), 8)
        self.assertIn("Devices", self.names(s))


if __name__ == "__main__":
    unittest.main()
