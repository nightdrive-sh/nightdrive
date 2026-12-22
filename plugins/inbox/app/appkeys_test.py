#!/usr/bin/env python3
"""The shared keys in Inbox's window (kit/appkeys_case.py, #5667), on six made-up messages."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Inbox(appkeys_case.Case):
    APP, FOLDER = "inbox", "plugins/inbox/app"
    PLACES = {"list": ["j"], "sidebar": ["Tab", "j"], "narrow list": ["j"], "narrow message": ["j", "l"]}

    def marked(self, s):
        # Its marks are the rows' selected; the bar over them counts them
        return next((int(t.split()[0]) for t in s["texts"] if t.endswith((" message selected", " messages selected"))), 0)

    @classmethod
    def fill(cls, home, env):
        for i in range(6):
            mid, at = "20260101-1000%02d-aaaa" % i, "2026-01-01T10:%02d:00+02:00" % i
            folder = home / ".local/share/nightdrive/inbox" / mid
            folder.mkdir(parents=True)
            (folder / "message.json").write_text(json.dumps({
                "v": 1, "id": mid, "title": "Message %d" % i, "body": "Made up", "at": at, "updated": at, "read": at,
                "archived_at": None, "host": "test", "from": {"kind": "app", "app": "Test"}, "task": None,
                "attachments": [], "actions": []}))


if __name__ == "__main__":
    appkeys_case.main()
