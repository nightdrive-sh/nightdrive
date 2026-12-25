"""OpenStreetMap's opening_hours ("Mo-Fr 08:00-17:00; Sa 10:00-15:00; PH off"), read as far as most places use it: days,
times, months and dates, off, 24/7. What is beyond that (sunset, every first Monday, "by appointment") is given as it is
written, with no word on whether the place is open: nothing is better than a guess someone walks to.
The format: wiki.openstreetmap.org/wiki/Key:opening_hours/specification"""
import re
from datetime import date, datetime, timedelta

import zone

DAYS = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DAY, MONTH = "(?:Mo|Tu|We|Th|Fr|Sa|Su|PH|SH)", "(?:" + "|".join(MONTHS) + ")"
TIME = r"\d{1,2}:\d\d\s*-\s*\d{1,2}:\d\d"
DATES = rf"{MONTH}(?:\s+\d{{1,2}})?(?:\s*-\s*(?:{MONTH}(?:\s+\d{{1,2}})?|\d{{1,2}}))?"
RULE = re.compile(rf"(?P<dates>{DATES}(?:\s*,\s*{DATES})*)?\s*:?\s*(?P<days>{DAY}(?:\s*-\s*{DAY})?(?:\s*,\s*{DAY}(?:\s*-\s*{DAY})?)*)?"
                  rf"\s*:?\s*(?P<what>{TIME}(?:\s*,\s*{TIME})*|off|closed|open)?")
# "Mo-Fr 08:00-16:00, Sa 10:00-14:00": a comma after a time and before a day adds a rule, where ; would replace
MORE = re.compile(rf"(?<=\d\d:\d\d)\s*,\s*(?={DAY}|{MONTH})")
WEEK = 7 * 1440


def _dates(text):
    """[((month, day), (month, day))] of "Dec 24-26, Jun-Aug"."""
    out = []
    for part in re.split(r"\s*,\s*", text):
        a = re.match(rf"({MONTH})(?:\s+(\d+))?(?:\s*-\s*(?:({MONTH})(?:\s+(\d+))?|(\d+)))?$", part)
        first = MONTHS.index(a[1]) + 1
        last = MONTHS.index(a[3]) + 1 if a[3] else first
        end = int(a[4] or a[5] or (a[2] if not a[3] else 0) or 31)
        out.append(((first, int(a[2] or 1)), (last, end)))
    return out


def _days(text):
    """The weekdays of "Mo-Fr,Su,PH": a set of 0 to 6, without the holidays, which can't be told here."""
    out = set()
    for part in re.split(r"\s*,\s*", text):
        ends = re.split(r"\s*-\s*", part)
        if len(ends) == 2 and not set(ends) <= set(DAYS):
            raise ValueError(part)
        if ends[0] in DAYS:
            i, last = DAYS.index(ends[0]), DAYS.index(ends[-1])
            out.add(i)
            while i != last:
                i = (i + 1) % 7
                out.add(i)
    return out


def _spans(what):
    """[(from, to)] in minutes, to past 1440 when it goes over midnight."""
    if what in ("off", "closed"):
        return []
    if what in (None, "open"):
        return [(0, 1440)]
    out = []
    for h1, m1, h2, m2 in re.findall(r"(\d+):(\d\d)\s*-\s*(\d+):(\d\d)", what):
        a, b = int(h1) * 60 + int(m1), int(h2) * 60 + int(m2)
        if int(m1) > 59 or int(m2) > 59 or a >= 1440 or b > 2880:
            raise ValueError(what)
        out.append((a, b if b > a else b + 1440))
    return out


def parse(raw):
    """The rules in order, or None when a part of it is beyond us."""
    text = raw.replace("–", "-").replace("24/7", "Mo-Su 00:00-24:00")
    out = []
    try:
        for part in filter(None, (p.strip() for p in text.split(";"))):
            for i, one in enumerate(MORE.split(part)):
                m = RULE.fullmatch(one.strip())
                if not m or not any(m.groups()):
                    return None
                out.append({"dates": _dates(m["dates"]) if m["dates"] else None, "days": _days(m["days"]) if m["days"] else None,
                            "spans": _spans(m["what"]), "adds": i > 0})
    except ValueError:
        return None
    return out or None


def on(rules, day):
    """A date's opening times: the last rule for it holds, and those that add to it. An off closes it, however it is added."""
    at, spans = (day.month, day.day), []
    for r in rules:
        if r["days"] is not None and day.weekday() not in r["days"]:
            continue
        if r["dates"] is not None and not any(a <= at <= b if a <= b else at >= a or at <= b for a, b in r["dates"]):
            continue
        spans = spans + r["spans"] if r["adds"] and r["spans"] else r["spans"]      # ", Su off" closes, comma or not
    return sorted(spans)


def holiday(day):
    """A day many countries keep, when hours as written often don't hold: Christmas, New Year, Easter. What a "PH off" says
    of the others can't be told without each country's calendar."""
    a, b, c = day.year % 19, day.year // 100, day.year % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    k = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * k) // 451
    n = h + k - 7 * m + 114
    easter = date(day.year, n // 31, n % 31 + 1)
    return (day.month, day.day) in ((12, 24), (12, 25), (12, 26), (12, 31), (1, 1)) or -2 <= (day - easter).days <= 1


def _clock(minutes):
    return f"{minutes // 60 % 24:02}:{minutes % 60:02}" if minutes != 1440 else "24:00"


def state(rules, now):
    """Open or not at a local time, and until when: {open, always, time, days, changes}. time is when that changes ("" when
    it doesn't within a week), days how many days on, changes the same in seconds from now."""
    whole, runs = now.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None), []
    for d in range(-2, 9):
        for a, b in on(rules, (whole + timedelta(days=d)).date()):
            a, b = a + d * 1440, b + d * 1440
            if runs and a <= runs[-1][1]:
                runs[-1][1] = max(runs[-1][1], b)
            else:
                runs.append([a, b])
        runs.sort()
    at = now.hour * 60 + now.minute
    inside = next((r for r in runs if r[0] <= at < r[1]), None)
    turn = inside[1] if inside else next((r[0] for r in runs if r[0] > at), None)
    if turn is None or turn - at > WEEK:
        return {"open": bool(inside), "always": bool(inside), "time": "", "days": 0, "changes": 0}
    return {"open": bool(inside), "always": False, "time": _clock(turn % 1440), "days": turn // 1440,
            "changes": (turn - at) * 60 - now.second}


def read(raw, cc, lat, lng, now=None):
    """The card's: {raw, now, week, holiday}. week is seven days from today, [{day, spans}]; now and week are None when the
    hours, or the place's time, can't be told. None without hours."""
    raw = raw.strip()
    if not raw:
        return None
    rules, there = parse(raw), None
    if rules and not now:
        there = zone.of(cc, lat, lng)
        now = datetime.now(there) if there else None
    if not rules:
        return {"raw": raw, "now": None, "week": None, "holiday": False}
    first = (now or datetime.now()).date()
    week = [{"day": day.strftime("%A"), "spans": [[_clock(a), _clock(b)] for a, b in on(rules, day)]}
            for day in (first + timedelta(days=i) for i in range(7))]
    said = state(rules, now) if now else None
    return {"raw": raw, "now": said, "week": week, "holiday": holiday(first) and not (said and said["always"])}
