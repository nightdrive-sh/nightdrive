#!/usr/bin/env python3
"""A task with tasks inside it waits for them (#4084). Its Done closed it while they were still open: #4061, a plan
with 0/8 of its tasks done, sat Ready in Needs you with a Done button that would have closed the whole effort.

- Claude's done on a task with open tasks inside leaves it open, neither Ready nor in Needs you; its row shows how many
  are done (0/8), and the tool says it finishes with them.
- When the last one inside is done, the task goes to Review (ready, track.py) in the user's Needs you, for their Done.
- The user's own Done on such a task asks first (the window's question, the shell's y/N, --with-inner): it marks the
  open tasks inside done too, as a done task's inner ones would otherwise be left open where no view shows them.
- A task done by the run of a task it is inside (its session's NIGHTDRIVE_TASK is its parent's or an ancestor's
  number), which has no session of its own, is done at once (#4068's #4078–#4080): the user checks the run's own task,
  not each piece of it. One with a run of its own is Ready as any other.
- A task added or moved into one in Review takes it out of Review again: it has work left.
"""

import ics
import store
import track
import work
import numbering
import outside
import plan

DEPTH = 20      # levels looked up or down: tasks inside each other are a few deep, a loop must not hang it


def inside(uid, every):
    """The tasks directly inside the task uid, as (list, path, task)"""
    return [x for x in every if uid and work.parent(x[2]) == uid]


def open_inside(task, every, closed=()):
    """Every open task inside task, at any depth, as (list, path, task). closed: UIDs counted as done already (the
    ones this change closes, which every still has open)"""
    out, seen, level = [], {task.get("UID")}, [task.get("UID")]
    for _ in range(DEPTH):
        nxt = []
        for uid in level:
            for x in inside(uid, every):
                u = x[2].get("UID")
                if u in seen:
                    continue
                seen.add(u)
                nxt.append(u)
                if not store.is_done(x[2]) and u not in closed:
                    out.append(x)
        if not nxt:
            break
        level = nxt
    return out


def up(task, every):
    """The task it is inside, as (list, path, task), None for none"""
    uid = work.parent(task)
    return next((x for x in every if uid and x[2].get("UID") == uid), None)


def ancestors(task, every):
    """The tasks it is inside, the nearest first"""
    out, at, seen = [], task, {task.get("UID")}
    for _ in range(DEPTH):
        x = up(at, every)
        if x is None or x[2].get("UID") in seen:
            break
        out.append(x)
        seen.add(x[2].get("UID"))
        at = x[2]
    return out


def by_its_run(task, every):
    """Claude's done comes from the run of a task this one is inside, and this one has no session of its own: done at
    once, for the user checks only the run's own task (#4084)"""
    caller = track.caller_task()
    if not caller or caller == numbering.number(task):
        return False
    if task.get(work.SESSION).strip() or outside.of(task):
        return False
    return any(numbering.number(x[2]) == caller for x in ancestors(task, every))


def review(task, every, closed=()):
    """The task task is inside, when task's done (closed: what this change closes, task among them) left nothing open
    in it: to Review for the user's Done. Returns its (list, path, task), changed but not saved, None when it stays"""
    x = up(task, every)
    if x is None:
        return None
    parent = x[2]
    if store.is_done(parent) or track.ready(parent) or open_inside(parent, every, closed):
        return None
    track.set_ready(parent, True)
    plan.set_ready(parent, False)       # its plan is done with, accepted or not (#4121)
    return x


def emptied(uid, every, gone):
    """The task uid when the task gone leaves it (moved out of it, trashed) and nothing open is left inside: its plan
    ended (#4872). Plan ready with Done acting as Accept plan stayed on #4756 once its one task inside moved out.
    Nothing inside at all: neither plan nor effort. Only done ones left in an accepted effort: Review, as the last one's
    done does (review). Returns its (list, path, task), changed but not saved, None when it stays"""
    x = next((x for x in every if uid and x[2].get("UID") == uid), None)
    if x is None or store.is_done(x[2]) or not (plan.ready(x[2]) or plan.accepted(x[2])):
        return None
    if open_inside(x[2], every, (gone,)):
        return None
    if any(t.get("UID") != gone for _, _, t in inside(uid, every)):
        plan.set_ready(x[2], False)
        track.set_ready(x[2], True)
    else:
        plan.clear(x[2])
    return x


def hold(uid, every):
    """A task now has open work inside it (a task added or moved into it): out of Review, if it was there. Returns its
    (list, path, task), changed but not saved, so the change's snapshot keeps it too; None when it stays"""
    x = next((x for x in every if uid and x[2].get("UID") == uid), None)
    if x is None or store.is_done(x[2]) or not track.ready(x[2]):
        return None
    track.set_ready(x[2], False)
    return x


def reopen_up(task, every):
    """Undone of a task inside done ones (#4403): those it is inside reopen up the chain, as a done task with an open
    one inside showed done on its page (#3185 > #4364 > #4396, 3/3 while its Done named #4396). One in Review leaves
    it, as hold's. Returns their (list, path, task), changed but not saved, so the change's snapshot keeps them"""
    out = []
    for x in ancestors(task, every):
        if store.is_done(x[2]):
            store.reopen(x[2])
        elif not track.ready(x[2]):
            continue
        track.set_ready(x[2], False)
        plan.set_ready(x[2], False)
        out.append(x)
    return out


def reopened_words(above):
    """Undone's answer: "Not done, nor #4364, #3185 it is inside" """
    names = ", ".join(f"#{numbering.number(t)}" if numbering.number(t) else t.get("SUMMARY") for _, _, t in above)
    return f"Not done, nor {names} it is inside" if above else "Not done"


def close(task):
    """Ticked off: done, waiting for nothing, out of Review"""
    task.set("STATUS", "COMPLETED")
    task.put(ics.Line("COMPLETED", {}, ics.stamp()))
    task.put(ics.Line("PERCENT-COMPLETE", {}, "100"))
    track.set_waiting(task, "", by=0)
    track.set_ready(task, False)
    plan.set_ready(task, False)


def count(n):
    return f"{n} open task{'s' if n != 1 else ''} inside"


def ask(n, left):
    """The user's Done in a terminal on a task with open tasks inside: whether they go too (y), else nothing is done"""
    import sys
    if not (sys.stdin.isatty() and sys.stderr.isatty()):
        return False
    names = "\n".join(f"  #{numbering.number(t)} {t.get('SUMMARY')}" for _, _, t in left)
    sys.stderr.write(f"#{n} has {count(len(left))}:\n{names}\nMark them done too? [y/N] ")
    try:
        return input().strip().lower() in ("y", "yes")
    except EOFError:
        return False
