#!/usr/bin/env python3
"""Every task's session, number and due day without parsing every task (#4003): the sessions bar asks often
(runs_bar.py), and store.load() parsed all ~720 .ics files each time (~0.09 s) to find the few with a session. So do
a task's number (numbering.py) and the minute's look for what has come due (due.py), ~0.24 s of 2 400 tasks (#5776).

Each file's are read from a cache on disk keyed by its inode, mtime and size: only a file that changed (store.write
replaces it, so a new inode) is parsed again, with ics.Task, so the values are the same a full load gives. The caller
parses whole only the tasks it needs (task()).
"""

import json

import file_cache
import numbering
import store
from ics import Task

CACHE = store.STATE / "heads.json"    # {path: [ino, mtime_ns, size, session, number, due day while open]}
SESSION = "X-NIGHTDRIVE-SESSION"      # work.SESSION, without all that work imports


def task(path):
    """The whole task at path, None when it is gone or not a VTODO"""
    try:
        return Task(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return None


def head(t):
    """What is kept of a task: its session ("" for none), its number and, while it is open, the day it is due"""
    due = None if store.is_done(t) else t.time("DUE")
    return [t.get(SESSION), numbering.number(t), due and due.isoformat()[:10]]


def every():
    """(list, path, session, number, due day or None) of every task, in store.load()'s order; a file that isn't a VTODO
    is skipped"""
    old, new, changed, out = file_cache.read(CACHE), {}, False, []
    for lst in store.lists():
        for f in sorted(lst["path"].glob("*.ics"), key=lambda f: f.name):
            try:
                key, stamp = str(f), file_cache.stamp(f.stat())
                entry = old.get(key)
                if not (isinstance(entry, list) and len(entry) == 6 and entry[:3] == stamp):
                    text, changed = f.read_text(encoding="utf-8", errors="replace"), True
                    try:
                        entry = stamp + head(Task(text))
                    except ValueError:
                        entry = stamp + [None] * 3      # not a task: kept too, so it isn't parsed again each time
            except OSError:
                continue
            new[key] = entry
            if entry[3] is not None:
                out.append((lst, f, *entry[3:]))
    if changed or len(new) != len(old):
        try:
            store.write(CACHE, json.dumps(new))
        except OSError:
            pass    # a read-only state folder: slower, not wrong
    return out


def heads():
    """[(list, path, session, number)] of every list"""
    return [h[:4] for h in every()]


def due_by(day):
    """[(list, path)] of the open tasks due on that day (a date) or before"""
    return [(lst, path) for lst, path, _, _, due in every() if due and due <= day.isoformat()]
