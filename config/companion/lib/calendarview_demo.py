"""The demo's Today (calendarview.py): a few made-up events on today and tomorrow, at times around now, so the tile
has one passed, one on, and some to come; the computer's Calendar isn't asked."""
import datetime as dt

import calendarview

WORK, HOME = ("Work", "#4C8BF5"), ("Family", "#E6C800")
# (day from today, start hour offset from now, minutes, title, location, calendar, meeting)
EVENTS = [
    (0, None, 0, "Ada's birthday", "", HOME, None),
    (0, -3, 30, "Stand-up", "", WORK, {"url": "https://meet.example.com/standup", "service": "Google Meet"}),
    (0, 0, 60, "Design review: Companion's Today", "Room 4", WORK, None),
    (0, 2, 45, "Dentist", "Main Street 12", HOME, None),
    (0, 5, 90, "Choir practice", "Town hall, Market Square 4, upstairs", HOME, None),
    (1, None, 0, "Release day", "", WORK, None),
    (1, 1, 30, "1:1 with Sam", "", WORK, {"url": "https://zoom.example.com/j/123", "service": "Zoom"}),
]


def made_up(now=None):
    now = (now or dt.datetime.now()).replace(minute=0, second=0, microsecond=0)
    out = []
    for days, hours, minutes, title, where, (cal, color), meet in EVENTS:
        day = now.date() + dt.timedelta(days=days)
        if hours is None:
            start = end = day.isoformat()
        else:
            # Tomorrow's at the same clock time as today's would be, kept inside its day
            t = dt.datetime.combine(day, now.time()) + dt.timedelta(hours=hours)
            t = max(dt.datetime.combine(day, dt.time(7)), min(t, dt.datetime.combine(day, dt.time(21))))
            start, end = t.isoformat(timespec="minutes"), (t + dt.timedelta(minutes=minutes)).isoformat(timespec="minutes")
        out.append({"title": title, "start": start, "end": end, "all_day": hours is None, "location": where,
                    "calendar_name": cal, "color": color, "meeting": meet, "notes": "made up", "uid": f"demo-{len(out)}"})
    out.sort(key=lambda e: (e["start"][:10], not e["all_day"], e["start"]))
    return out


class Demo(calendarview.Computer):
    def __init__(self):
        super().__init__(listen=False)

    def installed(self):
        return True

    def fetch(self, first, after):
        return made_up()
