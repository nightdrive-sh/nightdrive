#!/usr/bin/env python3
"""A project's (list's) folder, where its sessions run, and whether its runs get worktrees (work.py's, apart).

A path is this computer's (another has its checkout elsewhere), so it isn't in the synced files but in
~/.config/nightdrive/tasks/folders.json, {list id: path}. HOST:PATH is a folder on another computer (remote.py,
#4203): its runs go there over ssh, and Tasks makes no worktrees for them (#4186, Jari 2.12.: the host decides how it
works, by its own CLAUDE.md).
"""

import json
import os

import remote
import store
import worktree

FOLDERS = store.CONFIG / "folders.json"
WORKTREES = store.CONFIG / "worktrees.json"   # {list id: false}: the projects that run in their checkout itself


def folders():
    try:
        return json.loads(FOLDERS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def folder(lst):
    """The project's folder, "" without one here; HOST:PATH as it is (looking there would take an ssh connection)"""
    path = folders().get(lst["id"], "")
    if remote.parse(path):
        return path
    return path if path and os.path.isdir(os.path.expanduser(path)) else ""


def set_folder(lst, path):
    """Sets (or with "" clears) the project's folder. HOST:PATH is looked at over ssh first; returns what the host
    said ({dir, claude, linger, …}, remote.check), {} for a folder here"""
    found, full = {}, ""
    if remote.parse(path):
        found = remote.check(path)
        full = remote.join(remote.parse(path)[0], found["dir"])
    elif path:
        full = os.path.abspath(os.path.expanduser(path))
        if not os.path.isdir(full):
            raise ValueError(f"No such folder: {path}")
    with store.locked():
        every = folders()
        if full:
            every[lst["id"]] = full
        else:
            every.pop(lst["id"], None)
        store.write(FOLDERS, json.dumps(every, ensure_ascii=False, indent=1) + "\n")
    return found


def worktree_on(lst, where=""):
    """Whether the project's runs get worktrees: unless switched off, when its folder is in a git repo here whose
    last commit has the folder. A repo with no commit yet has nothing to branch from, and a folder the repo doesn't
    track (ignored, or nothing in it committed) wouldn't be in the worktree: Do failed in both (#4709), so such a run
    works in the folder itself"""
    if worktree_settings().get(lst["id"]) is False:
        return False
    where = where or folder(lst)
    if not where or remote.parse(where) or not worktree.toplevel(where):
        return False
    return worktree.git(where, "rev-parse", "--verify", "-q", "HEAD:./", check=False).returncode == 0


def worktree_settings():
    try:
        return json.loads(WORKTREES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


@store.locked()
def set_worktree(lst, on):
    every = worktree_settings()
    if on:
        every.pop(lst["id"], None)
    else:
        every[lst["id"]] = False
    store.write(WORKTREES, json.dumps(every, ensure_ascii=False, indent=1) + "\n")
