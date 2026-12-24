#!/usr/bin/env python3
"""Settings' headphones and printers (#5877): what their pages show, and what each row asks of the scripts, which are made up
(testdevices.py): nothing is printed or connected."""
# verify-scans: config/settings/*.qml config/settings/*.js config/settings/testdevices.py config/settings/pages/*.json config/quickshell/prefs/*
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import testdevices as made  # noqa: E402
from backup_test import Page, names  # noqa: E402
from moved_test import appkeys  # noqa: E402

LAST = "tail -1 ~/devices.asked 2>/dev/null"


class Devices(Page):
    def window(self, page, row, **files):
        w = Page.window(self)
        for name, data in files.items():
            made.put(w.app.home, name, data)
        w.go("region")
        w.go(page, row)
        return w

    def open(self, w, first):
        w.app.press("Return")
        self.row(w, first)
        return w.app.state(200)

    def type(self, w, text):
        w.app.press(*({" ": "Space"}.get(c, "shift+" + c.lower() if c.isupper() else c) for c in text))

    def choose(self, w, row, *keys):
        """Opens a choice and picks from it."""
        self.to(w, row)
        w.app.press("Return", quiet=300)
        w.app.press(*keys, "Return", quiet=300)


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Headphones(Devices):
    def test_headphones(self):
        w = self.window("sound", "headphones")
        w.shows("Made-up Pods")
        s = self.open(w, "Listening mode")
        self.assertEqual(names(s), ["Made-up Pods", "Left", "Right", "Case", "Listening mode", "Use for", "Equalizer", "Volume limit", "AirPods settings…", "EasyEffects…", "Disconnect"])
        self.row(w, "Left", "83% · in ear")
        self.row(w, "Case", "40% · charging")
        w.sh("touch ~/hold")
        self.choose(w, "Listening mode", "Down")
        w.says(LAST, "eq anc Transparency")
        self.row(w, "Listening mode", "Switching…")
        w.sh("rm ~/hold")
        self.row(w, "Listening mode", "Transparency")
        self.choose(w, "Use for", "Down")
        w.says(LAST, "bt-mic use bluez_card.AA_BB_CC_00_00_01")
        self.row(w, "Use for", "Calls")
        self.choose(w, "Equalizer", "Down")             # Neutral is in use: the next is Bass
        w.app.press("Escape")
        w.says(LAST, "eq set Bass")
        self.row(w, "Equalizer", "Bass")
        self.to(w, "Volume limit")
        w.app.press("Right", "Right")
        w.says(LAST, "eq max-volume 60")                # both steps in one
        w.app.press(*["Right"] * 9)
        self.row(w, "Volume limit", "Off")
        w.says("jq .maxVolume ~/head.json", "100")
        self.to(w, "AirPods settings")
        w.app.press("Return")
        w.says("grep airpods ~/called", "ipc call airpods open")
        self.to(w, "Disconnect")
        w.app.press("Return")
        self.row(w, "No headphones connected")
        w.app.press("Escape")
        self.row(w, "Headphones", "Not connected")

    def test_a_switch_that_fails(self):
        w = self.window("sound", "headphones", head={**made.HEAD, "airpods": None, "battery": "70", "ancModes": [], "default": False})
        self.assertEqual(names(self.open(w, "Use for"))[:3], ["Made-up Pods", "Battery", "Use for"])
        self.row(w, "Made-up Pods", "another output")
        w.sh("touch ~/refuse")
        self.choose(w, "Use for", "Down")
        self.row(w, "Use for", "It didn’t switch")


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Printers(Devices):
    def test_printers(self):
        w = self.window("system", "printers")
        w.shows("2 jobs")
        s = self.open(w, "Office Laser")
        self.assertEqual(names(s), ["Office Laser", "Attic Ink", "Report.pdf", "Tickets.pdf", "Print a test page on Office Laser", "Print a test page on Attic Ink"])
        self.row(w, "Office Laser", "Black toner: 43 %")
        self.row(w, "Attic Ink", "Out of paper")
        self.to(w, "Attic Ink")
        w.app.press("Return")
        self.row(w, "Attic Ink", "Default")
        w.says("grep -c 'printers default attic --json' ~/nightdrive.asked", "1")
        self.to(w, "Report.pdf")
        s = w.app.press("d", quiet=300)
        self.assertIn("Cancel printing “Report.pdf”?", s["texts"])
        w.app.press("Escape", quiet=300)
        self.assertEqual(w.sh("grep -c 'printers cancel' ~/nightdrive.asked"), "0")
        w.app.press("d", "Return", quiet=300)
        w.says("grep -c 'printers cancel 7 --json' ~/nightdrive.asked", "1")
        w.app.until(lambda s: "Report.pdf" not in names(s), 8)
        self.assertNotIn("Report.pdf", names(w.app.state()))
        self.to(w, "Print a test page on Attic")
        s = w.app.press("Return", quiet=300)
        self.assertIn("One page on Attic Ink.", s["texts"])
        w.app.press("Escape", quiet=300)
        self.assertEqual(w.sh("grep -c testpage ~/nightdrive.asked"), "0")
        w.app.press("Return", "Return", quiet=300)
        w.says("grep -c 'printers testpage attic --json' ~/nightdrive.asked", "1")

    def test_what_fails_is_said(self):
        w = self.window("system", "printers")
        self.open(w, "Report.pdf")
        w.sh("echo 'The queue is gone' > ~/refuse")
        self.to(w, "Report.pdf")
        w.app.press("Return", "Return", quiet=300)
        self.row(w, "It didn’t go through", "The queue is gone")
        self.assertNotIn("Cancelling", self.row(w, "Report.pdf"))

    def test_none_and_without_the_service(self):
        w = Page.window(self)
        w.sh("rm ~/.cache/nightdrive/printers.json")
        w.go("system")
        self.row(w, "Printers", "2 jobs")               # asked of the command
        made.put(w.app.home / ".cache/nightdrive", "printers", {"network": None, "printers": [], "jobs": [], "default": None, "error": None})
        made.put(w.app.home, "printers", {"printers": [], "jobs": []})
        w.go("region")
        w.go("system", "printers")
        self.row(w, "Printers", "None here")
        self.assertEqual(names(self.open(w, "No printers on this network")), ["No printers on this network"])


if __name__ == "__main__":
    unittest.main()
