#!/usr/bin/env python3
"""Every task's session and number without parsing every task (#4003): the sessions bar asks often (runs_bar.py), and
store.load() parsed all ~720 .ics files each time (~0.09 s) to find the few with a session.

heads() gives (list, path, session, number) for every task, read from a cache on disk keyed by each file's inode,
mtime and size: only a file that changed (store.write replaces it, so a new inode) is parsed again, with ics.Task, so
the values are the same a full load gives. The caller parses whole only the tasks it shows (task()).
"""

import json

import numbering
import store
import work
from ics import Task

CACHE = store.STATE / "heads.json"    # {path: [ino, mtime_ns, size, session, number]}


def task(path):
    """The whole task at path, None when it is gone or not a VTODO"""
    try:
        return Task(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return None


def _read_cache():
    try:
        data = json.loads(CACHE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def heads():
    """[(list, path, session, number)] of every list (session "" for a task without one), as store.load() orders them; a file that isn't a VTODO is skipped"""
    old, new, changed, out = _read_cache(), {}, False, []
    for lst in store.lists():
        for f in sorted(lst["path"].glob("*.ics")):
            try:
                st = f.stat()
            except OSError:
                continue
            key, stamp = str(f), [st.st_ino, st.st_mtime_ns, st.st_size]
            hit = old.get(key)
            if isinstance(hit, list) and len(hit) == 5 and hit[:3] == stamp:
                entry = hit
            else:
                t, changed = task(f), True
                # A file that isn't a task is kept too (session None), so it isn't parsed again each time
                entry = stamp + ([t.get(work.SESSION), numbering.number(t)] if t is not None else [None, None])
            new[key] = entry
            if entry[3] is not None:
                out.append((lst, f, entry[3], entry[4]))
    if changed or len(new) != len(old):
        try:
            store.write(CACHE, json.dumps(new))
        except OSError:
            pass    # a read-only state folder: slower, not wrong
    return out
