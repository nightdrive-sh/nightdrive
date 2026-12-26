#!/usr/bin/env python3
"""Settings' Locations: the phone this computer notices, offered only where the computer is (#6003). Every network and
machine is made up (testnet.py). Apart from net_test.py, so the two run side by side."""
# verify-scans: config/settings/*.qml config/settings/*.js config/settings/testnet.py config/settings/pages/*.json config/quickshell/prefs/* config/quickshell/WifiState.qml config/quickshell/WifiStuck.qml config/quickshell/BluetoothState.qml config/quickshell/BluetoothDevices.js config/quickshell/Nmcli.js config/quickshell/TailscaleState.qml config/hypr/scripts/places config/hypr/scripts/places.py config/hypr/scripts/wifi-saved config/hypr/scripts/wifi-info config/settings/netcase.py config/hypr/scripts/place_near_watch.py config/hypr/scripts/place_near_net.py
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from netcase import Net  # noqa: E402
from moved_test import Window, appkeys  # noqa: E402


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Phone(Net):
    def test_the_phone_is_noticed_where_the_computer_is(self):
        w = Window(self)
        self.change(w, "net.json", lambda n: n.update(active="Office"))
        w.go("network", "places")
        w.app.press("Return")
        self.to(w, "Gym")
        s = w.app.press("Return", quiet=300)
        self.assertNotIn("Notice when you come and go", self.names(s))        # the computer isn't there
        w.app.press("Escape")
        self.to(w, "Work")
        w.app.press("Return")
        self.to(w, "Notice when")
        w.app.press("Return", quiet=300)
        w.app.press("Down", quiet=200)
        w.app.press("Return")
        w.says("jq -c '[.place, .phone]' ~/.config/nightdrive/places-notice.json", '["Work","phone"]')
        s = w.app.until(lambda s: any("Looking for the phone" in r["text"] for r in s["rows"]), 15)
        self.assertTrue(s, w.app.state()["rows"])
        self.to(w, "Notice when")
        w.app.press("Return", quiet=300)
        w.app.press("Up", quiet=200)
        w.app.press("Return")
        w.says("ls ~/.config/nightdrive/places-notice.json 2>/dev/null | wc -l", "0")


if __name__ == "__main__":
    unittest.main()
