#!/usr/bin/env python3
"""One Land or Unland at a time in a repo (#4699).

Review #4655: two Lands into one checkout at once both rebased onto the same tip, and the second's fast-forward
stopped on git's "Diverging branches". So each holds a lock in the repo's common git folder from its rebase to its
record: a project that is itself a worktree of the repo (~/dotfiles-calendar) shares it, as it shares the branches.
Its holder alive is also how landing.settled() tells a landing still under way from one whose process died.
"""

import contextlib
from pathlib import Path

import file_lock
import worktree

NAME = "nightdrive-land.lock"
WAIT_S = 90         # another Land's rebase and merge: longer than a file's change, shorter than tasks_land's 120 s
BUSY = "Another Land has held {repo} for too long: nothing was landed. Try again."


def path(where):
    """The lock file of the repo where (a checkout or one of its worktrees) is in"""
    common = worktree.git(where, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(common) / NAME


@contextlib.contextmanager
def held(where):
    with file_lock.hold(path(where), WAIT_S, BUSY.format(repo=Path(where).name)):
        yield


def busy(where):
    """Whether a Land or Unland of another process holds the repo now; False when git can't tell (the checkout gone)"""
    try:
        return file_lock.held_elsewhere(path(where))
    except (OSError, ValueError):
        return False
