#!/usr/bin/env python3
"""Whose a task's worktree is (#4698): the task's UID and its number now, kept in the worktree's own git folder.

The folder (<repo>-N) and the branch (task/N) are named after the number the task had when its worktree was made. Two
computers can give one number to two tasks before they sync, and the Hub moves the newer to a free number M
(numbering.after_pull). Its worktree stays where it is (a session may be working in it), but before this it stayed
N's: the other task, now N, showed this one's commits waiting to land, and its Done removed the worktree this task's
session worked in. Now the worktree says which task it is (OWNER) and the number that task has (NUMBER, written only
once it differs from the folder's), and worktree.every(), find() and waiting() give it under that number.

A worktree half made (`git worktree add` cut off by its time limit or a kill) left a folder whose files all looked
deleted, which the next run took as its own. MAKING, beside the folder in ROOT, is there while one is made: a worktree
found with it is made again.
"""

import os
import shutil
import time
from pathlib import Path

OWNER = "nightdrive-task"       # the task's UID
NUMBER = "nightdrive-number"    # the task's number, when it isn't the folder's (renumbered)
MAKING = ".{name}.making"       # in ROOT while the worktree is being made: "new" (its branch made now) or "resume"
BROKEN = ".broken"              # in ROOT: a folder git no longer knows as a worktree, set aside rather than deleted


def _read(gd, name):
    try:
        return (Path(gd) / name).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def owner(gd):
    """The UID of the task the worktree is, "" for one made before it was kept"""
    return _read(gd, OWNER)


def keep_owner(gd, uid):
    if uid:
        (Path(gd) / OWNER).write_text(uid + "\n", encoding="utf-8")


def number(gd, folder_number):
    """The number of the task the worktree is: its folder's, unless the task was renumbered since"""
    kept = _read(gd, NUMBER)
    return int(kept) if kept.isdigit() else folder_number


def keep_number(gd, n, folder_number):
    f = Path(gd) / NUMBER
    if n == folder_number:
        f.unlink(missing_ok=True)
    else:
        f.write_text(f"{n}\n", encoding="utf-8")


def making(wt):
    return Path(wt).parent / MAKING.format(name=Path(wt).name)


def set_aside(wt):
    """A folder git doesn't take as a worktree (a remove that failed halfway): moved out of the way, not deleted,
    in case it has something someone wants. Returns where it went."""
    d = Path(wt).parent / BROKEN
    d.mkdir(parents=True, exist_ok=True)
    to = d / f"{Path(wt).name}-{int(time.time())}"
    os.replace(wt, to)
    return to


def force_rmtree(path):
    """A folder git has already let go of, whatever is read-only in it (Go's module cache, #4698's 21_readonly)"""
    def again(func, p, _exc):
        try:
            os.chmod(os.path.dirname(p), 0o700)
            os.chmod(p, 0o700)
        except OSError:
            pass
        func(p)
    if os.path.lexists(path):
        shutil.rmtree(path, onexc=again)


def follow(uid, old, new, session_dir=""):
    """A task renumbered old -> new (numbering.after_pull): its worktrees here go under new. One made before OWNER was
    kept is its own when its session works in it (session_dir). Returns the worktrees that followed."""
    import worktree     # here: it imports this module
    moved = []
    for wt in sorted(worktree.ROOT.glob(f"*-{old}")) if worktree.ROOT.is_dir() else []:
        if not (wt / ".git").exists():
            continue
        try:
            gd = worktree.git_dir(wt)
        except ValueError:
            continue
        mine = owner(gd) == uid if owner(gd) else bool(session_dir) and inside(session_dir, wt)
        if mine and number(gd, old) == old:
            keep_owner(gd, uid)
            keep_number(gd, new, old)
            moved.append(wt)
    return moved


def reconcile(numbers):
    """Each worktree here that keeps its task's UID gets the number that task has now (numbers: {uid: number}): a
    renumbering made on another computer reaches this one in a merge, not as a duplicate (follow()). Returns
    [(uid, old, new)] for those that moved."""
    import worktree     # here: it imports this module
    moved = []
    for wt in sorted(worktree.ROOT.glob("*-*")) if worktree.ROOT.is_dir() else []:
        k = worktree.folder_number(wt)
        if k is None or not (wt / ".git").exists():
            continue
        try:
            gd = worktree.git_dir(wt)
        except ValueError:
            continue
        uid = owner(gd)
        now = numbers.get(uid) if uid else None
        if now is not None and now != number(gd, k):
            moved.append((uid, number(gd, k), now))
            keep_number(gd, now, k)
    return moved


def half_made(path):
    """path is in a worktree of ROOT whose making was cut off (MAKING still there)"""
    import worktree
    root = worktree.ROOT.resolve()
    p = Path(os.path.realpath(path))
    if root not in p.parents:
        return False
    top = root / p.relative_to(root).parts[0]
    return making(top).exists()


def inside(path, folder):
    path, folder = os.path.realpath(path), os.path.realpath(folder)
    return path == folder or path.startswith(folder + os.sep)
