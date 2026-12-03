#!/usr/bin/env python3
"""What the user's Done would leave behind (#4303), and its question in a terminal: a run's files uncommitted in the
project's own folder, or the task's waiting. Done asks first, as the window's does; `tasks done --anyway` goes ahead.
Apart from cli.py, which it kept under 600 lines (#4369)."""

import sys

import track
import uncommitted
import work


def waits_still(task):
    """What Done would leave behind (#4303): "2 files uncommitted in ~/x", why it waits (its waiting); [] for nothing"""
    u = uncommitted.of(task, work.last_line(task) if task.get(work.SESSION) else "", always=True)
    why = track.waiting(task)
    return ([uncommitted.words(u)] if u else []) + ([why] if why else [])


def ask_anyway(n, held):
    """The user's Done in a terminal: whether it goes ahead (y) all the same"""
    if not (sys.stdin.isatty() and sys.stderr.isatty()):
        return False
    sys.stderr.write(f"#{n} still waits: " + "; ".join(held) + ". Done anyway? [y/N] ")
    try:
        return input().strip().lower() in ("y", "yes")
    except EOFError:
        return False
