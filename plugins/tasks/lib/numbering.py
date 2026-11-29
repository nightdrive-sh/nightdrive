#!/usr/bin/env python3
"""A task's number (TasksNew, tasksnew/PLAN.md): #N, how the user and Claude refer to a task, in commits too.

It is X-NIGHTDRIVE-NUMBER in the VTODO. The next one is the highest number known + 1, counting the trash, so a
trashed task's number isn't given again while its file is kept. A task imported from the Dashboard keeps the
Dashboard's number, so `Dashboard #3743` in an old commit finds the same task, and new ones carry on above them.
A task without a number (the old window's, another app's) gets one when it needs one: when a session starts on it.
Two computers that each give out a number before they sync can give the same one; the Hub's rule will give the newer
task the next free number (PLAN.md › Steps 3).
"""

import re

import store
from ics import Line

NUMBER = "X-NIGHTDRIVE-NUMBER"
REF = re.compile(r"^#?(\d+)$")     # what `tasks … ID` reads as a number rather than a UID: 42 or #42


def number(task):
    v = task.get(NUMBER)
    return int(v) if v.isdigit() else None


def highest():
    """The highest number given out: the tasks' and the trash's"""
    best = 0
    for _, _, task in store.load():
        best = max(best, number(task) or 0)
    for f in store.TRASH.glob("*/*.ics") if store.TRASH.is_dir() else ():
        m = re.search(rf"^{NUMBER}:(\d+)", f.read_text(encoding="utf-8", errors="replace"), re.M)
        if m:
            best = max(best, int(m.group(1)))
    return best


def give(task, n=None):
    """Sets the task's number (the next free one without n) and returns it; one that has a number keeps it"""
    have = number(task)
    if have is not None:
        return have
    n = n if n is not None else highest() + 1
    task.put(Line(NUMBER, {}, str(n)))
    return n


def find(ref):
    """(list, path, task) by its number; None when ref isn't a number"""
    m = REF.match(str(ref).strip())
    if not m:
        return None
    want = int(m.group(1))
    for t in store.load():
        if number(t[2]) == want:
            return t
    raise store.NotFound(f"No task #{want}.")
