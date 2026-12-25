#!/usr/bin/env python3
"""Settings' Network (#5874): the places its networks tell of, and Tailscale. Every one is made up
(testnet.py)."""
# verify-scans: config/settings/*.qml config/settings/*.js config/settings/testnet.py config/settings/pages/*.json config/quickshell/prefs/* config/quickshell/WifiState.qml config/quickshell/WifiStuck.qml config/quickshell/BluetoothState.qml config/quickshell/BluetoothDevices.js config/quickshell/Nmcli.js config/quickshell/TailscaleState.qml config/hypr/scripts/places config/hypr/scripts/places.py config/hypr/scripts/wifi-saved config/hypr/scripts/wifi-info config/settings/netcase.py
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from netcase import ASKED, Net  # noqa: E402
from moved_test import Window, appkeys  # noqa: E402


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Places(Net):
    def test_places_follow_the_network(self):
        w = Window(self)
        w.go("network", "places")
        w.app.press("Return")
        w.app.until(lambda s: "Home" in self.names(s), 8)
        self.change(w, "net.json", lambda n: n.update(active="Office"))
        self.assertTrue(w.app.until(lambda s: "Office" in self.names(s), 10))

    def test_places(self):
        w = Window(self)
        wifi_of = "jq -c '[.places[] | {(.name): .wifi}] | add' ~/.config/nightdrive/places.json"
        w.go("network", "places")
        w.app.press("Return")
        s = w.app.until(lambda s: "Work" in self.names(s), 8)
        self.assertEqual(self.names(s), ["Home", "Work", "Gym"])
        self.assertIn("Not a location", w.picked(w.app.press("g", "g")))
        s = w.app.press("Return", quiet=300)
        self.assertEqual(self.names(s), ["Work", "Gym", "New location…"])
        w.app.press("Return")
        w.says(wifi_of, '{"Work":["Office","Home"],"Gym":["Gym 5G"]}')
        w.app.state(600)
        w.app.press("Return")
        w.says(wifi_of, '{"Work":["Office"],"Gym":["Gym 5G"]}')
        self.to(w, "New location")
        w.app.press("Return", quiet=300)
        self.type(w, "gym")
        s = w.app.press("Return", quiet=300)
        self.assertIn("There is a location by that name already", s["texts"])
        w.app.press("ctrl+a")
        self.type(w, "cottage")
        w.app.press("Return")
        w.says(wifi_of, '{"Work":["Office"],"Gym":["Gym 5G"],"cottage":["Home"]}')
        w.app.press("Escape")
        w.shows("cottage")
        self.to(w, "Gym")
        s = w.app.press("Return", quiet=300)
        self.assertEqual(self.names(s), ["Gym 5G", "Add Home", "Add another network…", "Remove Gym"])
        w.app.press("d", quiet=300)
        w.app.press("Return")
        w.says(wifi_of, '{"Work":["Office"],"Gym":[],"cottage":["Home"]}')
        self.to(w, "Add another")
        w.app.press("Return", quiet=300)
        self.type(w, "gym guest")
        w.app.press("Return")
        w.says(wifi_of, '{"Work":["Office"],"Gym":["gym guest"],"cottage":["Home"]}')
        self.to(w, "Remove Gym")
        w.app.press("Return", quiet=300)
        w.app.press("Return")
        w.says(wifi_of, '{"Work":["Office"],"cottage":["Home"]}')
        s = w.app.until(lambda s: self.names(s) == ["Home", "Work", "cottage"], 8)       # its page closed
        self.assertTrue(s, w.app.state()["rows"])
        w.sh("nightdrive=1; ~/.config/hypr/scripts/places add lab Lab")          # from elsewhere: there as the page opens anew
        w.app.press("Escape", quiet=200)
        w.app.press("Return")
        self.assertTrue(w.app.until(lambda s: "lab" in self.names(s), 8))

    def test_a_place_that_cannot_be_says_why(self):
        w = Window(self)
        w.go("network", "places")
        w.app.press("Return", quiet=500)
        w.app.press("g", "g", "Return", quiet=300)
        self.to(w, "New location")
        w.app.press("Return", quiet=300)
        self.type(w, "x" * 80)
        w.app.press("Return")
        self.assertTrue(w.app.until(lambda s: any("at most" in t for t in s["texts"]), 6))

    def test_tailscale(self):
        w = Window(self)
        w.go("network", "tailscale")
        w.shows("On")
        w.app.press("Return")
        s = w.app.until(lambda s: "server" in self.names(s), 8)
        self.assertEqual(self.names(s), ["Tailscale", "laptop", "phone", "server", "attic", "sams-pc", "Admin console"])
        self.to(w, "server")
        self.change(w, "tail.json", lambda t: t["Peer"].update(e={**t["Peer"]["a"], "DNSName": "aaa.example.ts.net.", "TailscaleIPs": ["100.64.0.9"]}))
        s = w.app.until(lambda s: "aaa" in self.names(s), 8)
        self.assertIn("server", w.picked(s))
        w.app.press("Return")
        w.says("cat ~/copied", "100.64.0.2")
        w.app.press("g", "g", "Return")
        w.says(ASKED, "tailscale down")
        w.app.until(lambda s: len(s["rows"]) == 1, 8)
        w.sh("touch ~/refuse")
        w.app.press("Return")
        w.shows("Permission denied")
        self.change(w, "tail.json", lambda t: t.update(BackendState="NeedsLogin"))
        s = w.app.until(lambda s: "Log in" in self.names(s), 8)
        w.app.press("Return")                               # the switch logs in too: up would only wait
        w.says(ASKED + " | tail -1", "login")
        w.shows("Finish logging in")


if __name__ == "__main__":
    unittest.main()
