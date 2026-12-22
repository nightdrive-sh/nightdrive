#!/usr/bin/env python3
"""The shared keys in Tasks' window (kit/appkeys_case.py, #5667), on five made-up tasks in a project of their own. No task
runs: `claude`, systemd and ssh are stand-ins in testwin's home."""
import datetime
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402

TITLES = ("Ash", "Birch", "Cedar", "Elm", "Fir")
TASK = ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Nightdrive//Tasks//EN\r\nBEGIN:VTODO\r\nUID:made-up-%d\r\n"
        "DTSTAMP:20260101T10000%dZ\r\nCREATED:20260101T10000%dZ\r\nSUMMARY:%s\r\nX-NIGHTDRIVE-NUMBER:%d\r\n"
        "DUE;VALUE=DATE:%s\r\nSTATUS:NEEDS-ACTION\r\nEND:VTODO\r\nEND:VCALENDAR\r\n")


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Tasks(appkeys_case.Case):
    APP, FOLDER = "tasks", "plugins/tasks/app"
    # Today, a project (7: Plain, with its Project Manager beside it), the sidebar at Today, a task's page
    PLACES = {"list": ["j", "j"], "project": ["7", "j"], "sidebar": ["j", "h"], "page": ["j", "Return"],
              "narrow list": ["j", "j"], "narrow sidebar": ["j", "h"]}
    STUBS = {name: "#!/bin/sh\nexit 1\n" for name in ("systemctl", "systemd-run", "wl-copy", "wl-paste", "xdg-open")}
    STAYS = ("lib/watch.py",)

    STILL = {("page", "o"): "the page is open: → l go on to its message field, o has nothing to open"}

    def right(self, token, a, b):
        page = not a["rows"] and not self.side(a)
        if page and token in ("h", "←"):
            return bool(b["rows"])                      # back to the list
        if page and token in ("d", "Del", "⌘⌫"):
            return self.count(b) == len(TITLES) - 1      # to the trash, and the page with it
        if token == "⌘J":                               # beside the project already: hidden
            return "Project Manager" in a["texts"] and "Project Manager" not in b["texts"]
        if token == "Ctrl↑" and not a["nav"] and not self.side(b):
            return a["texts"] != b["texts"]             # the sidebar is hidden: another view's tasks
        return super().right(token, a, b)

    @classmethod
    def fill(cls, home, env):
        for name in ("Plain", "Other"):
            folder = home / ".local/share/nightdrive/tasks" / name.lower()
            folder.mkdir(parents=True)
            (folder / "displayname").write_text(name + "\n")
        today = datetime.date.today().strftime("%Y%m%d")
        for i, title in enumerate(TITLES):
            (folder.with_name("plain") / ("made-up-%d.ics" % i)).write_text(TASK % (i, i, i, title, i + 1, today), newline="")

    def test_page_and_back(self):
        """Tab on a page goes to the sidebar beside it and back to the same page; ⌘⌫ in the sidebar isn't the page's."""
        app, page = self.go("page")
        side = app.press("Tab")
        self.assertTrue(self.side(side))
        self.assertFalse(side["rows"], "the page closed")
        back = app.press("Tab")
        self.assertFalse(self.side(back))
        self.assertEqual(back["texts"], page["texts"])
        # Its field takes the keys with it: Esc there is back on the page, not on the project
        app.press("Tab")
        self.assertTrue(app.press("m", quiet=300)["field"])
        self.assertFalse(self.side(app.press("Escape")))

    def ready(self, s):
        return any(n["label"] == "Plain" for n in s["nav"])


if __name__ == "__main__":
    appkeys_case.main()
