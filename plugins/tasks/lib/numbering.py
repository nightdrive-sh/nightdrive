#!/usr/bin/env python3
"""A task's number (app/PLAN.md): #N, how the user and Claude refer to a task, in commits too.

It is X-NIGHTDRIVE-NUMBER in the VTODO. The next one is the highest number known + 1, counting the trash, so a
trashed task's number isn't given again while its file is kept. A task imported from the Dashboard keeps the
Dashboard's number, so `Dashboard #3743` in an old commit finds the same task, and new ones carry on above them.
A task without a number (the old window's) gets one when it needs one: when a session starts on it.

Over the Hub (after_pull, run by the Hub's rule between a sync's fetch and its send, #4072): a task that comes from
the Hub without a number (written by Companion, which doesn't know every number) gets the next free one on the first
computer that fetches it, and goes back to the Hub with it. Two computers that each give out a number before they sync
can give the same one to two tasks: the newer task (by CREATED) gets the next free number, and its notes say so
(PLAN.md › Steps 3). Both computers decide alike, from the same files, so they write the same; where they still
differ (each gave a different free number), the number that reached the Hub first stays (merge.py's FIRST).
"""

import re
from pathlib import Path

import store
from ics import Line

NUMBER = "X-NIGHTDRIVE-NUMBER"
REF = re.compile(r"^#?(\d+)$")     # what `tasks … ID` reads as a number rather than a UID: 42 or #42


def number(task):
    v = task.get(NUMBER)
    return int(v) if v.isdigit() else None


def highest():
    """The highest number given out: the tasks' and the trash's"""
    import heads    # here: heads imports this file
    best = max((n or 0 for _, _, _, n in heads.heads()), default=0)
    for f in store.TRASH.glob("*/*.ics") if store.TRASH.is_dir() else ():
        try:
            m = re.search(rf"^{NUMBER}:(\d+)", f.read_text(encoding="utf-8", errors="replace"), re.M)
        except OSError:
            continue
        if m:
            best = max(best, int(m.group(1)))
    return best


def give(task, n=None):
    """Sets the task's number (the next free one without n) and returns it; one that has a number keeps it.
    Under store.locked() until the task is saved, or another gets the same"""
    have = number(task)
    if have is not None:
        return have
    n = n if n is not None else highest() + 1
    task.put(Line(NUMBER, {}, str(n)))
    return n


def age(task):
    """Older first: when the task was made, then its UID, so every computer orders the same tasks alike"""
    return (task.get("CREATED") or task.get("DTSTAMP"), task.get("UID"))


def renumbered(task, old, new, why=None):
    """The task gets `new` in place of `old`, said at the end of its notes. The line leaves the new number out: two
    computers that renumber the same task at once write the same notes, and the merge keeps the Hub's number."""
    task.put(Line(NUMBER, {}, str(new)))
    line = (why or RENUMBERED) % old
    notes = task.get("DESCRIPTION")
    task.set("DESCRIPTION", notes + "\n\n" + line if notes else line)
    task.touch()


RENUMBERED = "Renumbered: #%d was another task's too, given on another computer before they synced."
COPY = "Renumbered: #%d stays with the task this is a copy of."     # the Hub's rule's keep_both


@store.locked()
def after_pull(fetched):
    """Numbers for the tasks a sync fetched (paths, see the module's docstring); returns the paths it rewrote. A
    number given here isn't an edit (LAST-MODIFIED stays), so a change made elsewhere meanwhile wins any merge."""
    fetched = {str(p) for p in fetched}
    tasks = [(str(p), t) for _, p, t in store.load()]
    top, changed = highest(), {}
    # Two tasks with one number, one of them just fetched (a duplicate can only come in that way): the newer moves
    same = {}
    for p, t in tasks:
        if number(t) is not None:
            same.setdefault(number(t), []).append((p, t))
    for n, group in sorted(same.items()):
        if len(group) < 2 or not any(p in fetched for p, _ in group):
            continue
        for p, t in sorted(group, key=lambda x: age(x[1]))[1:]:
            top += 1
            renumbered(t, n, top)
            changed[p] = t
            follow(t, n, top, p not in fetched)
    # Fetched without a number: the next free ones, oldest first
    for p, t in sorted(((p, t) for p, t in tasks if p in fetched and number(t) is None), key=lambda x: age(x[1])):
        top += 1
        give(t, top)
        changed[p] = t
    for p, t in changed.items():
        store.write(Path(p), str(t))
    # A task of this computer's renumbered on another one comes back with its new number in a merge, with no
    # duplicate seen here: its worktrees and landings follow it by its UID (#4698)
    try:
        import worktree_own
        for uid, old, new in worktree_own.reconcile({t.get("UID"): number(t) for _, t in tasks}):
            import landing
            landing.follow(uid, old, new, True)
    except (OSError, ValueError):
        pass
    return sorted(changed)


def follow(task, old, new, local=False):
    """What this computer keeps under a renumbered task's old number goes with it (#4698): its worktrees say its new
    one (worktree_own.py), its landings move. Else the task that has old now showed this one's commits waiting to land,
    and its Done removed the worktree this one's session worked in. Nothing here when the task moved is the other
    computer's: it has nothing kept here. local: the task moved was this computer's already (not just fetched), so
    landings recorded here without a UID under old are its."""
    import landing
    import runs
    import worktree_own
    sid = task.get("X-NIGHTDRIVE-SESSION")      # work.SESSION: work imports this module
    try:
        moved = worktree_own.follow(task.get("UID"), old, new, runs.settings(sid).get("dir", "") if sid else "")
        landing.follow(task.get("UID"), old, new, bool(moved) or local)
    except (OSError, ValueError):
        pass    # a worktree git can't read: tasks worktrees shows it under its folder's number


def find(ref):
    """(list, path, task) by its number; None when ref isn't a number"""
    m = REF.match(str(ref).strip())
    if not m:
        return None
    want = int(m.group(1))
    import heads    # here: heads imports this file
    for lst, path, _, n in heads.heads():       # only the one read whole, not every task (#5776)
        task = heads.task(path) if n == want else None
        if task is not None and number(task) == want:
            return lst, path, task
    raise store.NotFound(f"No task #{want}.")
