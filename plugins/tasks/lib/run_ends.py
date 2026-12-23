#!/usr/bin/env python3
"""How each session at rest ended its last turn, kept on disk (#5782): runs.every() is asked every 2 s by the window and
every 4 s by the bottom bar, and opening every session's events file for its last line took most of it, more with each
run ever made. An entry holds while the events file is the same (its inode, mtime and size), as heads.py's do.

Only a turn that ended is kept (runs.every): what a turn cut off or running reads as depends on more than its file."""

import json

import private
import store

KEPT = store.STATE / "run-ends.json"    # {sid: [ino, mtime_ns, size, status, message, at]}


def read():
    try:
        data = json.loads(KEPT.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def stamp(entry):
    """What tells the events file (its os.DirEntry) is the same; None when it has gone since the folder was read"""
    try:
        st = entry.stat()
    except OSError:
        return None
    return [st.st_ino, st.st_mtime_ns, st.st_size]


def hit(kept, sid, now):
    """The session's kept entry when its events file is still as it was, else None"""
    e = kept.get(sid)
    return e if isinstance(e, list) and len(e) == 6 and e[:3] == now else None


def write(ends):
    try:
        private.write(KEPT, json.dumps(ends, ensure_ascii=False))
    except OSError:
        pass        # a read-only state folder: slower, not wrong
