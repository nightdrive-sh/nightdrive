#!/usr/bin/env python3
"""The order of the tasks inside a task (#4095). The task's page (Status.children) and `tasks show` list them by their
place (order.py) alone, not by due, so a plan's steps read in the order they are done.

A task put inside one (add --parent, edit --parent) goes after those already there. One moved in from elsewhere kept
its own place, from when it was made, and so came first among steps made after it (#4061's #3401, step 4 of 7, was
first). A move among them (tasks move --before/--after one of them, or --inside with --to) goes by those alone, of
any list and whatever their dues: their dues order them only in Today and Upcoming, where they show among the rest.
"""

import order
import store
import work


def siblings(up, but="", loaded=None):
    """[(list, path, task)] of the tasks inside the one whose UID is `up`, but the one `but`"""
    loaded = store.load() if loaded is None else loaded
    return [x for x in loaded if work.parent(x[2]) == up and x[2].get("UID") != but]


def put_last(task, up):
    """Gives `task` a place after every task inside `up`, when it would sort before one of them; the caller saves it.
    Only its own file changes, as a move writes only the moved task (order.py)"""
    keys = [order.key(t) for _, _, t in siblings(up, task.get("UID"))]
    if keys and order.key(task) <= max(keys):
        order.write(task, max(keys) + order.STEP)


def group(task, near, asked):
    """(loaded, rows) when a move of `task` goes among the tasks inside the same task as it: asked (--inside), or next
    to one of them (`near`, the task named by --before/--after). rows are the open ones, in order, `task` among them.
    None when the move goes by its list (order.group)"""
    up = work.parent(task)
    if asked and not up:
        raise ValueError(f"{task.get('SUMMARY')!r} isn't inside a task: --inside moves among the tasks inside one.")
    if not up or not (asked or (near is not None and work.parent(near) == up)):
        return None
    loaded = store.load()
    return loaded, order.ordered([t for _, _, t in siblings(up, loaded=loaded) if not store.is_done(t)])
