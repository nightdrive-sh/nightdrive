#!/usr/bin/env python3
"""Claude › Access › Notes in Settings: the folders Claude uses without asking (#6069), ticked by the user in the area's
details. In a home of the test's own with made-up notes, whose access file the keys change."""
# verify-scans: config/settings/access/* config/mcp/access.py config/mcp/areas.py plugins/notes/lib/folders.py
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
sys.path.insert(1, str(ROOT / "config/settings"))
import appkeys  # noqa: E402
import testhome  # noqa: E402

ACCESS = ".config/nightdrive/claude-access.json"


def fill(home, env):
    testhome.fill(home, env)
    env.pop("NOTES_DIR", None)
    for f in ("Shared/Kernel.md", "Shared/Topics/Fonts.md", "Work/Plan.md"):
        (home / "Notes" / f).parent.mkdir(parents=True, exist_ok=True)
        (home / "Notes" / f).write_text("made up\n")
    active = home / ".local/state/nightdrive/plugins.d/active"
    active.parent.mkdir(parents=True, exist_ok=True)
    active.write_text(f"notes\t{ROOT}/plugins/notes\n")


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Folders(unittest.TestCase):
    def setUp(self):
        self.app = appkeys.App("config/settings", fill, testhome.STUBS)
        self.addCleanup(self.app.close)
        self.app.until(lambda s: s["rows"])
        self.app.call("settings", "openView", "claude", "claude-access", "notes details")
        self.shown("Shared/Topics")

    def shown(self, text):
        s = self.app.until(lambda s: any(text in t for t in s["texts"]), 15)
        self.assertTrue([t for t in s["texts"] if text in t], (text, s["texts"]))
        return s

    def ticked(self):
        path = self.app.home / ACCESS
        return json.loads(path.read_text()).get("options", {}).get("notes", {}).get("folders", []) if path.exists() else []

    def test_ticked_and_taken_off(self):
        self.app.press("Space")                             # the first: Shared
        self.app.until(lambda _: self.ticked() == ["Shared"], 10)
        self.assertEqual(self.ticked(), ["Shared"])
        self.app.until(lambda s: sum("except in Shared" in t for t in s["texts"]) == 4, 15)
        s = self.app.state()
        # The row behind and the details' own headings, for Read and Delete (Modify is Allow)
        self.assertEqual(sum("except in Shared" in t for t in s["texts"]), 4, s["texts"])
        self.assertIn("In Shared, so without asking too.", s["texts"])
        self.app.press("Space")
        self.app.until(lambda _: self.ticked() == [], 10)
        self.assertEqual(self.ticked(), [])

    def test_renamed(self):
        self.app.press("Space")
        self.shown("except in Shared")
        (self.app.home / "Notes/Shared").rename(self.app.home / "Notes/Old")
        (self.app.home / "Notes/Shared").mkdir()            # another folder by that name
        self.app.press("Escape")
        # Read anew as the choices' file changes
        path = self.app.home / ACCESS
        path.write_text(path.read_text() + "\n")
        self.app.call("settings", "openView", "claude", "claude-access", "notes details")
        self.shown("Not in use: the folder was renamed or removed")
        s = self.app.until(lambda s: not any("except in" in t for t in s["texts"]), 10)
        self.assertFalse([t for t in s["texts"] if "except in" in t])


if __name__ == "__main__":
    unittest.main()
