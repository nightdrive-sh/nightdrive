#!/usr/bin/env python3
"""Settings' Wi-Fi (#5874): the pick and the scroll stay where they were as networks come and go. Every one is made up
(testnet.py)."""
# verify-scans: config/settings/*.qml config/settings/*.js config/settings/testnet.py config/settings/pages/*.json config/quickshell/prefs/* config/quickshell/WifiState.qml config/quickshell/WifiStuck.qml config/quickshell/BluetoothState.qml config/quickshell/BluetoothDevices.js config/quickshell/Nmcli.js config/quickshell/TailscaleState.qml config/hypr/scripts/places config/hypr/scripts/places.py config/hypr/scripts/wifi-saved config/hypr/scripts/wifi-info config/settings/netcase.py
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from netcase import ASKED, Net  # noqa: E402
from moved_test import Window, appkeys  # noqa: E402


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Pick(Net):
    def test_the_pick_stays_on_its_network(self):
        w = Window(self)
        self.wifi(w)
        s = self.to(w, "Neighbour")
        self.change(w, "net.json", lambda n: n.update(air=[["New", 90, "WPA2"], ["Newer", 88, "WPA2"], ["Neighbour", 86, "WPA2"], *n["air"][:2], n["air"][3]]))
        s = w.app.until(lambda s: "Newer" in self.names(s), 10)
        self.assertEqual(self.names(s)[1:6], ["Home", "New", "Newer", "Neighbour", "Office"])
        self.assertIn("Neighbour", w.picked(s))
        # A network that goes as its password is typed, and comes back: the password is still for that one
        w.app.press("Return", quiet=300)
        self.type(w, "open")
        self.change(w, "net.json", lambda n: n.update(air=[["Another", 99, "WPA2"], *n["air"]]))
        w.app.state(4000)
        self.type(w, " sesame")
        w.app.press("Return")
        w.says(ASKED + " | tail -1", "joined Neighbour [open sesame]")

    def test_one_that_goes_leaves_no_pick(self):
        w = Window(self)
        self.wifi(w)
        self.to(w, "Neighbour")
        self.change(w, "net.json", lambda n: n["air"].pop(2))
        w.app.until(lambda s: "Neighbour" not in self.names(s), 10)
        self.assertEqual(w.picked(w.app.press("Return")), "")       # not the open Cafe that took its place
        self.change(w, "net.json", lambda n: n["air"].append(["Neighbour", 40, "WPA2"]))
        w.app.until(lambda s: "Neighbour" in w.picked(s), 10)
        self.assertIn("Neighbour", w.picked(w.app.state()))
        w.go("bluetooth")
        self.to(w, "Headphones")
        self.change(w, "bt.json", lambda b: b["devices"].pop("02:00:00:00:00:12"))
        w.app.until(lambda s: "Headphones" not in self.names(s), 10)
        w.app.press("Return", quiet=500)
        self.assertEqual(w.sh(ASKED), "")

    def test_the_list_stays_where_it_was_scrolled(self):
        shell = (Path(__file__).resolve().parent / "shell.qml").read_text().replace('target: "settings"', """target: "settings"
            function to(y: int): void { list.contentY = y }
            function at(): string { const i = list.itemAtIndex(list.indexAt(200, list.contentY + 200)); return i.row.name + " " + Math.round(i.y - list.contentY) }""")
        w = Window(self, stand_ins={"config/settings/shell.qml": shell})
        self.change(w, "net.json", lambda n: n["air"].extend(["Far %02d" % i, 29 - i // 2, "WPA2"] for i in range(30)))
        self.wifi(w)
        w.app.call("settings", "to", "500")
        w.app.state(300)
        was = w.app.call("settings", "at").strip()
        self.assertIn("Far", was)
        self.change(w, "net.json", lambda n: n["air"].extend([["New", 90, "WPA2"], ["Newer", 88, "WPA2"]]))
        w.app.state(4500)
        self.assertEqual(w.app.call("settings", "at").strip(), was)
        self.assertIn("Newer", self.names(w.app.press("g", "g", quiet=300)))
        self.assertIn("Wi-Fi", w.picked(w.app.state()))


if __name__ == "__main__":
    unittest.main()
