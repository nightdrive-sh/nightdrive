"""When a print is to be ready (#4584): a time as typed, the quiet hours in which none should finish, and times as the
commands say them. The window has the same sums in app/Times.js (clock_test.py holds the two together)."""
import datetime
import os
import re
import sys

import printer

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "kit"))
import region  # noqa: E402

QUIET = "23:00-07:00"       # unless the settings say another, or "off"


class TimeError(Exception):
    """Its text is for the user."""


def parse(text):
    """"7", "730", "7:30", "7.30", "7 pm" → "07:00" …, as the kit's Dates.parseTime; None when it isn't a time."""
    m = re.fullmatch(r"(\d{1,2})(?:[:.]?(\d{2}))?\s*([ap])?\.?m?\.?", text.strip(), re.I | re.A)
    if not m:
        return None
    h, minute = int(m[1]), int(m[2] or 0)
    if m[3]:
        if not 1 <= h <= 12:
            return None
        h = h % 12 + (12 if m[3].lower() == "p" else 0)
    return "%02d:%02d" % (h, minute) if h < 24 and minute < 60 else None


def parse_quiet(text):
    """"23-7" → "23:00-07:00"; "off" and an empty one → "off"."""
    if text.strip().lower() in ("", "off"):
        return "off"
    ends = [parse(t) for t in re.split(r"\s*[-–]\s*", text.strip())]
    if len(ends) != 2 or None in ends or ends[0] == ends[1]:
        raise TimeError("quiet hours are two times, as 23-7, or off: %s" % text)
    return "-".join(ends)


def quiet():
    """["23:00", "07:00"], None when there are none."""
    try:
        text = parse_quiet(str(printer.settings().get("quiet") or QUIET))
    except TimeError:
        text = QUIET            # a setting edited by hand
    return None if text == "off" else text.split("-")


def next_at(after, hhmm):
    """The first time the clock here shows hhmm, at `after` (Unix time) or later."""
    d = datetime.datetime.fromtimestamp(after)
    at = d.replace(hour=int(hhmm[:2]), minute=int(hhmm[3:]), second=0, microsecond=0)
    if at.timestamp() < after:
        at += datetime.timedelta(days=1)        # of the calendar, whatever the clocks do that night
    return int(at.timestamp())


def morning(finish, hours):
    """The end of the quiet hours `finish` falls in, None when it doesn't."""
    if not hours:
        return None
    end = next_at(finish, hours[1])
    return end if finish < end < next_at(finish, hours[0]) else None


def wanted(text, finish):
    """--ready's time: the first one a print begun now can make. The window gives the Unix time it showed."""
    if re.fullmatch(r"\d{9,11}", text):
        return int(text)
    hhmm = parse(text)
    if not hhmm:
        raise TimeError("not a time: %s (7, 7:30)" % text)
    return next_at(finish, hhmm)


def text(at, now):
    """"07:00" the region's way, with the weekday when it is a day or more away."""
    d = datetime.datetime.fromtimestamp(at)
    return region.fmt(d, ("ddd " if at - now >= 86400 else "") + region.current()["time"])
