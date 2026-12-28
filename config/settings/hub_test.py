#!/usr/bin/env python3
"""Settings' Backup & Hub (#5876): the Hub's and the settings' sync and Companion, also when one fails or another computer changed
the same setting. Every status is made up (testbackup.py)."""
# verify-scans: config/settings/*.qml config/settings/*.js config/settings/testbackup.py config/settings/pages/*.json config/quickshell/prefs/*
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import testbackup as made  # noqa: E402
from backup_test import ACTS, TERMINAL, Page, appkeys, names  # noqa: E402


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Hub(Page):
    def test_the_hub(self):
        w = self.window()
        self.row(w, "Hub", "5 min ago")
        s = self.inside(w, "hub", "Sync now")
        self.assertEqual(names(s), ["Sync now", "Address", "The Hub’s backup", "Tasks", "Mail's notes", "Reminders and rules",
                                    "Syncs on every change, here or on the Hub"])
        self.to(w, "Sync now")
        w.app.press("Return")
        self.row(w, "Sync now", "Just now")
        w.says(ACTS, "hub sync --json")
        w.sh("echo 'Another sync runs' > ~/refuse")
        w.app.press("Return")
        self.row(w, "Sync now", "Another sync runs")
        self.to(w, "Address")
        w.app.press("c")
        w.says("cat ~/copied", "https://hub.example.ts.net:8470")
        made.put(w.app.home, "hub", made.hub(reminders={"on": True, "where": "me@box", "home": True}))
        self.row(w, "Reminders and rules", "On the Hub while this computer is off, with Home Assistant")
        made.put(w.app.home, "hub", made.hub(state="offline"))
        self.row(w, "Sync now", "Out of reach: the changes wait here")
        made.put(w.app.home, "hub", made.hub(state="hub_changed", url="https://hub.example.ts.net:8470/a b"))
        self.row(w, "Use the new Hub…")
        self.to(w, "Use the new Hub…")
        w.app.press("Return")
        w.says(TERMINAL + " | grep -c 'nightdrive hub join https://hub.example.ts.net:8470/a b$'", "1")
        w.app.press("Escape")
        self.row(w, "Hub", "Stopped")

    def test_the_settings_sync(self):
        w = self.window(sync=made.sync(here=["a", "b"], programs={"missing": [{"name": "GIMP"}], "removed_here": [{"name": "Chess"}]}))
        s = self.inside(w, "sync-settings", "Sync now")
        self.assertEqual(names(s), ["Sync now", "Install programs from your other computers…", "Removed on another computer, still here"])
        self.assertIn("2 changes here to send", s["rows"][0]["text"])
        w.app.press("Return")
        self.row(w, "Sync now", "Just now")
        w.says(ACTS, "sync --json")
        w.app.press("j", "Return")
        w.says(TERMINAL + " | grep -c 'nightdrive sync programs install$'", "1")

    def test_a_settings_sync_that_asks_or_fails(self):
        w = self.window(sync=made.sync(state="conflict", conflicts=[{"name": "theme.json › color"}]))
        self.row(w, "Sync settings", "Waits for your choice")
        self.inside(w, "sync-settings", "Choose between two values…")
        self.row(w, "Choose between two values…", "theme.json › color")
        w.app.press("Return")
        w.says(TERMINAL + " | grep -c 'nightdrive sync$'", "1")
        w.app.press("Escape")
        made.put(w.app.home, "sync", made.sync(state="error", error="git broke"))
        self.row(w, "Sync settings", "Failed")
        made.put(w.app.home, "sync", {"joined": False})
        self.inside(w, "sync-settings", "Sync settings…")
        w.app.press("Return")
        w.says(TERMINAL + " | grep -c 'nightdrive sync join$'", "1")

    def test_companion(self):
        w = self.window()
        self.row(w, "Companion", "Off")
        self.assertEqual(names(self.inside(w, "companion", "Companion")), ["Companion"])
        w.app.press("Return")
        self.row(w, "Address", "Open it in the browser")
        w.says("cat ~/companion.asked", "on")
        w.app.press("j", "Return")
        w.says("cat ~/copied", "https://laptop.example.ts.net:8443")
        w.sh("echo 'Tailscale said no' > ~/refuse")
        w.app.press("k", "Return")
        self.row(w, "Companion", "Tailscale said no")
        self.row(w, "Address")                                  # still on
        made.put(w.app.home, "companion", {"state": "off", "running": False, "url": "", "tailscale": False})
        self.row(w, "Needs Tailscale, logged in")
        w.app.press("Escape")
        self.row(w, "Companion", "Off")


if __name__ == "__main__":
    unittest.main()
