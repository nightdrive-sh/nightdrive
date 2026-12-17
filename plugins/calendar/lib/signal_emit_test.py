#!/usr/bin/env python3
"""Calendar's signals (signal_emit.py, sync_signals.py, remind.py's moments; #3770): python3 signal_emit_test.py.
A socket of the test's own stands in for the bus's emit socket and the folders are throwaway, so no bus or calendar
of the user's is touched."""

import datetime as dt
import json
import os
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TMP = tempfile.mkdtemp(prefix="calsig", dir="/tmp")   # a socket's path is at most 107 bytes
os.environ.update(XDG_RUNTIME_DIR=f"{TMP}/run", XDG_DATA_HOME=f"{TMP}/data", XDG_STATE_HOME=f"{TMP}/state",
                  XDG_CONFIG_HOME=f"{TMP}/config", TZ="Europe/Helsinki")
os.environ.pop("NIGHTDRIVE_MCP", None)
sys.path.insert(0, str(Path(__file__).resolve().parent))

import remind  # noqa: E402
import signal_emit  # noqa: E402
import sources  # noqa: E402
import sync_signals  # noqa: E402

ICS = """BEGIN:VCALENDAR\r
VERSION:2.0\r
BEGIN:VTIMEZONE\r
TZID:Europe/Helsinki\r
END:VTIMEZONE\r
BEGIN:VEVENT\r
UID:{uid}\r
SUMMARY:{title}\r
DTSTART{start}\r
DTEND{end}\r
END:VEVENT\r
END:VCALENDAR\r
"""


class Bus(unittest.TestCase):
    def setUp(self):
        Path(f"{TMP}/run/nightdrive").mkdir(parents=True, exist_ok=True)
        self.bus = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.bus.bind(f"{TMP}/run/nightdrive/emit.sock")

    def tearDown(self):
        self.bus.close()
        os.unlink(f"{TMP}/run/nightdrive/emit.sock")

    def signals(self):
        self.bus.settimeout(0.2)
        out = []
        try:
            while True:
                out.append(json.loads(self.bus.recv(65536)))
        except socket.timeout:
            return out


class Changes(Bus):
    def test_an_edit(self):
        signal_emit.change("calendar.event.added", "Dentist", "2030-01-02T10:00", "2030-01-02T11:00",
                           {"id": "icloud/home", "name": "Home"}, "UID-1")
        [s] = self.signals()
        self.assertEqual((s["t"], s["src"], s["key"]), ("calendar.event.added", "calendar", "UID-1"))
        self.assertEqual(s["data"], {"title": "Dentist", "start": "2030-01-02T10:00", "end": "2030-01-02T11:00",
                                     "calendar": "Home", "calendar_id": "icloud/home", "uid": "UID-1", "by": "user"})
        with mock.patch.dict(os.environ, NIGHTDRIVE_MCP="1"):
            signal_emit.change("calendar.event.removed", "Dentist", "2030-01-02T10:00", "", {"id": "a/b"}, "UID-1")
        self.assertEqual(self.signals()[0]["data"]["by"], "claude")


class Sync(Bus):
    def setUp(self):
        super().setUp()
        self.book = sources.DATA_DIR / "icloud/home"
        self.book.mkdir(parents=True, exist_ok=True)
        (self.book / "displayname").write_text("Home\n")

    def tearDown(self):
        super().tearDown()
        import shutil
        shutil.rmtree(sources.DATA_DIR, ignore_errors=True)
        sync_signals.SNAPSHOT.unlink(missing_ok=True)

    def event(self, uid, title, start=";TZID=Europe/Helsinki:20300102T100000", end=":20300102T090000Z"):
        (self.book / f"{uid}.ics").write_text(ICS.format(uid=uid, title=title, start=start, end=end))

    def test_lines_read(self):
        self.event("a", "Lunch\\, with Matti")
        self.assertEqual(sync_signals.read_event(self.book / "a.ics"),
                         ["Lunch, with Matti", "2030-01-02T10:00", "2030-01-02T11:00", "a"])
        self.event("b", "Holiday", start=";VALUE=DATE:20300105", end=";VALUE=DATE:20300108")
        self.assertEqual(sync_signals.read_event(self.book / "b.ics")[1:3], ["2030-01-05", "2030-01-07"])

    def test_a_sync(self):
        self.event("a", "Stays")
        self.event("b", "Goes")
        self.event("c", "Moves")
        sync_signals.before()
        self.event("d", "New one")
        (self.book / "b.ics").unlink()
        self.event("c", "Moves later", start=";TZID=Europe/Helsinki:20300103T120000")
        new = sources.DATA_DIR / "google/work"    # a calendar seen for the first time: the baseline
        new.mkdir(parents=True)
        (new / "x.ics").write_text(ICS.format(uid="x", title="Old", start=":20300101T100000Z", end=":20300101T110000Z"))
        self.assertEqual(sync_signals.after(), 3)
        got = sorted((s["t"], s["data"]["title"], s["data"]["start"], s["data"]["calendar"], s["data"]["by"])
                     for s in self.signals())
        self.assertEqual(got, [("calendar.event.added", "New one", "2030-01-02T10:00", "Home", "sync"),
                               ("calendar.event.changed", "Moves later", "2030-01-03T12:00", "Home", "sync"),
                               ("calendar.event.removed", "Goes", "2030-01-02T10:00", "Home", "sync")])
        sync_signals.before()     # the next sync: nothing new
        self.assertEqual(sync_signals.after(), 0)


class Moments(Bus):
    def plan(self, now):
        start = now - dt.timedelta(minutes=1)
        base = {"calendar": "icloud/home", "calendar_name": "Home", "uid": "U", "title": "Standup", "location": "",
                "meeting": None, "start": start.isoformat(), "end": (start + dt.timedelta(minutes=15)).isoformat(),
                "all_day": False, "day": start.date().isoformat()}
        return [dict(base, kind="reminder", key="r", at=(now - dt.timedelta(seconds=30)).isoformat()),
                dict(base, kind="start", key="s", at=start.isoformat()),
                dict(base, kind="end", key="e", at=(now - dt.timedelta(hours=2)).isoformat()),   # too late: none
                dict(base, kind="join", key="j", at=start.isoformat())]

    def test_check_sends_the_moments(self):
        now = dt.datetime.now().astimezone()
        remind.SEEN.parent.mkdir(parents=True, exist_ok=True)
        remind.SEEN.write_text("{}")   # not the first run
        with mock.patch.object(remind, "plan", return_value=self.plan(now)), \
                mock.patch.object(remind, "spawn"), mock.patch.object(remind.settings, "get",
                                                                      return_value={"reminders": False}):
            remind.check(now)
            got = [(s["t"], s["data"].get("minutes")) for s in self.signals()]
            self.assertEqual(got, [("calendar.event.starting", 0), ("calendar.event.started", None)])
            remind.check(now)   # seen: not again
            self.assertEqual(self.signals(), [])
        remind.SEEN.unlink()

    def test_upcoming_has_no_moments(self):
        now = dt.datetime.now().astimezone()
        later = [dict(a, at=(now + dt.timedelta(minutes=5)).isoformat()) for a in self.plan(now)]
        with mock.patch.object(remind, "plan", return_value=later):
            self.assertEqual([a["kind"] for a in remind.upcoming(1, now)], ["reminder", "join"])


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        import shutil
        shutil.rmtree(TMP, ignore_errors=True)
