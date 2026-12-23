#!/usr/bin/env python3
"""A run's sandbox goes down with its work (#5849): `sandbox_end.py N`, run by turn.py as task N's Claude has ended.

A sandbox (docs/sandbox.md: ~1 GB, some 40 inotify instances of the user's 1024) that a run started for its checks used
to go only with the worktree, and that stays until the user marks the task done: ten were up at once, their runs landed
hours before. Two places close it now:
- here, as the turn ends (once a command it left in the background has, which may use it: turn.py holds Claude so
  long). Every run comes through it, also one with nothing to land, stopped or failed, and one that lands by itself
  does so within its turn and may check something after;
- work.land, for a Land pressed later: Try has brought the sandbox up again by then.
The next turn, or Try, that needs one starts it again (`sandbox check`, `shot` … do so by themselves).

It stays while the task waits for the user (track.WAITING: they may be asked to look at it) and while Try's terminal
shows it. turn.py keeps away from the store, so this is a command with the spec's environment, as began.py.
"""

import sys
from pathlib import Path

import one_run
import store
import track
import work
import worktree


def ended(n):
    """Task n's sandboxes down, in every repo it has a worktree in; returns the worktrees they were of"""
    _, _, task = store.find(str(n))
    with one_run.unless_starting(task) as got:      # held to the end: a new turn starts only once they are down
        if not got or one_run.alive(task.get(work.SESSION)):
            return []       # another turn already: its end does this
        _, _, task = store.find(str(n))
        if track.waiting(task):
            return []
        mine = [wt for wt, m in worktree.every() if m == n and worktree.whose(wt) in ("", task.get("UID"))
                and not watched(wt)]
        for wt in mine:
            worktree.sandbox_down(wt)
        return mine


def watched(wt):
    """Try's terminal is open on this worktree's sandbox: the script (try-sandbox WORKTREE), or the terminal that stays
    after it with the address for a viewer of the user's own (--hold), whose command line ends in the same words"""
    for d in Path("/proc").glob("[0-9]*"):
        try:
            argv = (d / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue        # gone, or another user's
        if any(a.endswith(b"/try-sandbox") and b == str(wt).encode() for a, b in zip(argv, argv[1:])):
            return True
    return False


if __name__ == "__main__":
    try:
        ended(int(sys.argv[1]))
    except (IndexError, ValueError, OSError, store.NotFound) as e:      # a task gone: its worktree's removal does it
        print(f"sandbox_end.py: {e}", file=sys.stderr)
        sys.exit(1)
