#!/usr/bin/env python3
"""Settings' Network and Bluetooth (#5874): joining a network with its password, forgetting one, places, Tailscale and the
Bluetooth devices, and the pick staying on its row while they change. Every network and device is made up (testnet.py)."""
# verify-scans: config/settings/*.qml config/settings/*.js config/settings/testnet.py config/settings/pages/*.json config/quickshell/prefs/* config/quickshell/WifiState.qml config/quickshell/WifiStuck.qml config/quickshell/BluetoothState.qml config/quickshell/BluetoothDevices.js config/quickshell/Nmcli.js config/quickshell/TailscaleState.qml config/hypr/scripts/places config/hypr/scripts/places.py config/hypr/scripts/wifi-saved config/hypr/scripts/wifi-info
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import testnet  # noqa: E402
from moved_test import Window, appkeys  # noqa: E402

ASKED = "cat ~/net.asked 2>/dev/null"


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Net(unittest.TestCase):
    def names(self, s):
        return [r["text"].split(" | ")[0] for r in s["rows"]]

    def change(self, w, file, act):
        path = w.app.home / file
        data = json.loads(path.read_text())
        act(data)
        new = path.with_suffix(".new2")
        new.write_text(json.dumps(data))
        new.replace(path)

    def to(self, w, name):
        """The pick on the row by that name, with j."""
        w.app.until(lambda s: any(name in n for n in self.names(s)), 10)
        w.app.press("g", "g")
        for _ in range(20):
            s = w.app.state()
            if name in w.picked(s).split(" | ")[0]:
                return s
            w.app.press("j")
        self.fail("no row %s: %s" % (name, self.names(w.app.state())))

    def type(self, w, text):
        w.app.press(*("Space" if c == " " else c for c in text))

    def wifi(self, w):
        w.go("network", "wifi")
        w.shows("Home")
        w.app.press("Return", quiet=300)
        return w.app.until(lambda s: "Neighbour" in self.names(s), 10)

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

    def test_places_follow_the_network(self):
        w = Window(self)
        w.go("network", "places")
        w.app.press("Return")
        w.app.until(lambda s: "Home" in self.names(s), 8)
        self.change(w, "net.json", lambda n: n.update(active="Office"))
        self.assertTrue(w.app.until(lambda s: "Office" in self.names(s), 10))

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
