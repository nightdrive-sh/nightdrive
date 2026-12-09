#!/usr/bin/env python3
"""What the user's Done would leave behind (#4303), and its question in a terminal: a run's files uncommitted in the
project's own folder, its branch's commits not landed (#4700), or the task's waiting. Done asks first, as the
window's does; `tasks done --anyway` goes ahead.
Apart from cli.py, which it kept under 600 lines (#4369)."""

import sys

import landing
import numbering
import track
import uncommitted
import work
import worktree


def waits_still(task):
    """What Done would leave behind (#4303): "2 files uncommitted in ~/x", "2 commits not in dev" (#4700), why it
    waits (its waiting); [] for nothing"""
    u = uncommitted.of(task, work.last_line(task) if task.get(work.SESSION) else "", always=True)
    why = track.waiting(task)
    return ([uncommitted.words(u)] if u else []) + unlanded(task) + ([why] if why else [])


def unlanded(task):
    """"2 commits not in dev" for each repo whose worktree of the task has commits not landed (#4700): a done task
    leaves Needs you's Land, and its commits would wait in a branch only `tasks worktrees` tells of. The repo is
    named when the task has worktrees in several. Nothing is deleted either way: its worktree stays until landed."""
    n = numbering.number(task)
    if not n:
        return []
    try:
        got = worktree.waiting().get(n, [])
        many = landing.repo_counts().get(n, 1) > 1
    except (OSError, ValueError):
        return []    # git can't read it: Done asks about the rest
    return [landing.held_words(c, base, worktree.repo_of(wt), many) for c, base, _, wt in got]


def ask_anyway(n, held):
    """The user's Done in a terminal: whether it goes ahead (y) all the same"""
    if not (sys.stdin.isatty() and sys.stderr.isatty()):
        return False
    sys.stderr.write(f"#{n} still waits: " + "; ".join(held) + ". Done anyway? [y/N] ")
    try:
        return input().strip().lower() in ("y", "yes")
    except EOFError:
        return False
