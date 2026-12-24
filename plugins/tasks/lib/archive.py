#!/usr/bin/env python3
"""A project (list) archived (#3945): out of the sidebar and More, and its tasks out of Today and Upcoming, but the
sidebar's Archived page (#5910) and ⌘K have it, and Needs you, Running, search and Done still show its tasks (a run may still ask).

    tasks list-archive LIST            archive it (and unpin it, its place under More given up too)
    tasks list-archive LIST --off      bring it back

The mark is a file `archived` in the list's folder beside `pinned` (pin.py), the day it was archived, so the Hub
syncs it with the tasks. Archiving unpins too, in the same snapshot, so ⌘Z and `tasks restore` give both back.
"""

from datetime import date

import pin
import store


def of(lst):
    """Archived or not: the file's being there decides, whatever it holds"""
    return (lst["path"] / "archived").is_file()


def day(lst):
    """The day it was archived, "YYYY-MM-DD"; "" when it isn't, or its file doesn't say (#5910)"""
    try:
        return date.fromisoformat((lst["path"] / "archived").read_text(encoding="utf-8").strip()).isoformat()
    except (OSError, ValueError):       # ValueError: not a day, nor text at all
        return ""


def ids(every=None):
    """The archived lists' ids"""
    return {l["id"] for l in (store.lists() if every is None else every) if of(l)}


def plan(lst, on):
    """{path: text or None (no file)} that archives lst (and unpins it) or brings it back"""
    f = lst["path"] / "archived"
    files = {}
    if on and not f.is_file():
        files[f] = date.today().isoformat() + "\n"
    elif not on and f.is_file():
        files[f] = None
    if on:
        files.update(pin.plan(lst, on=False))
        if (lst["path"] / "place").is_file():
            files[lst["path"] / "place"] = None     # the others are numbered without it meanwhile (pin.py, #4817)
    return files


@store.locked()
def cmd_archive(a):
    lst = store.find_list(a.list)
    files = plan(lst, not a.off)
    sid = store.snapshot(list(files)) if files else ""
    pin.apply(files)
    if sid:
        store.settle(sid, names=True)
    now = of(lst)
    if a.json:
        return {"id": lst["id"], "name": lst["name"], "archived": now, "undo": sid}
    return f"{lst['name']}: archived." if now else f"{lst['name']}: not archived."


def add_commands(command):
    """The command in cli.py's parser: command(name, fn) gives a subparser with --json"""
    c = command("list-archive", cmd_archive)
    c.add_argument("--off", action="store_true")
    c.add_argument("list")
