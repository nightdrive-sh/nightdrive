#!/usr/bin/env python3
"""A task that repeats (#4181): the receipts to Fennoa on every month's 1st, a weekly report, a yearly renewal.

A rule is one of
    weekly:mon … weekly:sun     every week on that day
    monthly:1 … monthly:31      every month on that day; in a shorter month its last day (31 → 28.2., then 31.3.)
    yearly:MM-DD                every year on that date (yearly:02-29 is 28.2. in a year without the 29th)
and weekly, monthly or yearly alone take the day from the task's due (today's when it has none).

Only one time of a task is open at once. Done (the user's, done.py) leaves the done one in Done as it is, its
rule taken away, and adds the next time as a task of its own: the same title, note, list, type, priority and the task
it is in, a number of its own and no session, due on the rule's next day after the done one's due, not after the day
it was done (Jari, #4181: December's invoices done on 3.1. still make January's due on 1.1.). A time not done stays
late in sight, and no more times pile up behind it. The due's time of day, if it has one, goes with it.

The rule is kept in X-NIGHTDRIVE-REPEAT, not RRULE: a CalDAV client reads RRULE as one task that moves on in place,
and skips a 31st in a shorter month, where Tasks keeps each time as a task and takes the month's last day.
"""

import calendar
import re
from datetime import date, datetime, timedelta

import ics
import inside
import kind
import numbering
import work

NAME = "X-NIGHTDRIVE-REPEAT"
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
COPIED = ("SUMMARY", "DESCRIPTION", "PRIORITY")     # with the type, the list and the task it is in (copy())
HELP = "weekly:mon … weekly:sun, monthly:1 … monthly:31, yearly:MM-DD (yearly:12-24), or weekly, monthly, yearly"


def of(task):
    """The task's rule as written (monthly:1), or "" """
    return task.get(NAME).strip().lower()


def parse(text, due=None, today=None):
    """A rule as given (--repeat, the window, Claude's tool) in its written form; "" or none: no rule. A bare
    weekly/monthly/yearly takes its day from the due, or today. Raises ValueError for anything else"""
    t = "".join((text or "").lower().split())
    if t in ("", "none", "no", "off"):
        return ""
    day = due.date() if isinstance(due, datetime) else due or today or date.today()
    freq, _, arg = t.partition(":")
    if freq == "weekly":
        if not arg:
            return f"weekly:{WEEKDAYS[day.weekday()]}"
        if arg[:3] in WEEKDAYS:
            return f"weekly:{arg[:3]}"
    elif freq == "monthly":
        if not arg:
            return f"monthly:{day.day}"
        if arg.isdigit() and 1 <= int(arg) <= 31:
            return f"monthly:{int(arg)}"
    elif freq == "yearly":
        if not arg:
            return f"yearly:{day.month:02}-{day.day:02}"
        m = re.fullmatch(r"(\d{1,2})-(\d{1,2})", arg)
        if m and valid_date(int(m.group(1)), int(m.group(2))):
            return f"yearly:{int(m.group(1)):02}-{int(m.group(2)):02}"
    raise ValueError(f"Can't read the repeat {text!r}: {HELP}.")


def valid_date(month, day):
    return 1 <= month <= 12 and 1 <= day <= calendar.monthrange(2000, month)[1]    # 2000: a leap year


def on(year, month, day):
    """That day of the month, or the month's last when it has fewer days"""
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def next_day(rule, after):
    """The first day the rule falls on after the date `after`"""
    freq, _, arg = rule.partition(":")
    if freq == "weekly":
        return after + timedelta(days=(WEEKDAYS.index(arg) - after.weekday() - 1) % 7 + 1)
    if freq == "monthly":
        d = on(after.year, after.month, int(arg))
        if d > after:
            return d
        y, m = (after.year + 1, 1) if after.month == 12 else (after.year, after.month + 1)
        return on(y, m, int(arg))
    month, day = (int(x) for x in arg.split("-"))
    d = on(after.year, month, day)
    return d if d > after else on(after.year + 1, month, day)


