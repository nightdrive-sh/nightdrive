#!/usr/bin/env python3
"""The worktrees of done, landed tasks removed (work.tidy, #3905), only when nobody works in them (#4698).

It used to look only for a turn running (runs.running) and a terminal showing the session, and removed the rest:
- a session kept between turns for a command in the background (runs.held) lost that command's folder;
- Try's window or terminal went on running from a deleted folder, on the user's real data;
- a start of the task between the look and the removal (which waits up to 120 s for the sandbox to go down) lost the
  folder it had just been given.
Now the task's start lock (one_run) is held from the last look to the removal, so no turn begins meanwhile, and any
process whose folder is in the worktree (Try's app or terminal, a held command, a shell) keeps it. A task starting
now holds that lock: its worktree is left to it, never waited for (a start tidies the others' while holding its own).
"""

import os
from pathlib import Path

import one_run
import runs
import store
import work
import worktree


def tidy(only=None, but=None):
    """only: that task's alone (its number); but: not that task's (its UID: one about to start a turn, whose
    worktree may have another number, renumbered). Returns the numbers removed and what
    was kept, {number: why}."""
    removed, kept = [], {}
    for wt, n in worktree.every():
        if only is not None and n != only:
            continue
        task = task_of(wt, n)
        if task is None or (but and task.get("UID") == but) or not store.is_done(task) or not worktree.landed(wt, n):
            continue
        with one_run.unless_starting(task) as got:
            if not got:
                continue    # a turn is starting in it
            task = task_of(wt, n)   # again, now that no start can come between
            if task is None or not store.is_done(task) or busy(task, wt):
                continue    # the next tidy, once it is free
            try:
                why = worktree.remove(wt, n)
            except ValueError as e:     # its repo moved or broke: left as it is
                why = str(e)
        if why:
            kept[n] = why
        else:
            removed.append(n)
    return {"removed": removed, "kept": kept}


def task_of(wt, n):
    """The task the worktree is: the one whose UID it keeps (its number may have moved, worktree_own.py), else task
    n; None for another computer's number or a task deleted (`tasks worktrees` shows it)"""
    uid = worktree.whose(wt)
    try:
        _, _, task = store.find(uid or str(n))
    except (ValueError, store.NotFound):
        return None
    return task if not uid or task.get("UID") == uid else None


def busy(task, wt):
    """Someone works in the worktree: the session's turn, or one just launched, a session held for its background
    commands, a terminal showing it, or any process in its folder"""
    sid = task.get(work.SESSION)
    if sid and (one_run.alive(sid) or runs.held(sid)):
        return True
    import handoff  # here: handoff imports work
    if sid and handoff.in_terminal(sid):
        return True
    return in_use(wt)


def in_use(wt):
    """A process of this user's (not this one) works in a folder inside wt: Try's app (qs -p, started there) or its
    terminal's shell, a background command, a shell cd'd into it"""
    root = os.path.realpath(wt)
    me = os.getpid()
    for d in Path("/proc").iterdir() if os.path.isdir("/proc") else ():
        if not d.name.isdigit() or int(d.name) == me:
            continue
        try:
            cwd = os.readlink(d / "cwd")
        except OSError:
            continue    # gone, or another user's
        cwd = cwd.removesuffix(" (deleted)")
        if cwd == root or cwd.startswith(root + os.sep):
            return True
    return False
