#!/usr/bin/env python3
"""A plan ready, then an effort (#4121). Claude's done on a task with open tasks inside it is a plan finished, not a
task finished: #4061 split itself into 8 tasks and said done, and showed Finished and Ready with 0/8 of them started.

- **Plan ready:** X-NIGHTDRIVE-PLAN, when Claude said so. The task is in the user's Needs you as Plan ready · #N, with
  Accept plan where Done would be. Its next turn doesn't clear it, unlike Ready (#6233): a question about the plan and
  its answer left #6162 with no Accept plan, though the plan still held. While a turn runs the views show that instead
  (Status.js planReady), and why it waits when the session says so (shown); then the plan, changed or not, is back.
- **Accepted:** X-NIGHTDRIVE-PLAN-ACCEPTED, when the user accepted it (`tasks accept ID`, the page's and row's Accept
  plan). The task stays open as an effort: out of Needs you, its state its progress (0/8) instead of Finished or Ready,
  until the last task inside is done and it goes to Review for the user's Done (inner_done.review: All 8 done).
- Once nothing is inside it any more (the last task inside moved out or trashed, inner_done.emptied; Claude's done
  with none inside), it is neither: the user's Done on it marks it done, never Accept plan (#4872).
- The user's Done on it is as on any task with open tasks inside: it asks first, and closes them too (inner_done.py).
"""

import ics
import store

PLAN = "X-NIGHTDRIVE-PLAN"
ACCEPTED = "X-NIGHTDRIVE-PLAN-ACCEPTED"


def ready(task):
    """When Claude said the plan is ready ("" when it hasn't, or it has been accepted)"""
    return task.get(PLAN).strip()


def shown(task):
    """ready(), as the views have it: "" while the task's session waits for an answer (track.waiting), which comes first"""
    import track        # track's importers reach this module too
    return "" if track.waiting(task) else ready(task)


def accepted(task):
    """When the user accepted the plan ("" when they haven't)"""
    return task.get(ACCEPTED).strip()


def set_ready(task, on):
    """Plan ready for the user's Accept plan; off clears it (Done, accepted)"""
    if on:
        task.set(PLAN, ics.stamp())
    else:
        task.remove(PLAN)


def clear(task):
    """Neither plan ready nor accepted: a task with nothing inside is no plan nor effort (#4872)"""
    set_ready(task, False)
    task.remove(ACCEPTED)


def accept(task):
    """Accepted: an effort from now on, waiting for its tasks inside, not for the user"""
    set_ready(task, False)
    task.set(ACCEPTED, ics.stamp())


def cmd_accept(a):
    import cli          # cli imports this module: its row and change answer are read when the command runs
    import inner_done
    import numbering
    import pm_news
    import signal_emit
    import track
    with store.locked():
        lst, path, task = store.find(a.id)
        if store.is_done(task):
            raise ValueError(f"{task.get('SUMMARY')!r} is done already.")
        if not ready(task) and not accepted(task):
            raise ValueError(f"{task.get('SUMMARY')!r} has no plan waiting: Claude's done on a task with open tasks "
                             "inside makes one.")
        sid = store.snapshot([path])
        accept(task)
        track.set_waiting(task, "", by=0)
        # Its tasks all done meanwhile: Review at once, for the user's Done
        if not inner_done.open_inside(task, store.load()):
            track.set_ready(task, True)
        store.save(path, task)
        store.settle(sid)
    # For the project's PM (#4423): accepted, it may start the tasks inside, and it didn't know until told
    if signal_emit.by() != "claude":
        pm_news.add(lst, pm_news.plan_accepted(numbering.number(task)))
    return cli.changed(lst, task, sid, a, "Plan accepted")


def add_commands(command):
    c = command("accept", cmd_accept)
    c.add_argument("id")
