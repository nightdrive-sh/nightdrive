#!/usr/bin/env python3
"""The shared keys in Calendar's window (kit/appkeys_case.py, #5667), on made-up events of these days in two calendars."""
import datetime
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402

EVENT = ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Nightdrive//appkeys_test//EN\r\nBEGIN:VEVENT\r\nUID:made-up-%d\r\n"
         "DTSTAMP:20260101T100000Z\r\nDTSTART;VALUE=DATE:%s\r\nSUMMARY:Event %d\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")


@unittest.skipUnless(appkeys.available() and shutil.which("khal"), "needs Quickshell (qs) and khal")
class Calendar(appkeys_case.Case):
    APP, FOLDER = "calendar", "plugins/calendar/app"
    PLACES = {"month": [], "agenda": ["A", "j"], "sidebar": ["Tab", "j"], "narrow agenda": ["A", "j"]}
    # ⌘R syncs: no server is asked
    STUBS = {"vdirsyncer": "#!/bin/sh\n", "secret-tool": "#!/bin/sh\nexit 1\n"}

    SKIP = {"⇧↑": "nothing is marked in Calendar: as ↑", "⇧↓": "nothing is marked in Calendar: as ↓"}

    def right(self, token, a, b):
        # The month's picked day is a cell, not a row: another one than today shows the button to go to today
        if not a["rows"] and not self.side(a) and token in ("↑", "↓", "j", "k"):
            return "Today" in b["texts"] and not self.side(b)
        return super().right(token, a, b)

    @classmethod
    def fill(cls, home, env):
        conf = home / ".config/contacts/accounts.conf"
        conf.parent.mkdir(parents=True, exist_ok=True)
        conf.write_text("[account one]\ntype = carddav\naddress = one@example.com\nurl = https://example.invalid/\n"
                        "caldav-url = https://example.invalid/\npassword-cmd = true\n")
        for i in range(5):
            folder = home / ".local/share/calendar/one" / ("home" if i % 2 else "work")
            folder.mkdir(parents=True, exist_ok=True)
            day = datetime.date.today() + datetime.timedelta(days=i)
            (folder / ("made-up-%d.ics" % i)).write_text(EVENT % (i, day.strftime("%Y%m%d"), i), newline="")

    def ready(self, s):
        return len(s["nav"]) == 3 and any(t.startswith("Event ") for t in s["texts"])


if __name__ == "__main__":
    appkeys_case.main()
