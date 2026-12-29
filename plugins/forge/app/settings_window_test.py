#!/usr/bin/env python3
"""Forge's settings (⌘,) with the keys (#6271): `.github/ci/check.py --test plugins/forge/app/settings_window_test.py`.
The window offscreen with the real nightforge, whose OctoPrint is lib/fake_octoprint.py and whose keyring is a folder."""
import json
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
sys.path.insert(0, str(ROOT / "plugins/forge/lib"))
import appkeys  # noqa: E402
import fake_octoprint  # noqa: E402

# A file per address, whose name is its characters without the signs
KEYRING = """#!/bin/sh
for a in "$@"; do last=$a; done
file="$HOME/keyring-$(printf %s "$last" | tr -dc a-z0-9)"
case $1 in
    store) cat > "$file" ;;
    lookup) cat "$file" 2>/dev/null ;;
    *) exit 1 ;;
esac
"""
KEY = "made-up"
ANSWERS, SILENT = "OctoPrint answers.", "OctoPrint doesn't answer at this address."
UNSAVED = "The new address and key are not saved yet."


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Settings(unittest.TestCase):
    def open(self, printer=True, **kept):
        self.server = fake_octoprint.serve(0, KEY)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]

        def fill(home, env):
            for k in [k for k in env if k.startswith("FORGE_")]:
                del env[k]
            self.file = Path(env.get("XDG_CONFIG_HOME") or home / ".config") / "nightdrive/forge.json"
            self.file.parent.mkdir(parents=True, exist_ok=True)
            self.file.write_text(json.dumps({"library": str(home / "Prints"), **({"octoprint": self.url} if printer else {}), **kept}))
            if printer:
                self.keyring(home, self.url).write_text(KEY)
        self.app = appkeys.App("plugins/forge/app", fill, stubs={"secret-tool": KEYRING})
        self.addCleanup(self.app.close)
        self.app.press("ctrl+,")
        self.app.until(self.read)

    @staticmethod
    def read(s):
        """The settings are there, and nothing is being asked"""
        return "Connection" in s["texts"] and "Asking the printer…" not in s["texts"]

    @staticmethod
    def keyring(home, url):
        return home / ("keyring-" + "".join(c for c in url if c.isascii() and c.isalnum()))

    def kept(self):
        return json.loads(self.file.read_text())

    def sees(self, *texts):
        s = self.app.until(lambda s: all(t in s["texts"] for t in texts))
        for t in texts:
            self.assertIn(t, s["texts"])

    def test_set_up(self):
        # Straight in the address; ⏎ goes to the key, and there saves both
        self.open(printer=False)
        self.sees("Enter the address and the key, then save them.")
        self.app.press(*self.url, "Return")
        self.sees(UNSAVED)
        self.assertNotIn("octoprint", self.kept())
        self.app.press(*KEY, "Return")
        self.sees(ANSWERS, "Saved. Enter a new one to replace it.")
        self.assertEqual(self.kept()["octoprint"], self.url)
        self.assertEqual(self.keyring(self.app.home, self.url).read_text(), KEY)

    def test_leaving_the_address_saves_nothing(self):
        self.open()
        self.sees(ANSWERS)
        self.app.press("Return", *"http://127.0.0.1:1", "Down")
        self.sees(UNSAVED)
        self.assertEqual(self.kept()["octoprint"], self.url)
        # By the button; the address that doesn't answer is saved and told, with the panel open
        self.app.press("Return", *"other", "Down", "Return")
        self.sees(SILENT)
        self.assertEqual(self.kept()["octoprint"], "http://127.0.0.1:1")
        # A closed panel forgets what wasn't saved
        self.app.press("Up", "Up", "Return", *self.url, "Tab", "Up", "Escape", "ctrl+,")
        self.sees(SILENT)
        self.assertEqual(self.kept()["octoprint"], "http://127.0.0.1:1")

    def test_an_address_without_its_beginning(self):
        # Shown as it was saved, and nothing is left to save; an emptied one comes back
        self.open(printer=False)
        self.app.press("Tab", *KEY, "shift+Tab", *self.url.removeprefix("http://"), "Return")
        self.sees(ANSWERS, self.url)
        self.app.press("Return", "BackSpace", "Down")
        self.sees(ANSWERS, self.url)

    def test_another_commands_failure(self):
        # One that waits in the same queue as a setting is told in the window, not lost
        self.open()
        self.app.call("forge", "add", "/none.stl")
        self.app.press("End", "Left")
        s = self.app.until(lambda s: any("none.stl" in t for t in s["texts"]))
        self.assertTrue(any("none.stl" in t for t in s["texts"]), s["texts"])
        self.assertEqual(self.kept()["guard_sure"], "pause")

    def test_a_wrong_key(self):
        self.open()
        self.app.press("Down", "Return", *"wrong", "Return")
        s = self.app.until(lambda s: ANSWERS not in s["texts"] and UNSAVED not in s["texts"] and self.read(s))
        self.assertTrue(any("key" in t.lower() and "octoprint" in t.lower() and "nightforge" not in t for t in s["texts"]
                            if not t.startswith("Make one")), s["texts"])

    def test_the_rest_is_saved_at_once(self):
        self.open()
        new = self.app.home / "Other"
        self.app.press("Down", "Down", "Return", *str(new), "Return")
        self.assertEqual(self.kept()["library"], str(new))
        self.app.press("Down", "Return", *"22-6", "Down")
        self.assertEqual(self.kept()["quiet"], "22:00-06:00")
        self.app.press("Left")
        self.assertEqual(self.kept()["guard_sure"], "pause")
        self.app.press("Left")
        self.assertEqual(self.kept()["guard_sure"], "tell")
        self.sees("Only tell me")
        # Hours that aren't: told on the row, the old ones kept; empty turns them off
        self.app.press("Up", "Return", *"soon", "Return")
        s = self.app.until(lambda s: any(t.startswith("Quiet hours are two times") for t in s["texts"]))
        self.assertTrue(any(t.startswith("Quiet hours are two times") for t in s["texts"]), s["texts"])
        self.assertEqual(self.kept()["quiet"], "22:00-06:00")
        # Esc takes the error away with what was typed
        s = self.app.press("Return", "Escape")
        self.assertFalse(any(t.startswith("Quiet hours are two times") for t in s["texts"]), s["texts"])
        self.app.press("Return", "BackSpace", "Return")
        self.assertEqual(self.kept()["quiet"], "off")
        self.app.press("Escape")
        self.assertEqual(self.app.state()["panels"], [])

    def test_while_it_prints(self):
        self.open()
        with self.server.RequestHandlerClass.printer.lock:
            p = self.server.RequestHandlerClass.printer
            p.files["it.gcode"] = b"G28"
            p.selected, p.state, p.started = "it.gcode", "Printing", time.time()
        self.sees("You can change this when the print is ready.")
        self.app.press("Home", "Return", *"x", "Return")
        self.assertEqual(self.kept()["octoprint"], self.url)


if __name__ == "__main__":
    unittest.main()
