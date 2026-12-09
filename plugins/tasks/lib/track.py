#!/usr/bin/env python3
"""What a session tells about its task as it works (#3878), the little the Dashboard's tracking still needs here:

- **Waiting:** X-NIGHTDRIVE-WAITING, why the task waits for the user ("the commit waits for your yes"); none when it
  doesn't. A session in a terminal sets it, so the window's Needs you shows it beside the sessions run in Tasks, and
  the project manager finds what waits. Done clears it: a finished task waits for nothing. So
  does your answer to its session (answered, #4053): a message, Allow or Deny, a question's choice.
  X-NIGHTDRIVE-WAITING-AT keeps when it began to wait (#4083: Needs you's order, the oldest first); new words for
  a task that already waits keep it, as it hasn't come to the list again.
- **Waiting by:** X-NIGHTDRIVE-WAITING-BY, the number of the task whose session set the waiting when that isn't the
  task's own (NIGHTDRIVE_TASK, #3904): a run asked to do another task's work too asks the user in its own thread, so
  the waiting task's page points there ("Asks in #3899") instead of saying it has no session.
- **Note added to:** the why and the decisions go at the end of the task's note (there is no log: the git history
  and the note keep them), without reading and writing back the whole note, which may be long (a release's lines).
- **Ready:** X-NIGHTDRIVE-READY, when Claude said the task is done (#4054): only the user marks a task done, so
  Claude's `tasks done` (its tool, or a Claude session's shell) leaves it open and ready instead, in Needs you until
  the user's Done, whatever they have read. The user's Done clears it, and so does the task's next turn (a message to
  its session, Continue, a queued message as its turn begins: began.py): more work, so not ready any more.
- **Since:** the tasks done since a moment, for the project manager's "what finished since X".

Working isn't a field: a session that works shows itself (the sessions bar, Tasks' runs).
"""

import os
import re

import ics
import numbering
import store

WAITING = "X-NIGHTDRIVE-WAITING"
WAITING_BY = "X-NIGHTDRIVE-WAITING-BY"
WAITING_AT = "X-NIGHTDRIVE-WAITING-AT"
READY = "X-NIGHTDRIVE-READY"
WAITING_MAX = 255   # characters: a row's second line, not a note
SINCE = re.compile(r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2})?$")


def waiting(task):
    return task.get(WAITING).strip()


def waiting_at(task):
    """When it began to wait, as ics.stamp() writes it; "" when it doesn't. One set waiting before the stamp was kept
    (#4083) has its last change for the best guess"""
    if not waiting(task):
        return ""
    return task.get(WAITING_AT).strip() or task.get("LAST-MODIFIED").strip() or task.get("DTSTAMP").strip()


def waiting_by(task):
    """The number of the task whose session asks for it, 0 when it is the task's own (or none says)"""
    v = task.get(WAITING_BY).strip()
    return int(v) if v.isdigit() else 0


def caller_task():
    """The task of the session that runs this command (a run's or a `--task` session's NIGHTDRIVE_TASK), else 0"""
    v = os.environ.get("NIGHTDRIVE_TASK", "").strip().lstrip("#")
    return int(v) if v.isdigit() else 0


def caller_list():
    """The list id of the caller's own task (a run's), "" when there is none or it is gone. A run that adds a task
    without naming a list means its own project: the default list (Omat, its folder ~/Projects) made #4729's run's
    #4918 run there instead of in its dotfiles worktree (#4919)."""
    n = caller_task()
    if not n:
        return ""
    try:
        return store.find(str(n))[0]["id"]
    except store.NotFound:
        return ""


def set_waiting(task, text, by=None):
    """Why the task waits, or "" when it no longer does. by: the task whose session says so (caller_task() unless
    given), kept only when it is another task's, whose thread then has the question"""
    text = " ".join((text or "").split())
    if len(text) > WAITING_MAX:
        raise ValueError(f"Why it waits is at most {WAITING_MAX} characters.")
    by = caller_task() if by is None else by
    if text:
        if not waiting(task):
            task.set(WAITING_AT, ics.stamp())
        task.set(WAITING, text)
    else:
        task.remove(WAITING)
        task.remove(WAITING_AT)
    if text and by and by != numbering.number(task):
        task.set(WAITING_BY, str(by))
    else:
        task.remove(WAITING_BY)


def answered(task):
    """The user has answered the task's session (#4053): a message to it, or Allow, Deny or a question's choice.
    What the session said the task waits for is answered then, and so is another task's waiting whose
    question this session asked (waiting_by): left, it stayed in Needs you as "Waits for you" until the session
    cleared it itself, often only at its end. A session that still waits says so again, and its reply shows in
    Needs you until read anyway."""
    uid, n = task.get("UID"), numbering.number(task)
    with store.locked():
        for _, p, t in store.load():
            if waiting(t) and (t.get("UID") == uid or (n and waiting_by(t) == n)):
                set_waiting(t, "", by=0)
                store.save(p, t)


def ready(task):
    """When Claude said it is done ("" when it hasn't, or it has had a turn since)"""
    return task.get(READY).strip()


def set_ready(task, on, since=""):
    """Ready for the user's Done (#4054), with when it became so (since: an ics.stamp() of an earlier moment, else
    now); off clears it. Ready waits for nothing else"""
    if on:
        task.set(READY, since or ics.stamp())
        set_waiting(task, "", by=0)
    else:
        task.remove(READY)


@store.locked()
def unready(ref):
    """The task's next turn begins (work.start): more work, so it isn't ready any more"""
    import plan     # plan.py reads track only inside its command
    _, path, task = store.find(ref)
    if ready(task) or plan.ready(task):
        set_ready(task, False)
        plan.set_ready(task, False)     # nor is its plan (#4121): the turn may change it, and its done says so again
        store.save(path, task)


def append_note(task, text):
    """text at the end of the note, after a blank line (a Markdown paragraph, a list's line, a decision)"""
    text = (text or "").strip("\n")
    if not text.strip():
        raise ValueError("Nothing to add to the note.")
    note = task.get("DESCRIPTION").rstrip()
    # A checkbox line after another stays in the same list; anything else starts a paragraph of its own
    joint = "\n" if is_item(note.rsplit("\n", 1)[-1]) and is_item(text) else "\n\n"
    task.set("DESCRIPTION", note + joint + text if note else text)


def is_item(line):
    return bool(re.match(r"^\s*[-*] ", line))


def since(value):
    """The moment --since names, as the rows' completed is written (YYYY-MM-DD or YYYY-MM-DDTHH:MM)"""
    if not SINCE.match(value or ""):
        raise ValueError(f"Since when? {value!r}: write it as 2026-11-29 or 2026-11-29T14:00.")
    return value


def done_since(rows, moment):
    """The rows done at or after moment, the newest first"""
    rows = [r for r in rows if r["done"] and (r["completed"] or "")[:len(moment)] >= moment]
    return sorted(rows, key=lambda r: r["completed"] or "", reverse=True)


def cut(note, chars):
    """The note's start, for a list of many tasks; tasks show gives it whole. 0 is no note at all, not "…" (#4717)"""
    if chars is not None and chars <= 0:
        return ""
    return note if chars is None or len(note) <= chars else note[:chars].rstrip() + "…"
