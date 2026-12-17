#!/usr/bin/env python3
"""A task's due moved later takes the open tasks inside it along (#4209). #2746 went to tomorrow and its tasks inside,
due the day before, stayed in Today on their own: the user moves the effort and seldom minds the days of its pieces.

When the due moves to a later day, each open task inside it (at any depth) due before the new day (overdue, today, on
the old day) gets the new day, keeping its own time of day if it had one. Those due on the new day or later, and those
with no due, stay as they are. A due moved earlier or taken away moves nothing.

cli.py's edit and snooze set every due here (set_due): the window's keys and DuePanel, `tasks edit --due`, tasks_edit
and tasks_snooze. They put the tasks it returns in the same snapshot, so one Undo puts them all back, and say how many
as `carried`.
"""

from datetime import datetime

import inner_done
import store
import when


def day(due):
    return due.date() if isinstance(due, datetime) else due


def new_due(own, to):
    """The new day, at the task's own time of day when it had one"""
    if isinstance(own, datetime):
        return datetime.combine(day(to), own.time())
    return day(to)


def along(task, old, new):
    """The tasks inside task that go to new with it, as (list, path, task, their new due); [] unless it moved later"""
    if old is None or new is None or day(new) <= day(old):
        return []
    out = []
    for lst, path, inner in inner_done.open_inside(task, store.load()):
        own = inner.time("DUE")
        if own is not None and day(own) < day(new):
            out.append((lst, path, inner, new_due(own, new)))
    return out


def set_due(task, due):
    """A new due, or none, for the task and the tasks inside that go along with it, returned as (path, task) to snapshot
    and save with it (not saved here: the snapshot comes first)"""
    moved = []
    for _, path, inner, own in along(task, task.time("DUE"), due):
        one(inner, own)
        moved.append((path, inner))
    one(task, due)
    return moved


def one(task, due):
    """A DTSTART after the due would make the task invalid, so it goes (an earlier one stays)"""
    task.set_time("DUE", due)
    start = task.time("DTSTART")
    if start is not None and (due is None or when.due_at(start) > when.due_at(due)):
        task.remove("DTSTART")


def words(n):
    """The toast's and the shell's few words: "+4 tasks inside" """
    return f"+{n} task{'' if n == 1 else 's'} inside" if n else ""

