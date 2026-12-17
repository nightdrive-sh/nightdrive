#!/usr/bin/env python3
"""feeds.py's split: each event's file carries the VTIMEZONEs its times name, a cancelled (EXDATE) or moved
(RECURRENCE-ID) time's too: without its zone khal missed the cancelled time and showed it (#4742)."""

import sys
import unittest
from pathlib import Path

import icalendar

# CI runs the tests with python3 -I, which leaves the script's own folder off the path
sys.path.insert(0, str(Path(__file__).resolve().parent))

import feeds  # noqa: E402


def zone(name, offset):
    return (f"BEGIN:VTIMEZONE\nTZID:{name}\nBEGIN:STANDARD\nDTSTART:16010101T000000\nTZOFFSETFROM:{offset}\n"
            f"TZOFFSETTO:{offset}\nEND:STANDARD\nEND:VTIMEZONE\n")


FEED = ("BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:x\n" + zone("Start Zone", "+0200") + zone("Cancel Zone", "+0700")
        + zone("Moved Zone", "+0500") + zone("Unused Zone", "+0100") + """BEGIN:VEVENT
UID:daily
DTSTART;TZID=Start Zone:20261201T100000
DTEND;TZID=Start Zone:20261201T110000
RRULE:FREQ=DAILY;COUNT=3
EXDATE;TZID=Cancel Zone:20261202T150000
SUMMARY:Daily
END:VEVENT
BEGIN:VEVENT
UID:daily
RECURRENCE-ID;TZID=Moved Zone:20261203T130000
DTSTART:20261203T090000Z
DTEND:20261203T100000Z
SUMMARY:Daily, moved
END:VEVENT
BEGIN:VEVENT
UID:other
DTSTART:20261205T090000Z
SUMMARY:Other
END:VEVENT
END:VCALENDAR
""").replace("\n", "\r\n")


def tzids(data):
    return sorted(str(z.get("tzid")) for z in icalendar.Calendar.from_ical(data).walk("VTIMEZONE"))


class SplitTest(unittest.TestCase):
    def setUp(self):
        self.files = list(feeds.split(FEED.encode()).values())

    def test_each_uid_its_file(self):
        self.assertEqual(len(self.files), 2)

    def test_zones_of_cancelled_and_moved_times_come_along(self):
        daily = next(f for f in self.files if b"UID:daily" in f)
        self.assertEqual(tzids(daily), ["Cancel Zone", "Moved Zone", "Start Zone"])

    def test_no_zone_for_an_event_without_one(self):
        other = next(f for f in self.files if b"UID:other" in f)
        self.assertEqual(tzids(other), [])


if __name__ == "__main__":
    unittest.main()
