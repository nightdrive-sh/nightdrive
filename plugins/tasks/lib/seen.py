#!/usr/bin/env python3
"""Which of Claude's replies the user has read (#3920): a task whose session ended its turn (Your turn, Finished)
leaves Needs you (a done one To review, #3954) once its page has been opened after that turn, and comes back with
the next one.

Kept on this computer, in Tasks' state folder (seen.json: {task UID: {"last": its session's last line then, "at": when,
ms}}), not in the task's file: reading isn't a change to the task, and the calendar files sync to other apps. The window
marks it as the page opens (cli.py seen); a notification or Companion can mark it the same way.
"""

import json
import time

import store

FILE = store.STATE / "seen.json"
KEEP = 2000   # the newest marks kept: an old task's mark only matters while it is open


def every():
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def mark(uid, last, at=None):
    """The task's reply, read now (or at `at`, ms): returns its mark"""
    return mark_many({uid: last}, at)[uid]


def mark_many(lasts, at=None):
    """{UID: its last line}, read now (or at `at`, ms), in one write: To review's Mark all seen (#3954). Returns
    every mark"""
    data = every()
    when = int(at if at is not None else time.time() * 1000)
    for uid, last in lasts.items():
        data[uid] = {"last": last or "", "at": when}
    if len(data) > KEEP:
        data = dict(sorted(data.items(), key=lambda kv: kv[1].get("at", 0))[-KEEP:])
    store.write(FILE, json.dumps(data, ensure_ascii=False, indent=1) + "\n")
    return data
