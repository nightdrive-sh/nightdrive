#!/usr/bin/env python3
"""A reminder on Nightdrive's signal bus (#3777): `python3 reminder_signal_test.py`. With the bus taking
calendar.reminder, its default rule shows the notification: Calendar shows only many at once, and that not when the
user muted default:calendar.reminder. With no bus, Calendar shows them itself, as before. The data carries what the
notification and its buttons need: the text, the meeting's link (a web address only) and whether it has Snooze."""
import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

# CI runs the tests with python3 -I, which leaves the script's own folder off the path
sys.path.insert(0, str(Path(__file__).resolve().parent))

import events  # noqa: E402
import notice  # noqa: E402
import remind  # noqa: E402

NOW = dt.datetime.now().astimezone().replace(second=0, microsecond=0)


def alarm(i, kind="reminder", url=""):
    start = NOW + dt.timedelta(minutes=15)
    return {"key": f"cal|e{i}|{kind}", "kind": kind, "at": (NOW - dt.timedelta(seconds=30)).isoformat(),
            "calendar": "cal", "calendar_name": "Work", "uid": f"e{i}", "title": f"Event {i}", "location": "Room 1\nx",
            "meeting": {"url": url} if url else None, "start": start.isoformat(),
            "end": (start + dt.timedelta(hours=1)).isoformat(), "all_day": False, "day": start.date().isoformat()}


class Check(unittest.TestCase):
    def check(self, alarms, bus=True, muted=False):
        state = Path(tempfile.mkdtemp(prefix="reminder-signal-"))
        (state / "reminded.json").write_text("{}")   # not the first run
        with mock.patch.object(remind, "SEEN", state / "reminded.json"), \
                mock.patch.object(remind, "SNOOZED", state / "snoozed.json"), \
                mock.patch.object(remind, "plan", return_value=alarms), \
                mock.patch.object(remind.settings, "get", return_value={"reminders": True}), \
                mock.patch.object(remind.signal_emit, "send", return_value=bus) as send, \
                mock.patch.object(remind.signal_emit, "muted", return_value=muted), \
                mock.patch.object(remind, "spawn") as spawn:
            remind.check(NOW)
        reminders = [c.args[1] for c in send.call_args_list if c.args[0] == "calendar.reminder"]
        return reminders, [c.args[0][0] for c in spawn.call_args_list]

    def test_few_are_the_bus_own(self):
        sent, spawned = self.check([alarm(1), alarm(2, "join", "https://meet.example/x")])
        self.assertEqual(spawned, [])
        first, join = sent
        self.assertEqual((first["title"], first["batch"], first["snooze"], first["meeting"]), ("Event 1", 1, True, ""))
        self.assertTrue(first["text"].startswith("In 15 min"), first["text"])
        self.assertTrue(first["text"].endswith("\nRoom 1"), first["text"])
        self.assertEqual((join["kind"], join["snooze"], join["meeting"]), ("join", False, "https://meet.example/x"))

    def test_many_shown_here_unless_muted(self):
        many = [alarm(i) for i in range(4)]
        sent, spawned = self.check(many)
        self.assertEqual(spawned, ["many"])
        self.assertEqual({d["batch"] for d in sent}, {4})
        self.assertEqual(self.check(many, muted=True)[1], [])

    def test_no_bus(self):
        self.assertEqual(self.check([alarm(1), alarm(2)], bus=False)[1], ["one", "one"])

    def test_only_a_web_address_joins(self):
        self.assertEqual(notice.data(alarm(1, url="javascript:alert(1)"), 1, NOW)["meeting"], "")

    def test_snooze_by_key(self):
        state = Path(tempfile.mkdtemp(prefix="reminder-snooze-"))
        with mock.patch.object(remind, "SNOOZED", state / "snoozed.json"), \
                mock.patch.object(remind, "plan", return_value=[alarm(1), alarm(2)]):
            notice.snooze_key("cal|e2|reminder")
            self.assertEqual(list(remind.read(remind.SNOOZED, {})), ["cal|e2|reminder"])
            with self.assertRaises(SystemExit):
                notice.snooze_key("gone")

    def test_a_snooze_during_a_check_stays(self):
        # check() plans between reading snoozed.json and storing it (khal: seconds, up to minutes): a Snooze pressed
        # meanwhile was written over, and its reminder, seen already, never came back (#4739)
        state = Path(tempfile.mkdtemp(prefix="reminder-snooze-check-"))
        first = alarm(1)
        (state / "reminded.json").write_text(json.dumps({first["key"]: first["end"]}))

        def planning(now):
            notice.snooze(first)
            return [first]
        with mock.patch.object(remind, "SEEN", state / "reminded.json"), \
                mock.patch.object(remind, "SNOOZED", state / "snoozed.json"), \
                mock.patch.object(remind, "plan", side_effect=planning), \
                mock.patch.object(remind.settings, "get", return_value={"reminders": False}):
            remind.check(NOW)
            self.assertEqual(list(remind.read(remind.SNOOZED, {})), [first["key"]])


class Events(unittest.TestCase):
    def test_one_uid_in_two_calendars_is_in_both(self):
        # An invitation in iCloud and in Google is an event of each, with reminders of its own (#4739)
        rows = [{"uid": "u1", "calendar": c, "title": "Meeting", "start": "2026-12-09T10:00", "end": "2026-12-09T11:00",
                 "all-day": "False"} for c in ("icloud/home", "google/work", "google/work")]
        cals = [{"id": c, "name": c, "color": "#fff", "path": "/nonexistent"} for c in ("icloud/home", "google/work")]
        with mock.patch.object(events.calendars, "calendars", return_value=cals), \
                mock.patch.object(events, "khal", return_value=rows):
            found = events.events(dt.date(2026, 12, 9), dt.date(2026, 12, 10), reminders=False)
        self.assertEqual(sorted(e["calendar"] for e in found), ["google/work", "icloud/home"])


if __name__ == "__main__":
    unittest.main()
