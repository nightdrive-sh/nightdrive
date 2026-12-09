"""The list a task added from a task's run goes to when none is named (#4919).

#4729's run added #4918 with tasks_add and no list: it went to the default list (Omat, its folder ~/Projects), and
tasks_run without a dir then started #4918 there instead of in a dotfiles worktree. A run that adds a task without a
list means its own project, so the task goes to the run's task's list, and its run gets that project's worktree.

Only when the run works in that list's folder (or a worktree of it): a run started with a dir of its own (a Companion
task on the Nightdrive list) would give the new task a list whose runs go elsewhere, so it keeps the default then."""

import os

import folders
import runs
import store
import track
import work
import worktree


def of_caller():
    """The list id of the calling session's task (NIGHTDRIVE_TASK), "" for none, one gone, or a run elsewhere"""
    n = track.caller_task()
    if not n:
        return ""
    try:
        lst, _, task = store.find(str(n))
    except store.NotFound:
        return ""
    kept = runs.settings(task.get(work.SESSION)).get("dir", "") if task.get(work.SESSION) else ""
    return lst["id"] if not kept or worktree.ours(kept) or same(kept, folders.folder(lst)) else ""


def same(a, b):
    return bool(b) and os.path.realpath(os.path.expanduser(a)) == os.path.realpath(os.path.expanduser(b))
