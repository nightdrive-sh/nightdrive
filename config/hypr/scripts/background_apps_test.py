#!/usr/bin/env python3
"""background-apps (#5270): the list of background apps is Nightdrive's file, the .local file and the choices made in
Settings › Apps › In the background, in that order. Run as a command in a throwaway HOME without Hyprland's variables,
so its `hyprctl reload` never runs. Run through .github/ci/check.py --test config/hypr/scripts/background_apps_test.py."""
import json
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "background-apps")

BUILT_IN = """# a comment
Deck = ^(sh\\.nightdrive\\.)?deck$
Slack = ^chrome-app\\.slack\\.com

WhatsApp = ^chrome-web\\.whatsapp\\.com
"""


class BackgroundApps(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = tmp.name
        self.hypr = os.path.join(self.home, ".config/hypr")
        os.makedirs(self.hypr)
        self.write("background-apps", BUILT_IN)
        self.env = {"HOME": self.home, "PATH": os.environ.get("PATH", "/usr/bin:/bin")}

    def write(self, name, text):
        with open(os.path.join(self.hypr, name), "w") as f:
            f.write(text)

    def run_tool(self, *args, ok=True):
        r = subprocess.run([TOOL, *args], capture_output=True, text=True, env=self.env)
        if ok:
            self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def listed(self):
        return self.run_tool().stdout.splitlines()

    def choices(self):
        p = os.path.join(self.home, ".config/nightdrive/settings/background.json")
        return json.load(open(p)) if os.path.exists(p) else {}

    def test_files_alone(self):
        self.assertEqual(self.listed(), ["Deck = ^(sh\\.nightdrive\\.)?deck$", "Slack = ^(chrome|brave|msedge|vivaldi)-app\\.slack\\.com",
                                         "WhatsApp = ^(chrome|brave|msedge|vivaldi)-web\\.whatsapp\\.com"])

    def test_local_file_adds_and_replaces(self):
        self.write("background-apps.local", "Signal = ^signal$\nSlack = ^slack$\n")
        self.assertEqual(self.listed(), ["Deck = ^(sh\\.nightdrive\\.)?deck$", "Slack = ^slack$",
                                         "WhatsApp = ^(chrome|brave|msedge|vivaldi)-web\\.whatsapp\\.com", "Signal = ^signal$"])
        by = {e["name"]: e["from"] for e in json.loads(self.run_tool("--json").stdout)}
        self.assertEqual(by, {"Deck": "nightdrive", "Slack": "local", "WhatsApp": "nightdrive", "Signal": "local"})

    def test_choose_an_app(self):
        self.run_tool("set", "Discord", "on", "^discord$")
        self.assertIn("Discord = ^discord$", self.listed())
        self.assertEqual(self.choices(), {"Discord": "^discord$"})
        # Off again: forgotten, not kept as "off"
        self.run_tool("set", "Discord", "off")
        self.assertNotIn("Discord = ^discord$", self.listed())
        self.assertEqual(self.choices(), {})

    def test_turn_off_a_listed_app_and_back(self):
        self.run_tool("set", "Slack", "off")
        self.assertNotIn("Slack = ^(chrome|brave|msedge|vivaldi)-app\\.slack\\.com", self.listed())
        slack = next(e for e in json.loads(self.run_tool("--json").stdout) if e["name"] == "Slack")
        self.assertEqual(slack, {"name": "Slack", "class": "^(chrome|brave|msedge|vivaldi)-app\\.slack\\.com", "from": "nightdrive", "on": False})
        self.run_tool("set", "Slack", "on")
        self.assertIn("Slack = ^(chrome|brave|msedge|vivaldi)-app\\.slack\\.com", self.listed())
        self.assertEqual(self.choices(), {})

    def test_unlisted_app_needs_its_class(self):
        r = self.run_tool("set", "Discord", "on", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.choices(), {})

    def test_bad_names_and_values(self):
        self.assertNotEqual(self.run_tool("set", "A = B", "on", "^x$", ok=False).returncode, 0)
        self.assertNotEqual(self.run_tool("set", "", "on", "^x$", ok=False).returncode, 0)
        self.assertNotEqual(self.run_tool("set", "X", "off", "^x$", ok=False).returncode, 0)
        # A broken choice (not a string) is left out, not a crash
        os.makedirs(os.path.join(self.home, ".config/nightdrive/settings"))
        with open(os.path.join(self.home, ".config/nightdrive/settings/background.json"), "w") as f:
            json.dump({"Odd": 5, "Good": "^good$"}, f)
        self.assertEqual(self.listed()[-1], "Good = ^good$")
        self.assertFalse(any(l.startswith("Odd") for l in self.listed()))

    def test_newline_in_a_synced_value(self):
        # Hand-edited or synced: a value with a line of its own would add an app matching every window
        os.makedirs(os.path.join(self.home, ".config/nightdrive/settings"))
        with open(os.path.join(self.home, ".config/nightdrive/settings/background.json"), "w") as f:
            json.dump({"X": "^x$\nAll = .*", "Y\nAll": "^y$"}, f)
        self.assertFalse(any(l.startswith(("All", "X", "Y")) for l in self.listed()))

    def test_another_class_for_a_listed_name(self):
        # A native app named like a listed web app (Slack): its own class replaces the line, and off turns it off
        self.run_tool("set", "Slack", "on", "^(com\\.slack\\.Slack|Slack)$")
        self.assertIn("Slack = ^(com\\.slack\\.Slack|Slack)$", self.listed())
        self.run_tool("set", "Slack", "off")
        self.assertFalse(any(l.startswith("Slack") for l in self.listed()))
        self.assertEqual(self.choices(), {"Slack": "off"})

    def test_regex_with_equals_sign(self):
        self.write("background-apps.local", "Eq = ^a=b$\n")
        self.assertIn("Eq = ^a=b$", self.listed())


if __name__ == "__main__":
    unittest.main()