def next_due(rule, due, today=None):
    """The next time's due: the rule's next day after the due (its time of day kept). Without a due, its first day
    from today on"""
    if due is None:
        today = today or date.today()
        return next_day(rule, today - timedelta(days=1))
    day = due.date() if isinstance(due, datetime) else due
    d = next_day(rule, day)
    return datetime.combine(d, due.time()) if isinstance(due, datetime) else d


def first_due(rule, today=None):
    """A due for a task given a rule and none: the rule's first day from today on"""
    return next_due(rule, None, today)


def label(rule, r=None):
    """"Every Monday", "Monthly on the 1st", "Yearly on 24.12." (the region's way): the row's and --json's words"""
    if not rule:
        return ""
    freq, _, arg = rule.partition(":")
    if freq == "weekly":
        return "Every " + DAY_NAMES[WEEKDAYS.index(arg)]
    if freq == "monthly":
        n = int(arg)
        return "Monthly on the " + ("last day" if n == 31 else f"{n}{ordinal(n)}")
    import when     # here: when.py's region is only needed for this
    region = r or when.region.current()
    month, day = (int(x) for x in arg.split("-"))
    return "Yearly on " + when.region.fmt(date(2000, month, day), region["day"])


def ordinal(n):
    return "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")


def set_rule(task, rule):
    """The rule, or "" to stop the repeating. A task given one without a due gets its first day"""
    task.set(NAME, rule)
    if rule and task.time("DUE") is None:
        task.set_time("DUE", first_due(rule))


def copy(task, n=None, up=None):
    """The next time of a done task with a rule: a new task, not saved, or None when the task has no rule. The done
    one loses its rule, so its Undone (a mistaken Done) doesn't make a second next time later. n: its number, the next
    free one without. up: the UID of the task it goes in ("" for none), the done one's without"""
    rule = of(task)
    if not rule:
        return None
    new = ics.Task.new(task.get("SUMMARY"))
    for name in COPIED:
        new.set(name, task.get(name))
    kind.set_kind(new, kind.of(task))
    up = work.parent(task) if up is None else up
    if up:
        work.set_parent(new, up)
        inside.put_last(new, up)
    new.set(NAME, rule)
    new.set_time("DUE", next_due(rule, task.time("DUE")))
    numbering.give(new, n)
    task.remove(NAME)
    return new


def follow(closed, every):
    """[(list, path, task)] of the next times of the tasks being marked done ([(list, path, task)]; every: all tasks,
    as store.load() gives them): the done ones lose their rule here, before they are saved"""
    import store    # here: only Done needs the files
    shut = {t.get("UID") for _, _, t in closed}
    out, top = [], numbering.highest()
    for lst, _, task in closed:
        new = copy(task, top + len(out) + 1, home(task, every, shut))
        if new is not None:
            out.append((lst, store.path_for(lst, new), new))
    return out


def home(task, every, shut):
    """The UID the next time goes in: the nearest task the done one is inside that stays open, "" for none. Its own
    parent closing with it (--with-inner) would leave the next time open inside a done task, where no view shows it
    (#4694)"""
    import inner_done
    import store
    for _, _, t in inner_done.ancestors(task, every):
        if t.get("UID") not in shut and not store.is_done(t):
            return t.get("UID")
    return ""


def said(nexts):
    """Done's outcome goes on with the next time, if one came"""
    if not nexts:
        return ""
    import when
    task = nexts[0][2]
    return f"; it repeats: the next is #{numbering.number(task)}, due {when.label(task.time('DUE'))}"


def reply(nexts):
    """Done's --json: next, the next time's number (0 for none), and next_due"""
    task = nexts[0][2] if nexts else None
    return {"next": numbering.number(task) if task else 0, "next_due": ics.as_text(task.time("DUE")) if task else None}
