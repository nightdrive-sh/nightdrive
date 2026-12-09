#!/usr/bin/env python3
"""The window's rules in JavaScript (#4742): Form.js (the editor's fields: a new event, what is wrong, what add and
edit take, the reminders), Repeat.js (the Repeat chips and their words) and Dates.js (the views' days, weeks and
words). Run with `.github/ci/check.py --test plugins/calendar/app/scripts_test.py`; form_test.py has Form.js over
daylight saving.

They are QML's JavaScript, so they run in Quickshell (offscreen), once in each time zone, as links_test.py does: each
case is an expression whose value comes back as JSON."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ZONES = ("Europe/Helsinki", "America/New_York")

RUNNER = """
import QtQuick
import Quickshell
import "%s" as Form
import "%s" as Repeat
import "%s" as Dates
ShellRoot {
    // The kit's Regional, as much of it as the scripts call: days written "YYYY-MM-DD" (or "Mon 3 May 2027" long),
    // times as they are
    readonly property var r: ({
        format: (d, style) => {
            if (typeof d === "string") return d
            if (style !== "long") return Dates.iso(d)
            return ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][d.getDay()] + " " + d.getDate() + " "
                + ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
                   "November", "December"][d.getMonth()] + " " + d.getFullYear()
        },
        time: t => t,
        relative: d => "Yesterday"
    })
    Timer {
        running: true; interval: 1
        onTriggered: {
            const R = r
            const out = []
%s
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
"""

WEEKDAYS = ["MO", "TU", "WE", "TH", "FR"]
FIELDS = ('{ title: "Dentist", startDay: "2026-12-09", startTime: "09:00", endDay: "2026-12-09", endTime: "10:00", '
          'allDay: false, calendar: "home/default", location: " ", notes: "", reminder: "none", repeat: "none", '
          'until: "", untilBad: false }')
EVENT = '{ title: "Dentist", start: "2026-12-09T09:00", end: "2026-12-09T10:00", location: "", notes: "" }'


def fields(**change):
    """FIELDS with some of its values as JavaScript"""
    return "Object.assign(" + FIELDS + ", {" + ", ".join(f"{k}: {v}" for k, v in change.items()) + "})"


# (expression, its value)
CASES = [
    # Repeat.js: an event's rule as a chip, and back as what add and edit take
    ("Repeat.id(null)", "none"),
    ('Repeat.id({ simple: true, every: "week", interval: 1, days: ["MO", "TU", "WE", "TH", "FR"] })', "weekdays"),
    ('Repeat.id({ simple: true, every: "week", interval: 1, days: ["TU"] })', "weekly"),   # the phone writes the day
    ('Repeat.id({ simple: true, every: "week", interval: 2, days: [] })', "biweekly"),
    ('Repeat.id({ simple: true, every: "day", interval: 1, days: [], count: 10 })', "own"),
    ('Repeat.id({ simple: true, every: "week", interval: 1, days: ["MO", "TH"] })', "own"),
    ('Repeat.id({ simple: false, text: "The second Tuesday" })', "own"),
    ('Repeat.value("none", "2027-01-31")', None),
    ('Repeat.value("daily", "")', "daily"),
    ('Repeat.value("weekdays", "2027-01-31")', {"every": "week", "interval": 1, "days": WEEKDAYS, "until": "2027-01-31"}),
    ('Repeat.options("own", { simple: false, text: "The second Tuesday" }).pop()',
     {"id": "own", "name": "The second Tuesday"}),
    ('Repeat.options("weekly", null).length', 7),
    ('Repeat.words({ simple: true, every: "week", interval: 2, days: ["MO", "TH"] })', "Every 2 weeks on Mon, Thu"),
    ('Repeat.words({ simple: true, every: "week", interval: 1, days: ["MO", "TU", "WE", "TH", "FR"] })', "Every weekday"),
    ("Repeat.text(null, R)", "Repeating"),
    ('Repeat.text({ simple: true, every: "month", interval: 1, days: [], until: "2027-01-31" }, R)',
     "Every month, until 2027-01-31"),
    ('Repeat.text({ simple: true, every: "day", interval: 1, days: [], count: 5 }, R)', "Every day, 5 times"),

    # Form.js: a new event
    ('(b => [b.startTime, b.endDay, b.endTime])(Form.blank("2026-12-09", new Date(2026, 11, 9, 14, 20)))',
     ["15:00", "2026-12-09", "16:00"]),
    ('(b => [b.startTime, b.endDay, b.endTime])(Form.blank("2026-12-10", new Date(2026, 11, 9, 14, 20)))',
     ["09:00", "2026-12-10", "10:00"]),
    ('(b => [b.startTime, b.endDay, b.endTime])(Form.blank("2026-12-09", new Date(2026, 11, 9, 23, 40)))',
     ["23:00", "2026-12-10", "00:00"]),                         # late: the last hour, ending at midnight
    ('(b => [b.startTime, b.endTime])(Form.blank("2026-12-09", new Date(2026, 11, 9, 8, 0), 13, 30))',
     ["13:30", "14:30"]),                                        # a click in the week's hours
    # what is wrong with the fields
    (f'Form.problem({FIELDS}, "D", "T")', ""),
    (f'Form.problem({fields(title=repr("  "))}, "D", "T")', "An event needs a title."),
    (f'Form.problem({fields(endDay=repr(""))}, "D", "T")', "The last day is written D."),
    (f'Form.problem({fields(startTime=repr(""))}, "D", "T")', "A time is written T."),
    (f'Form.problem({fields(endTime=repr("09:00"))}, "D", "T")', "It ends before it starts."),
    (f'Form.problem({fields(allDay="true", endTime=repr("08:00"))}, "D", "T")', ""),   # all day: no times
    (f'Form.problem({fields(calendar=repr(""))}, "D", "T")', "Pick a calendar for it."),
    (f'Form.problem({fields(repeat=repr("weekly"), until=repr("2026-12-01"))}, "D", "T")',
     "It repeats until a day before it starts."),
    (f'Form.problem({fields(untilBad="true")}, "D", "T")', "The day it repeats until is written D."),
    # what add takes
    (f"Form.payload({FIELDS})",
     {"calendar": "home/default", "title": "Dentist", "start": "2026-12-09T09:00", "end": "2026-12-09T10:00"}),
    (f'Form.payload({fields(allDay="true", endDay=repr("2026-12-10"), reminder=repr("-540"), repeat=repr("yearly"))})',
     {"calendar": "home/default", "title": "Dentist", "start": "2026-12-09", "end": "2026-12-10", "reminder": -540,
      "repeat": "yearly"}),
    (f'Form.payload({fields(repeat=repr("own"))}).repeat', None),   # its own rule stays as it is
    # what edit takes
    (f'Form.edits({FIELDS}, {{ calendar: "home/default", reminder: "none", repeat: "none", until: "" }})',
     {"title": "Dentist", "start": "2026-12-09T09:00", "end": "2026-12-09T10:00", "location": "", "notes": ""}),
    (f'Form.edits({fields(calendar=repr("work/x"), reminder=repr("15"))}, '
     f'{{ calendar: "home/default", reminder: "none", repeat: "none", until: "" }})',
     {"title": "Dentist", "start": "2026-12-09T09:00", "end": "2026-12-09T10:00", "location": "", "notes": "",
      "reminder": 15, "move_to": "work/x"}),
    # every time of a series: only what changed here, and the event as it was opened
    (f'Form.edits({fields(location=repr("Room 2"))}, {{ calendar: "home/default", reminder: "none", repeat: "weekly", '
     f'until: "", scope: "all", occurrence: "2026-12-09T09:00", event: {EVENT} }})',
     {"location": "Room 2", "scope": "all", "occurrence": "2026-12-09T09:00",
      "was": {"title": "Dentist", "start": "2026-12-09T09:00", "end": "2026-12-09T10:00", "location": "", "notes": ""},
      "repeat": None}),
    (f'"repeat" in Form.edits({fields(repeat=repr("weekly"))}, {{ calendar: "home/default", reminder: "none", '
     f'repeat: "weekly", until: "", scope: "this", occurrence: "2026-12-09T09:00", event: {EVENT} }})', False),
    # reminders
    ("[0, 5, 60, 120, 1440, 2880].map(Form.reminderLabel)",
     ["At the start", "5 min", "1 hour", "2 hours", "1 day", "2 days"]),
    ('Form.reminderOptions(false, "120", "9:00").pop()', {"id": "120", "name": "2 hours"}),
    ('Form.reminderOptions(true, "none", "9:00").map(o => o.id)', ["none", "-540", "900"]),
    ('Form.reminderText({ all_day: true, reminder: 900 }, "9:00")', "9:00 the day before"),
    ('Form.reminderText({ all_day: false, reminder: -30 }, "9:00")', "30 min after the start"),
    ('Form.reminderText({ all_day: false, reminder: null }, "9:00")', ""),
    ('[Form.reminderId(null), Form.reminderId(15), Form.reminderValue("none"), Form.reminderValue("15")]',
     ["none", "15", None, 15]),

    # Dates.js: days and weeks, over the year's end and the spring's change
    ('Dates.iso(Dates.addDays(Dates.parse("2026-12-31"), 1))', "2027-01-01"),
    ('Dates.iso(Dates.addDays(Dates.parse("2026-03-28"), 2))', "2026-03-30"),
    ('Dates.iso(Dates.addDays(Dates.parse("2026-03-07"), 2))', "2026-03-09"),
    ('Dates.iso(Dates.weekFirst(Dates.parse("2026-12-09"), 1))', "2026-12-07"),
    ('Dates.iso(Dates.weekFirst(Dates.parse("2026-12-09"), 0))', "2026-12-06"),
    ('Dates.weekNumber(Dates.parse("2026-12-07"))', 50),
    ('Dates.weekNumber(Dates.parse("2026-12-06"))', 50),       # a week from Sunday: its Monday's number
    ('Dates.week(Dates.parse("2027-01-01"))', 53),               # 2026 has 53 weeks
    ('Dates.week(Dates.parse("2027-01-04"))', 1),
    ('(d => [d.length, Dates.iso(d[0]), Dates.iso(d[41])])(Dates.monthDays(2026, 11, 1))',
     [42, "2026-11-30", "2027-01-10"]),
    # an event's days
    ('Dates.lastDay({ all_day: false, start: "2026-12-09T22:00", end: "2026-12-10T00:00" })', "2026-12-09"),
    ('Dates.lastDay({ all_day: false, start: "2026-12-09T22:00", end: "2026-12-10T02:00" })', "2026-12-10"),
    ('Dates.lastDay({ all_day: true, start: "2026-12-09", end: "2026-12-11" })', "2026-12-11"),
    ('["2026-12-08", "2026-12-09", "2026-12-11", "2026-12-12"].map(d => '
     'Dates.onDay({ all_day: true, start: "2026-12-09", end: "2026-12-11" }, d))', [False, True, True, False]),
    ('Dates.spansDays({ all_day: false, start: "2026-12-09T22:00", end: "2026-12-10T00:00" })', False),
    ('[Dates.minutes("2026-12-09T09:30", "2026-12-09"), Dates.minutes("2026-12-08T09:30", "2026-12-09"), '
     'Dates.minutes("2026-12-10T09:30", "2026-12-09")]', [570, 0, 1440]),
    ('Dates.time({ all_day: false, start: "2026-12-09T14:30" })', "14:30"),
    # and its words
    ('Dates.span({ all_day: false, start: "2026-12-10T14:00", end: "2026-12-10T15:00" }, R)',
     "Thu 10 December 2026, 14:00 – 15:00"),
    ('Dates.span({ all_day: true, start: "2026-12-10", end: "2026-12-11" }, R)',
     "Thu 10 December 2026 – Fri 11 December 2026"),
    ('["2026-12-09", "2026-12-10", "2026-12-08", "2026-12-24", "2027-05-03"].map(d => Dates.heading(d, "2026-12-09", R))',
     ["Today", "Tomorrow", "Yesterday", "Thu 24 December", "Mon 3 May 2027"]),
    ('Dates.when({ all_day: false, start: "2026-12-08T22:00", end: "2026-12-09T14:00" }, "2026-12-09", R, true)',
     "until 14:00"),
    ('Dates.when({ all_day: false, start: "2026-12-08T22:00", end: "2026-12-11T14:00" }, "2026-12-09", R, true)',
     "all day"),
    ('Dates.when({ all_day: false, start: "2026-12-09T09:00", end: "2026-12-09T10:00" }, "2026-12-09", R, true)',
     "09:00 – 10:00"),
]


def run(zone):
    lines = "\n".join(f"            out.push({expr})" for expr, _ in CASES)
    with tempfile.TemporaryDirectory() as tmp:
        shell = Path(tmp) / "shell.qml"
        shell.write_text(RUNNER % ((HERE / "Form.js").as_uri(), (HERE / "Repeat.js").as_uri(),
                                   (HERE / "Dates.js").as_uri(), lines))
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", TZ=zone)
        done = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
    log = done.stdout + done.stderr
    found = re.search(r"RESULT (\[.*\])", log)
    if not found:
        raise AssertionError("the scripts didn't run:\n" + log)
    return json.loads(found.group(1))


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Scripts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = {zone: run(zone) for zone in ZONES}

    def test_each_case(self):
        for zone, got in self.out.items():
            for (expr, want), value in zip(CASES, got):
                with self.subTest(zone=zone, case=expr):
                    self.assertEqual(value, want)


if __name__ == "__main__":
    unittest.main()
