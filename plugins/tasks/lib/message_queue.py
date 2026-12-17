#!/usr/bin/env python3
"""The files of messages on their way to a Claude session (SID.queue, and SID.sent's on sent.py's side), a JSON string a
line. They have many writers (the window, `tasks say`, another session's tasks_message, turn.py, the mirror), each in a
process of its own, and a message must be in exactly one place however they meet (#4703):

- Every change holds the file's own flock, and looks that the file is still the one at its path: a change puts a new
  file in its place, so one that waited for the old file's lock starts over with the new one.
- A change is a whole new file renamed over the old one, never the old one emptied and written again: a process killed
  in between, or a full disk, left an empty queue.
- A line that can't be read (cut off by a power cut) is passed by; it used to take every message beside it along.
  Lines are split at "\\n" only: a JSON string may hold the other characters splitlines() cuts at (U+2028, as pasted
  from a web page), and one such message made two unreadable lines.

Kept to the standard library, as turn.py: it goes to another computer with it (remote.BUNDLE).
"""

import contextlib
import fcntl
import json
import os
from pathlib import Path


def rows(path):
    """Each line's JSON, oldest first, those that can't be read left out; [] without a file"""
    try:
        raw = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    out = []
    for line in raw.split("\n"):
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def texts(path):
    """The messages, oldest first"""
    return [t for t in rows(path) if isinstance(t, str) and t.strip()]


def write(path, what):
    """The file as these rows, whole; none: no file. SID.queue only under its lock (change)"""
    path = Path(path)
    if not what:
        path.unlink(missing_ok=True)
        return
    tmp = path.with_name(path.name + ".tmp")
    # 0600: what the user wrote is theirs alone (#4707)
    with open(tmp, "w", encoding="utf-8", opener=lambda p, fl: os.open(p, fl, 0o600)) as f:
        f.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in what))
        f.flush()
        os.fsync(f.fileno())        # a message is small and rare, and a power cut is one of the ways they were lost
    os.replace(tmp, path)


@contextlib.contextmanager
def _locked(path, make):
    """The queue's lock, held on the file now at path; False when there is none (and make didn't ask for one)"""
    while True:
        try:
            f = open(path, "a" if make else "r", encoding="utf-8")
        except FileNotFoundError:
            if make:
                raise               # its folder is missing
            yield False
            return
        with f:
            fcntl.flock(f, fcntl.LOCK_EX)
            try:
                same = os.stat(path).st_ino == os.fstat(f.fileno()).st_ino
            except OSError:
                same = False
            if same:
                yield True
                return


def change(path, to, make=False):
    """The messages as to(messages) gives them, None for no change; returns what they were. make: also when there is
    no queue yet"""
    with _locked(path, make) as there:
        was = texts(path) if there else []
        now = to(list(was)) if there else None
        if now is not None:
            write(path, now)
        return was


def add(path, text):
    change(path, lambda was: was + [text], make=True)


def requeue(path, given):
    """Taken by a turn and never read by Claude (a Stop, a crash, a start that failed): back at the head, in their
    order, so the next turn has them"""
    if given:
        change(path, lambda was: list(given) + was, make=True)


def take(path):
    """The messages, and the queue empty"""
    return change(path, lambda was: [])
