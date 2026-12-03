#!/usr/bin/env python3
"""Waiting for other tasks (#4369): a task finished as far as it goes whose check needs another task done first
(Companion's desktop view works on the real machine only once #4362 is done) says "Waiting for #4362" where Ready was,
and stays out of Needs you, so the user doesn't have to ask which Ready ones they can really mark done.

- Kept in the VTODO as X-NIGHTDRIVE-WAITS-FOR, the numbers comma-separated ("4362,4361"); the Hub carries it as the
  rest. Set by Claude's done (tasks_done waits_for, `tasks done N --waits-for M`), by `tasks edit N --waits-for M`
  ("" clears it) and the task page's line.
- What still holds is computed from the other tasks each time it is read (open()): a task done on another computer, or
  trashed, holds nothing up any more. So the row's waits_for lists only the open ones, and an empty list is Ready again.
- The user's Done of the last one it waits for releases it (release()): the field goes, and it is Ready again from
  that moment, so it comes to the end of Needs you, with task.ready's signal as any other.
- Not the waiting field (track.py): that one waits for the user, and keeps the task in Needs you.
"""

import re

import numbering
import store

FIELD = "X-NIGHTDRIVE-WAITS-FOR"
MAX = 20    # numbers: a row's label, not a list of dependencies


def of(task):
    """The numbers it says it waits for, in the order given"""
    return [int(x) for x in re.findall(r"\d+", task.get(FIELD))]


def parse(value):
    """--waits-for's "4362, #4361" (or a list of numbers) as numbers; [] for "" (clear)"""
    if isinstance(value, (list, tuple)):
        value = ",".join(str(v) for v in value)
    value = str(value or "").strip()
    if value and not re.fullmatch(r"#?\d+(\s*[, ]\s*#?\d+)*", value):
        raise ValueError(f"Waits for which tasks? {value!r}: write their numbers, as 4362 or 4362,4361.")
    out = []
    for n in (int(x) for x in re.findall(r"\d+", value)):
        if n not in out:
            out.append(n)
    if len(out) > MAX:
        raise ValueError(f"A task waits for at most {MAX} others.")
    return out


def put(task, numbers, every=None):
    """Sets what it waits for ([] clears it). Each must be a task of its own, not this one"""
    if not numbers:
        task.remove(FIELD)
        return
    own = numbering.number(task)
    if own in numbers:
        raise ValueError(f"#{own} can't wait for itself.")
    every = store.load() if every is None else every
    known = {numbering.number(t) for _, _, t in every}
    missing = [n for n in numbers if n not in known]
    if missing:
        raise store.NotFound("No task " + ", ".join(f"#{n}" for n in missing) + ".")
    task.set(FIELD, ",".join(str(n) for n in numbers))


def open_numbers(every):
    """The numbers of the tasks not done yet"""
    return {numbering.number(t) for _, _, t in every if not store.is_done(t)} - {None}


def open_of(task, still):
    """Of what it waits for, those still open (still: open_numbers())"""
    return [n for n in of(task) if n in still]


def mark(rows, every=None):
    """Each row's waits_for (cli.py's rows, made with of()) narrowed to the tasks still open. every: store.load(),
    read here only when a row waits"""
    if not any(r.get("waits_for") for r in rows):
        return rows
    still = open_numbers(store.load() if every is None else every)
    for r in rows:
        if r.get("waits_for"):
            r["waits_for"] = [n for n in r["waits_for"] if n in still]
    return rows


def release(closed, every):
    """The tasks a Done lets go (closed: the numbers this change marks done): open ones that waited only for what is
    done now. Each gets its field cleared and is Ready again from now. Returns their (list, path, task), changed but not
    saved, so the change's snapshot keeps them"""
    import track    # track reads the store too; here only when a task is done
    closed = set(closed) - {None}
    if not closed:
        return []
    still = open_numbers(every) - closed
    out = []
    for x in every:
        t = x[2]
        mine = of(t)
        if store.is_done(t) or numbering.number(t) in closed or not mine or not closed & set(mine) or [n for n in mine if n in still]:
            continue
        t.remove(FIELD)
        if track.ready(t):
            track.set_ready(t, True)    # from now: it comes to Needs you now, the last of its rows
        out.append(x)
    return out


def words(numbers):
    """"Waiting for #4362, #4361\""""
    return "Waiting for " + ", ".join(f"#{n}" for n in numbers)
