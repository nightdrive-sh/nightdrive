#!/usr/bin/env python3
"""Settings' rules (#5877): the user's own, removed after a question, and the default notifications on and off. The
script is the checkout's, on a throwaway home."""
# verify-scans: config/settings/*.qml config/settings/*.js config/settings/testdevices.py config/settings/pages/*.json config/quickshell/prefs/*
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[1] / "companion/lib"))
import phones  # noqa: E402
from backup_test import Page, names  # noqa: E402
from devices_test import Devices  # noqa: E402
from moved_test import SCRIPTS, appkeys  # noqa: E402


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Rules(Devices):
    def test_rules(self):
        rules = SCRIPTS + "rules "
        w = Page.window(self)
        w.go("behaviour", "rules")
        w.shows("None")
        w.sh(rules + "add download.done --notify 'It is here' --label 'Downloads'")
        w.go("region")
        w.go("behaviour", "rules")
        w.shows("| 1")
        s = self.open(w, "Downloads")
        self.assertEqual(names(s), ["Downloads", "For a new one, ask Claude"])
        self.row(w, "Downloads", "Notify: It is here")
        s = w.app.press("Return", quiet=300)
        self.assertIn("Remove “Downloads”?", s["texts"])
        w.app.press("Escape", quiet=300)
        w.says(rules + "list --json | jq '.rules | length'", "1")
        w.app.press("d", "Return", quiet=300)
        self.row(w, "None yet: ask Claude for one")
        w.says(rules + "list --json | jq '.rules | length'", "0")
        w.says(rules + "list --removed --json | jq -r '.. | .label? // empty' | head -1", "Downloads")

    def test_a_rule_moves_to_the_hub(self):
        """One the Hub can run has a page with the switch; another only its removal (#5735)."""
        rules = SCRIPTS + "rules "
        service = ".local/share/nightdrive/remind-hub/service.json"
        w = Page.window(self)
        w.sh(rules + "add clock --at 07:00 --notify Morning --label Wake")
        w.sh(rules + "add download.done --notify 'It is here' --label Downloads")
        for name, data in ((service, {"on": True, "rules": 1, "hub": "hub1", "setup": {"where": "me@box"}}),
                           (".local/share/nightdrive/remind-hub/push/%s.json" % phones.host(), {"key": "k", "subs": {"p": {}}}),
                           (".config/nightdrive/hub.json", {"server": "hub1"})):
            made_up = w.app.home / name
            made_up.parent.mkdir(parents=True, exist_ok=True)
            made_up.write_text(json.dumps(data))
        w.go("behaviour", "rules")
        self.open(w, "Wake")
        self.assertEqual(names(self.open(w, "Run on the Hub")), ["Run on the Hub", "Remove"])
        w.app.press("Return", quiet=300)
        w.says(rules + "list --json | jq -c '[.rules[] | [.label, .hub]]'", '[["Wake",true],["Downloads",null]]')
        w.app.press("Escape", quiet=300)
        self.row(w, "Wake", "on the Hub")
        self.open(w, "Run on the Hub")
        w.app.press("Return", quiet=300)
        w.says(rules + "list --json | jq -c '[.rules[] | .hub]'", "[null,null]")

    def test_default_notifications(self):
        muted = SCRIPTS + "rules list --json | jq '[.defaults[] | select(.muted)] | length'"
        w = Page.window(self)
        w.go("behaviour", "default-notifications")
        w.shows("All on")
        self.open(w, "Battery low")
        s = w.app.state()
        ids = [r["text"] for r in s["rows"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.to(w, "Battery low")
        w.app.press("Return")
        w.says(muted, "1")
        w.app.press("Escape")
        self.row(w, "Nightdrive’s notifications", "1 off")
        w.app.press("Return")
        self.to(w, "Battery low")
        w.app.press("Return")
        w.says(muted, "0")


if __name__ == "__main__":
    unittest.main()
