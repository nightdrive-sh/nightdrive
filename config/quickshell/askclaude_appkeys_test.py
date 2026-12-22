#!/usr/bin/env python3
"""The shared keys in an Ask Claude window (kit/appkeys_case.py, #5667): AskClaudeWindow alone in a small shell of its own,
in the desktop's folder's place. No Claude: testwin's home has a stand-in that refuses, and the settings say the tools
are on, so the field shows."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402

SHELL = """import Quickshell
import qs.kit
ShellRoot { AskClaudeWindow { conversationId: "00000000-0000-4000-8000-000000000000"; AppTestKeys {} } }
"""


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class AskClaude(appkeys_case.Case):
    APP, FOLDER = "ask-claude", "config/quickshell"
    PLACES = {"field": []}
    # The window is a chat: what types a letter types it (test_typed)
    SKIP = {**{t: "typed into the field" for t in appkeys_case.OWNER if len(t) == 1 and t.isascii() or t in ("gg", "⇧G", "1–9", "⌥A–Z")},
            "⌘,": "it opens the launcher's page, in the desktop's own shell"}
    STAND_INS = {"config/quickshell/shell.qml": SHELL}
    STAYS = ("tail -F",)

    @classmethod
    def fill(cls, home, env):
        (home / ".claude.json").write_text(json.dumps({"mcpServers": {"nightdrive": {
            "command": str(home / ".local/bin/nightdrive"), "args": ["mcp"]}}}))

    def ready(self, s):
        return s["field"]

    def test_typed(self):
        app = self.fresh()
        self.assertEqual(app.press(*"jgG1/?nd")["typed"], "jgG1/?nd")
        self.assertTrue(app.press("ctrl+/")["sheet"])


if __name__ == "__main__":
    appkeys_case.main()
