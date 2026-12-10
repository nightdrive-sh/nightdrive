#!/usr/bin/env python3
"""Which of Claude's replies the user has read (#3920): a task whose session ended its turn (Your turn, Finished)
leaves Needs you once its page has been opened after that turn, and comes back with the next one.

Kept on this computer, in Tasks' state folder (seen.json: {task UID: {"last": its session's last line then, "at": when,
ms}}), not in the task's file: reading isn't a change to the task, and the calendar files sync to other apps. The window
marks it as the page opens (cli.py seen); a notification or Companion can mark it the same way. Seen, the Needs you row's
and the page's button (#4941), marks it too, a turn that broke off as well; its Undo clears the mark (cli.py seen --clear).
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


@store.locked()
def mark(uid, last, at=None):
    """The task's reply, read now (or at `at`, ms): returns its mark"""
    data = every()
    data[uid] = {"last": last or "", "at": int(at if at is not None else time.time() * 1000)}
    if len(data) > KEEP:
        data = dict(sorted(data.items(), key=lambda kv: kv[1].get("at", 0))[-KEEP:])
    store.write(FILE, json.dumps(data, ensure_ascii=False, indent=1) + "\n")
    return data[uid]


@store.locked()
def clear(uid, at=None):
    """Its mark taken away (Seen's Undo, #4941): the reply is unread again, so back in Needs you. at: only the mark
    Seen made then; one made since (the next reply read) is the user's newer reading, which an old Undo leaves"""
    data = every()
    if uid in data and (at is None or data[uid].get("at") == at):
        del data[uid]
        store.write(FILE, json.dumps(data, ensure_ascii=False, indent=1) + "\n")
