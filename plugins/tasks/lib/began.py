#!/usr/bin/env python3
"""A turn of a task's session began (#4235): `began.py N`, run by turn.py as each turn with a prompt begins.

A new turn is more work, so the task is neither ready (Claude's done, #4054) nor done any more: it goes back among
the open ones, as Open would put it, and the session's own `tasks done` at the end of the turn makes it Ready again,
with its Land. work.start and work.say did this when they started a turn or wrote to one, but a message that waited
in the queue (written while a turn ran, the PM's tasks_message too) began its turn inside turn.py, after the session
had said done: the task stayed Ready, or done, and the turn's commits waited on task/N unseen (#4222, #4067).

A task the user has marked done is opened again too, without asking: a turn on it may commit, and a commit nobody
sees (no Land, as a done task has none) is worse than a task back in the list, which the user can tick off again.

turn.py keeps away from the store (a unit starts with the user manager's environment), so this runs as a command
with the spec's environment, the caller's tasks folder.
"""

import sys

import store
import track


@store.locked()
def began(ref):
    """Neither ready nor done: returns whether it was done (opened again)"""
    track.unready(ref)
    _, path, task = store.find(ref)
    if not store.is_done(task):
        return False
    store.reopen(task)
    store.save(path, task)
    return True


if __name__ == "__main__":
    try:
        began(sys.argv[1])
    except (IndexError, ValueError, OSError, store.NotFound) as e:     # a task gone: the turn goes on
        print(f"began.py: {e}", file=sys.stderr)
        sys.exit(1)
