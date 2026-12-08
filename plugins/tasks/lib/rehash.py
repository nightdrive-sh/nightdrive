#!/usr/bin/env python3
"""The notes that name a landed branch's commits, told their new hashes (#3927).

A run adds its line to the next release's task (`- [ ] … (#N, 18905e6a)`) before it lands, and tasks_land rebases its
branch, which gives every commit a new hash: the line then named a commit that is in no branch. worktree.rewritten()
pairs the old hashes with the new; here every task's note that names an old one, at any length from 7 characters,
gets the new one at the same length. Nothing needs to know which task is the release's, and the run's own note is
put right too. One undo step takes the changes back (store.snapshot).
"""

import re

import numbering
import store

HEX = re.compile(r"\b[0-9a-f]{7,40}\b")


def replace(text, rewritten):
    """text with the hashes rewritten names (a prefix of an old one, 7 or more characters) as their new ones, cut to
    the same length. A prefix that more than one old hash starts with stays as it is."""
    def new(m):
        token = m.group(0)
        hits = [o for o in rewritten if o.startswith(token)]
        return rewritten[hits[0]][:len(token)] if len(hits) == 1 else token
    return HEX.sub(new, text)


@store.locked()
def notes(rewritten):
    """Every task's note told the new hashes; the numbers of the tasks changed"""
    if not rewritten:
        return []
    changed = []
    for lst, path, task in store.load():
        note = task.get("DESCRIPTION")
        after = replace(note, rewritten) if HEX.search(note) else note
        if after != note:
            changed.append((path, task, after))
    if not changed:
        return []
    sid = store.snapshot([p for p, _, _ in changed])
    for path, task, after in changed:
        task.set("DESCRIPTION", after)
        store.save(path, task)
    store.settle(sid)
    return [numbering.number(t) for _, t, _ in changed]
